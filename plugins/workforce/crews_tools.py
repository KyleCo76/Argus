"""Workforce plugin — Crew + Crewmate MCP tool surface (V2 Phase I).

6 tools: create_crew, spawn_crewmate, clear_crewmate, kill_crewmate,
dismiss_crew, kill_crew.

Sealed invariants:
  - parent_agent_id NEVER a tool argument — inferred from
    resolved.caller_context["caller_session_id"] (rules.py:16)
  - PERSISTENCE INVARIANT: clear_crewmate updates last_cleared_at only;
    status stays 'active'. kill_* transitions to status='killed'.
  - Tmux session naming: <parent>-crews (NOT <parent>-errands).
    Session management and Crewmate launch-prompt construction delegated
    to dispatch.spawn_crewmate_session (single source of truth).
  - Cascade in dismiss_crew / kill_crew iterates ALL active crewmates;
    per-crewmate failures are logged and continued (not abort-on-first).
"""

from __future__ import annotations

import logging
import re
import subprocess
import time
import uuid
from typing import Any

from artemis.errors import RejectError
from artemis.permissions.rules import ResolvedRequest
from plugins.workforce.crews import (
    get_active_crewmate_by_name_in_crew,
    get_crew_by_name,
    get_crewmate,
    insert_crew,
    insert_crewmate,
    list_crewmates_in_crew,
    mark_crew_dismissed,
    mark_crew_killed,
    mark_crewmate_cleared,
    mark_crewmate_killed,
)
from plugins.workforce.dispatch import (
    _emit_event,
    _get_crewmate_pane_target,
    _get_pane_pid,
    spawn_crewmate_session,
)

# AgentId format: ^[a-z][a-z0-9-]{0,62}[a-z0-9]$ (minimum 2 chars)
_AGENT_ID_RE = re.compile(r"^[a-z][a-z0-9\-]{0,62}[a-z0-9]$")

_log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _kill_crewmate_pane(parent_id: str, crewmate_id: str) -> None:
    """Kill tmux window + belt-and-suspenders kill -9.

    Mirrors signals.py:170-229 pattern (banked feedback_hermes_kill_agent_op_gap).
    Uses dispatch._get_crewmate_pane_target + _get_pane_pid for consistent
    target computation (single source of truth in dispatch.py).
    """
    pane_target = _get_crewmate_pane_target(parent_id, crewmate_id)
    pane_pid = _get_pane_pid(pane_target)

    try:
        subprocess.run(
            ["tmux", "kill-window", "-t", pane_target],
            capture_output=True,
            timeout=5,
        )
    except Exception as exc:
        _log.warning("crews_tools: tmux kill-window failed for %r: %s", crewmate_id, exc)

    if pane_pid is not None:
        try:
            subprocess.run(["kill", "-9", str(pane_pid)], capture_output=True, timeout=3)
        except Exception:
            pass

    try:
        pgrep = subprocess.run(
            ["pgrep", "-f", crewmate_id],
            capture_output=True,
            text=True,
            timeout=3,
        )
        for pid in pgrep.stdout.split():
            try:
                subprocess.run(["kill", "-9", pid], capture_output=True, timeout=3)
            except Exception:
                pass
    except Exception:
        pass


def _cascade_kill_active_crewmates(
    resolved: ResolvedRequest,
    crew_id: str,
) -> tuple[int, list[str]]:
    """Kill all active crewmates in crew. Returns (killed_count, failed_crewmate_ids).

    Failures are logged and continued — cascade MUST NOT abort on first failure
    (brief §1.1 dismiss_crew item 3).
    """
    active_crewmates = [
        c for c in list_crewmates_in_crew(crew_id) if c["status"] == "active"
    ]
    killed_count = 0
    failed_ids: list[str] = []

    for crewmate in active_crewmates:
        try:
            kill_crewmate(resolved, crewmate["crewmate_id"])
            killed_count += 1
        except Exception as exc:
            _log.error(
                "crews_tools: cascade kill failed for crewmate %s: %s",
                crewmate["crewmate_id"],
                exc,
            )
            failed_ids.append(crewmate["crewmate_id"])

    return killed_count, failed_ids


# ---------------------------------------------------------------------------
# MCP tool implementations
# ---------------------------------------------------------------------------


def create_crew(
    resolved: ResolvedRequest,
    name: str,
    kind: str | None = None,
) -> dict[str, Any]:
    """Register a new Crew. Caller's session_id IS the parent."""
    parent_agent_id: str = resolved.caller_context["caller_session_id"]

    if get_crew_by_name(name) is not None:
        raise ValueError(f"Crew with name {name!r} already exists")

    crew_id = str(uuid.uuid4())
    created_at = int(time.time())

    insert_crew(crew_id, name, parent_agent_id, kind, created_at)

    _log.info(
        "crews_tools: created crew %s (name=%r, parent=%s)",
        crew_id,
        name,
        parent_agent_id,
    )

    _emit_event(
        "crew_created",
        {
            "crew_id": crew_id,
            "name": name,
            "parent_agent_id": parent_agent_id,
            "created_at": created_at,
        },
    )

    return {
        "crew_id": crew_id,
        "name": name,
        "status": "active",
        "created_at": created_at,
    }


async def spawn_crewmate(
    resolved: ResolvedRequest,
    crew_name: str,
    prompt: str,
    name: str,
) -> dict[str, Any]:
    """Spawn a Crewmate into the named Crew. Caller must be ancestor of the Crew.

    name must match AgentId format (^[a-z][a-z0-9-]{0,62}[a-z0-9]$) and must
    be unique among active crewmates in the same crew (C3 §2.6 collision guard).
    """
    if not _AGENT_ID_RE.match(name):
        raise RejectError(
            reason="crewmate_name_invalid",
            human_message=f"Crewmate name {name!r} does not match AgentId format.",
            correction_hint=(
                "Name must match ^[a-z][a-z0-9-]{0,62}[a-z0-9]$ (min 2 chars, "
                "lowercase letters/digits/hyphens, e.g. 'my-worker-1')."
            ),
        )

    # Ancestor-of-crew permission enforced at router-gate (crews-permissions-w1 scope)
    crew = get_crew_by_name(crew_name)
    if crew is None:
        raise ValueError(f"Crew {crew_name!r} not found")
    if crew["status"] != "active":
        raise ValueError(
            f"Crew {crew_name!r} is not active (status={crew['status']!r})"
        )

    crew_id: str = crew["crew_id"]
    crew_parent_id: str = crew["parent_id"]

    # C3 §2.6: per-crew crewmate-name uniqueness (active only)
    if get_active_crewmate_by_name_in_crew(crew_id, name) is not None:
        raise RejectError(
            reason="crewmate_name_collision",
            human_message=(
                f"An active crewmate named {name!r} already exists in crew {crew_name!r}."
            ),
            correction_hint=(
                "Choose a different name or kill the existing crewmate first."
            ),
        )

    crewmate_id = str(uuid.uuid4())

    # spawn_crewmate_session handles workdir, launch.sh, tmux pane, and
    # crewmate_spawned event emission — do NOT duplicate event here.
    result = await spawn_crewmate_session(
        parent_agent_id=crew_parent_id,
        crew_id=crew_id,
        crewmate_id=crewmate_id,
        prompt=prompt,
    )

    try:
        insert_crewmate(crewmate_id, crew_id, crew_parent_id, int(time.time()), name)
    except Exception as exc:
        _log.error(
            "crews_tools: registry insert failed for crewmate %s; killing spawned pane: %s",
            crewmate_id,
            exc,
        )
        pane_target = _get_crewmate_pane_target(crew_parent_id, crewmate_id)
        subprocess.run(["tmux", "kill-window", "-t", pane_target], capture_output=True)
        raise

    return {
        "crewmate_id": crewmate_id,
        "hermes_id": result["hermes_id"],  # propagate the registered DNS-label id (SSOT)
        "window_name": result["window_name"],  # propagate unambiguous tmux window name (SSOT)
        "crew_id": crew_id,
        "name": name,
        "status": "active",
        "dispatched_at": result["dispatched_at"],
    }


def clear_crewmate(
    resolved: ResolvedRequest,
    crewmate_id: str,
) -> dict[str, Any]:
    """Send /clear to the Crewmate's pane; record last_cleared_at; session persists.

    PERSISTENCE INVARIANT: this tool MUST NOT change status from 'active'.
    The registry update is last_cleared_at only. The tmux session is NOT closed.
    """
    crewmate = get_crewmate(crewmate_id)
    if crewmate is None:
        raise ValueError(f"Crewmate {crewmate_id!r} not found")
    if crewmate["status"] != "active":
        raise ValueError(
            f"Crewmate {crewmate_id!r} is not active (status={crewmate['status']!r})"
        )

    pane_target = _get_crewmate_pane_target(crewmate["parent_id"], crewmate_id)

    try:
        subprocess.run(
            ["tmux", "send-keys", "-t", pane_target, "/clear", "Enter"],
            capture_output=True,
            timeout=5,
        )
        subprocess.run(
            ["tmux", "send-keys", "-t", pane_target, "Enter"],
            capture_output=True,
            timeout=5,
        )
    except Exception as exc:
        _log.warning(
            "crews_tools: tmux send-keys /clear failed for %r: %s", crewmate_id, exc
        )

    cleared_at = int(time.time())
    mark_crewmate_cleared(crewmate_id, cleared_at)

    _emit_event(
        "crewmate_cleared",
        {
            "crewmate_id": crewmate_id,
            "cleared_at": cleared_at,
        },
    )

    return {
        "crewmate_id": crewmate_id,
        "status": "active",
        "last_cleared_at": cleared_at,
    }


def kill_crewmate(
    resolved: ResolvedRequest,
    crewmate_id: str,
) -> dict[str, Any]:
    """Force-close the Crewmate's pane + kill -9 + registry mark_crewmate_killed."""
    crewmate = get_crewmate(crewmate_id)
    if crewmate is None:
        raise ValueError(f"Crewmate {crewmate_id!r} not found")
    if crewmate["status"] != "active":
        raise ValueError(
            f"Crewmate {crewmate_id!r} is not active (status={crewmate['status']!r})"
        )

    _kill_crewmate_pane(crewmate["parent_id"], crewmate_id)

    killed_at = int(time.time())
    mark_crewmate_killed(crewmate_id, killed_at)

    _emit_event(
        "crewmate_killed",
        {
            "crewmate_id": crewmate_id,
            "killed_at": killed_at,
        },
    )

    return {
        "crewmate_id": crewmate_id,
        "status": "killed",
        "killed_at": killed_at,
    }


def dismiss_crew(
    resolved: ResolvedRequest,
    name: str,
) -> dict[str, Any]:
    """Graceful close: cascade-kill all active Crewmates; mark crew dismissed."""
    crew = get_crew_by_name(name)
    if crew is None:
        raise ValueError(f"Crew {name!r} not found")
    if crew["status"] != "active":
        raise ValueError(f"Crew {name!r} is not active (status={crew['status']!r})")

    crew_id: str = crew["crew_id"]

    cascade_killed, failures = _cascade_kill_active_crewmates(resolved, crew_id)
    if failures:
        _log.warning(
            "crews_tools: dismiss_crew %r: %d crewmate(s) failed cascade kill: %s",
            name,
            len(failures),
            failures,
        )

    dismissed_at = int(time.time())
    mark_crew_dismissed(crew_id, dismissed_at)

    _log.info(
        "crews_tools: dismissed crew %s (name=%r, cascade_killed=%d)",
        crew_id,
        name,
        cascade_killed,
    )

    _emit_event(
        "crew_dismissed",
        {
            "crew_id": crew_id,
            "name": name,
            "dismissed_at": dismissed_at,
            "cascade_killed_count": cascade_killed,
        },
    )

    return {
        "crew_id": crew_id,
        "name": name,
        "status": "dismissed",
        "cascade_killed": cascade_killed,
    }


def kill_crew(
    resolved: ResolvedRequest,
    name: str,
) -> dict[str, Any]:
    """Force-close: cascade-kill all active Crewmates; mark crew killed.

    Semantic distinction from dismiss_crew: kill_crew = force (status 'killed');
    dismiss_crew = graceful (status 'dismissed'). Crewmate-side cascade is identical
    for both (kill_crewmate semantics in both cases).
    """
    crew = get_crew_by_name(name)
    if crew is None:
        raise ValueError(f"Crew {name!r} not found")
    if crew["status"] != "active":
        raise ValueError(f"Crew {name!r} is not active (status={crew['status']!r})")

    crew_id: str = crew["crew_id"]

    cascade_killed, failures = _cascade_kill_active_crewmates(resolved, crew_id)
    if failures:
        _log.warning(
            "crews_tools: kill_crew %r: %d crewmate(s) failed cascade kill: %s",
            name,
            len(failures),
            failures,
        )

    killed_at = int(time.time())
    mark_crew_killed(crew_id, killed_at)

    _log.info(
        "crews_tools: killed crew %s (name=%r, cascade_killed=%d)",
        crew_id,
        name,
        cascade_killed,
    )

    _emit_event(
        "crew_killed",
        {
            "crew_id": crew_id,
            "name": name,
            "killed_at": killed_at,
            "cascade_killed_count": cascade_killed,
        },
    )

    return {
        "crew_id": crew_id,
        "name": name,
        "status": "killed",
        "cascade_killed": cascade_killed,
    }
