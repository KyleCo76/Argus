"""Workforce plugin — dispatch_errand / kill_errand / compact_errand MCP tools.

Three-layer injection contract (§2.2 sealed — DO NOT conflate layers):
  Layer 1 = @<abs-path>/instructions/errand-instructions.md
            Anthropic CC @<abs-path> memory-include mechanism injects this
            template into the errand's context on first user-prompt-submit.
            See https://code.claude.com/docs/en/memory
  Layer 2 = === ARGUS LAUNCH CONTEXT === block
            Per-dispatch metadata (parent_agent_id / errand_id / dispatched_at).
            Sealed marker strings — DO NOT paraphrase.
  Layer 3 = user prompt verbatim
            The `prompt` argument from the MCP caller. No transformation,
            escaping, or reformatting.

ERRAND_RECURSION_DENIED is enforced upstream at the Phase E router-gate:
  - argus/permissions/rules.py:103  — errand_rule predicate
  - argus/permissions/rules.py:181  — lookup_op("dispatch_errand") dispatch registry
  - Argus plan §H mandatory line 167 (prose-side seal)
  - CR-H known risk §H-3 (belt-and-suspenders rationale)
dispatch_errand is reached only on predicate PASS; this module does NOT
re-implement the recursion guardrail.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import shlex
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from artemis.plugin.events import EventBusImpl

import plugins.hermes.tool_shim as _tool_shim
from artemis.permissions.rules import ResolvedRequest
from plugins.workforce.retention import get_errand, insert_errand, mark_errand_failed

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Layer 1 referent (committed sha 1fd656a)
_ERRAND_INSTRUCTIONS_PATH: Path = Path(
    "/home/claude/Projects/kyle-projects/argus/instructions/errand-instructions.md"
)

_ERRAND_WORKDIR_BASE: Path = Path("~/.artemis/plugins/workforce/errands").expanduser()
_AUTOPSY_DIR: Path = Path("~/.artemis/plugins/workforce/autopsies").expanduser()

_CLAUDE_MODEL: str = "sonnet"
_ERRAND_ID_SHORT_LEN: int = 8

# Post-launch channel-flag dialog-dismiss timing (seconds). The
# --dangerously-load-development-channels flag raises a confirmation dialog at CC startup;
# without dismissal the session sits at it → channel-conn never establishes → no wakes land
# (re-run#20 root cause). 5s lets CC boot to the dialog; 2s spaces the repeat Enter. Mirrors
# issue_launch (tool_shim.py:561-564). Unit tests zero these for speed (the dismiss send-keys
# themselves are still exercised via patched subprocess.run).
_DIALOG_DISMISS_DELAY_S: float = 5.0
_DIALOG_DISMISS_REPEAT_S: float = 2.0

# Layer 1 referent for Crewmate persistent-worker sessions (v2 Phase I)
_CREWMATE_INSTRUCTIONS_PATH: Path = Path(
    "/home/claude/Projects/kyle-projects/argus/instructions/crewmate-instructions.md"
)
_CREWMATE_WORKDIR_BASE: Path = Path("~/.artemis/plugins/workforce/crewmates").expanduser()

# ---------------------------------------------------------------------------
# Module-level event bus — injected by W6 path-a wiring via set_event_bus()
# ---------------------------------------------------------------------------

_event_bus: EventBusImpl | None = None  # type: ignore[type-arg]


def set_event_bus(bus: EventBusImpl) -> None:  # type: ignore[type-arg]
    """DI injection point for EventBusImpl. Called by W6 path-a wiring."""
    global _event_bus
    _event_bus = bus


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _tmux_session_exists(session_name: str) -> bool:
    return (
        subprocess.run(
            ["tmux", "has-session", "-t", session_name],
            capture_output=True,
        ).returncode
        == 0
    )


def _ensure_errand_session(parent_agent_id: str) -> str:
    """Return the errand tmux session name, creating it if it doesn't exist.

    Per plan line 893: Workforce determines the parent's hidden errand-tmux
    session (`<parent_agent_id>-errands`).
    """
    session = f"{parent_agent_id}-errands"
    if not _tmux_session_exists(session):
        subprocess.run(
            ["tmux", "new-session", "-d", "-s", session, "-x", "188", "-y", "51"],
            check=True,
        )
        _log.info("dispatch: created tmux session %r", session)
    return session


def _ensure_crews_session(parent_id: str) -> str:
    """Create the <parent>-crews tmux session if missing; return session name."""
    session = f"{parent_id}-crews"
    if not _tmux_session_exists(session):
        subprocess.run(
            ["tmux", "new-session", "-d", "-s", session, "-x", "188", "-y", "51"],
            check=True,
        )
        _log.info("dispatch: created tmux session %r", session)
    return session


def _errand_window_name(errand_id: str) -> str:
    """Return an unambiguous tmux window name for an errand.

    The `errand-` prefix guarantees the name starts with a letter and contains
    a hyphen — tmux can NEVER parse it as a window INDEX (which is a bare
    integer).  A bare 8-hex id_short whose chars happen to be all decimal
    digits (P ≈ 2.3%) IS parsed as an index, silently misfiring dismiss/kill
    onto a foreign pane (the 2026-05-27 24-stuck-CC / ~2.3GB incident class).

    Keep _ERRAND_ID_SHORT_LEN=8 for human-readable cosmetics; the prefix is
    what makes the window name index-safe.
    """
    return f"errand-{errand_id[:_ERRAND_ID_SHORT_LEN]}"


def _crewmate_window_name(crewmate_id: str) -> str:
    """Return an unambiguous tmux window name for a crewmate.

    Same rationale as _errand_window_name: `crewmate-` prefix guarantees a
    letter-leading, hyphen-containing name that tmux cannot parse as an index.
    """
    return f"crewmate-{crewmate_id[:_ERRAND_ID_SHORT_LEN]}"


def _get_pane_target(parent_id: str, errand_id: str) -> str:
    return f"{parent_id}-errands:{_errand_window_name(errand_id)}"


def _get_crewmate_pane_target(parent_id: str, crewmate_id: str) -> str:
    return f"{parent_id}-crews:{_crewmate_window_name(crewmate_id)}"


def _get_pane_pid(pane_target: str) -> int | None:
    result = subprocess.run(
        ["tmux", "list-panes", "-t", pane_target, "-F", "#{pane_pid}"],
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        pid_str = result.stdout.strip()
        if pid_str.isdigit():
            return int(pid_str)
    return None


def _capture_autopsy(pane_target: str, errand_id: str) -> Path | None:
    """Snapshot pane scroll to autopsy file; return path on success."""
    _AUTOPSY_DIR.mkdir(parents=True, exist_ok=True)
    autopsy_file = _AUTOPSY_DIR / f"{errand_id}.txt"
    result = subprocess.run(
        ["tmux", "capture-pane", "-t", pane_target, "-p", "-S", "-32768"],
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        autopsy_file.write_text(result.stdout, encoding="utf-8")
        _log.info("dispatch: autopsy saved to %s", autopsy_file)
        return autopsy_file
    _log.warning(
        "dispatch: autopsy capture failed for pane %s: %s",
        pane_target,
        result.stderr.strip(),
    )
    return None


def _kill_tmux_window(session: str, window_name: str) -> None:
    """Kill a tmux window; tolerates missing pane (used for spawn rollback)."""
    subprocess.run(
        ["tmux", "kill-window", "-t", f"{session}:{window_name}"],
        capture_output=True,
    )
    _log.info("dispatch: killed tmux window %s:%s", session, window_name)


def _emit_event(topic: str, data: dict[str, Any]) -> None:
    """Best-effort event emission; logs warning on failure, never raises."""
    if _event_bus is None:
        _log.debug("dispatch: event bus not wired; skipping emit for topic %r", topic)
        return
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_event_bus.broadcast(topic, data))
    except RuntimeError:
        _log.warning("dispatch: no running event loop; cannot emit topic %r", topic)
    except Exception as exc:
        _log.warning("dispatch: event emission failed for topic %r: %s", topic, exc)


def _build_launch_prompt(
    parent_agent_id: str,
    errand_id: str,
    dispatched_at: str,
    prompt: str,
) -> str:
    """Construct the three-layer launch prompt (contract sealed at §2.2).

    Layer 1: @<abs-path> CC memory-include reference.
    Layer 2: ARGUS LAUNCH CONTEXT block with sealed marker strings.
    Layer 3: user prompt verbatim — no transformation, escaping, or reformatting.

    @<abs-path> mechanism: https://code.claude.com/docs/en/memory
    """
    layer1 = f"@{_ERRAND_INSTRUCTIONS_PATH}"

    # Layer 2 sealed marker strings — DO NOT paraphrase or reorder fields
    layer2 = (
        f"=== ARGUS LAUNCH CONTEXT ===\n"
        f"parent_agent_id: {parent_agent_id}\n"
        f"errand_id: {errand_id}\n"
        f"dispatched_at: {dispatched_at}\n"
        f"=== END LAUNCH CONTEXT ==="
    )

    # Layer 3: user prompt verbatim
    return f"{layer1}\n\n{layer2}\n\n{prompt}"


def _build_crewmate_launch_prompt(
    parent_agent_id: str,
    crew_id: str,
    crewmate_id: str,
    dispatched_at: str,
    prompt: str,
) -> str:
    """Construct the three-layer launch prompt for a Crewmate session.

    Layer 1: @<abs-path> CC memory-include reference (crewmate template).
    Layer 2: ARGUS LAUNCH CONTEXT block with 4 fields (sealed marker strings).
    Layer 3: user prompt verbatim — no transformation, escaping, or reformatting.
    """
    layer1 = f"@{_CREWMATE_INSTRUCTIONS_PATH}"

    # Layer 2 sealed marker strings — DO NOT paraphrase or reorder fields
    layer2 = (
        f"=== ARGUS LAUNCH CONTEXT ===\n"
        f"parent_agent_id: {parent_agent_id}\n"
        f"crew_id: {crew_id}\n"
        f"crewmate_id: {crewmate_id}\n"
        f"dispatched_at: {dispatched_at}\n"
        f"=== END LAUNCH CONTEXT ==="
    )

    # Layer 3: user prompt verbatim
    return f"{layer1}\n\n{layer2}\n\n{prompt}"


# ---------------------------------------------------------------------------
# MCP tool implementations
# ---------------------------------------------------------------------------


async def dispatch_errand(
    resolved: ResolvedRequest,
    prompt: str,
    extra_args: list[str] | None = None,
) -> dict[str, Any]:
    """Dispatch an errand session.

    parent_agent_id is RESOLVED upstream by the Phase E router-gate from the
    caller's X-Artemis-Agent-Id header + ancestor-walk + registry lookup; by the
    time dispatch_errand runs, `resolved.caller_context` carries the validated
    caller identity and `ancestor_walk.resolve_relationship` has produced the
    relationship needed for the errand-rule predicate to PASS at the gate.

    parent_agent_id MUST NOT appear in dispatch_errand's argument list —
    Phase E (argus/permissions/rules.py:16) seals this: "parent_agent_id is
    NEVER a function parameter — relationship is resolved from CallerContext
    + ancestor_walk + registry lookups." Passing parent_agent_id as an
    argument here is a Phase E sealed-contract violation.

    Errand recursion guardrail (ERRAND_RECURSION_DENIED): enforced at
    argus/permissions/rules.py:103 (errand_rule predicate) via lookup_op at
    argus/permissions/rules.py:181. Plan §H mandatory line 167.
    CR-H known risk §H-3 (belt-and-suspenders rationale).

    # TODO(W6-path-a): wire ResolvedRequest construction from MCP request +
    # RouterGate.check() pass.
    """
    # parent_agent_id extracted from CallerContext.caller_session_id —
    # the caller's session identity = the parent of the errand-to-be-dispatched.
    # CallerContext sealed at argus/_interfaces.py:577; caller_session_id is
    # the registry-bound session token verified by HMAC at the gate.
    parent_agent_id: str = resolved.caller_context["caller_session_id"]

    errand_id = str(uuid.uuid4())
    dispatched_at_epoch = int(time.time())
    # ISO-8601 UTC chosen for human-readability in errand pane scroll
    # (per brief §2.2 dispatched_at format decision — sealed for CR-H verification)
    dispatched_at_iso = datetime.fromtimestamp(
        dispatched_at_epoch, tz=timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    _log.info(
        "dispatch: dispatching errand %s for parent %s", errand_id, parent_agent_id
    )

    launch_prompt = _build_launch_prompt(
        parent_agent_id=parent_agent_id,
        errand_id=errand_id,
        dispatched_at=dispatched_at_iso,
        prompt=prompt,
    )

    # Write prompt to file; shell reads via $() to safely handle arbitrary
    # Layer 3 content (special chars, newlines). Pattern mirrors launch-*.sh.
    workdir = _ERRAND_WORKDIR_BASE / errand_id
    workdir.mkdir(parents=True, exist_ok=True)
    prompt_file = workdir / "prompt.txt"
    prompt_file.write_text(launch_prompt, encoding="utf-8")

    # ---------------------------------------------------------------------------
    # #52 Option-A primitive-wake: Hermes channel + broker.register BEFORE launch.
    # Mirror of _fleet_plain_launch (spawn_taxonomy.py:331) and issue_launch
    # (tool_shim.py:449) — the two canonical broker-connect siblings.
    # DIVERGENCE NOTE: this is direct-in-dispatch.py per #52 gate-0 ruling (no
    # shared helper; the #55-validated _fleet_plain_launch shape must NOT be
    # refactored here — re-validation cost). If a 4th consumer appears, promote
    # these 5 steps to a shared helper in tool_shim.py.
    # WAKE NOTE (re-run#20): the LAUNCH command below mirrors issue_launch (WITH the
    # --dangerously-load-development-channels server:hermes flag + 2-Enter dismiss) — the
    # PROVEN wake path. It deliberately does NOT mirror _fleet_plain_launch's plain no-flag
    # launch (that is register/communicate-context only, never wake-tested — see its SCOPE
    # NOTE). The .mcp.json/register orchestration above is still the shared mirrored shape.
    # ---------------------------------------------------------------------------
    T = secrets.token_hex(16)  # noqa: N806 — single-token: both ?ht= and register() arg
    session_id = str(uuid.uuid4())
    # hermes_id MUST satisfy the Hermes AgentId pattern (^[a-z][a-z0-9-]{0,62}[a-z0-9]$,
    # hermes_client.RegisterResult). A raw UUID can start with a DIGIT → fails the pattern
    # (re-run#19 blocker: RegisterResult ValidationError, 3/4 nodes register-FAIL). The
    # 'errand-' prefix guarantees a lowercase-letter start; the UUID body is hex+hyphen
    # (pattern-compliant); total ≤43 chars (≤64 limit). The raw errand_id still keys the
    # workforce-DB row + the tmux window name (both unchanged). RETURNED below as the
    # single source of truth for wake-addressing (harness COMMUNICATES poll + wake-targets).
    hermes_id = f"errand-{errand_id}"
    # Step 1: claudeMdExcludes settings.local.json (workdir/.claude/).
    _claude_dir = workdir / ".claude"
    _claude_dir.mkdir(exist_ok=True)
    (_claude_dir / "settings.local.json").write_text(
        json.dumps({"claudeMdExcludes": _tool_shim._CLAUDEMD_EXCLUDES}),
        encoding="utf-8",
    )
    # Step 2: .mcp.json — Hermes http channel with single-token ?ht=T. 0o600: T is a
    # per-session credential; chmod before any subprocess sees the workdir.
    # server_url default MUST match get_broker's default (_tool_shim._HERMES_SERVER_URL_DEFAULT,
    # :9876) — register (via get_broker) + the child's .mcp.json must hit the SAME broker. A
    # literal :9898 here (the E2E port) would split prod: token registers at get_broker's :9876
    # while the child connects to :9898 → different brokers → wake silently broken (MAJOR-1).
    server_url = os.environ.get("HERMES_SERVER_URL", _tool_shim._HERMES_SERVER_URL_DEFAULT)
    mcp_path = workdir / ".mcp.json"
    mcp_path.write_text(
        json.dumps({"mcpServers": {"hermes": {"type": "http", "url": f"{server_url}?ht={T}"}}}),
        encoding="utf-8",
    )
    os.chmod(mcp_path, 0o600)
    # Step 3: brick-wall CLAUDE.md — prevents spawned CC from inheriting ancestor
    # CLAUDE.md (CEO instructions) and claiming live Aletheia (H6 security guard).
    claude_md = workdir / "CLAUDE.md"
    claude_md.write_text(
        _tool_shim._BRICK_WALL_CLAUDE_MD_TEMPLATE.format(workdir=workdir, agent_id=errand_id),
        encoding="utf-8",
    )
    _tool_shim._verify_brick_wall_or_raise(claude_md, errand_id)
    # Step 4: register BEFORE tmux launch (H6 register-before-spawn invariant —
    # the broker's _async_bind correlates ?ht=T to the registered session; if register
    # fires AFTER the child connects, the token is unrecognised → WAKE fails). Raises
    # on failure — spawn MUST NOT proceed silently past a failed register.
    await _tool_shim.get_broker().register(session_id, hermes_id, T)
    _log.info("dispatch: broker.register OK errand=%s session=%s", errand_id[:8], session_id[:8])

    # Launch script reads prompt file into a variable so bash word-splitting
    # and glob expansion cannot corrupt the three-layer content.
    extra_str = " ".join(shlex.quote(a) for a in (extra_args or []))
    launch_sh = workdir / "launch.sh"
    # Step 5: launch `claude` WITH the channel-wake dev-flag + --session-id. The
    # --dangerously-load-development-channels server:hermes flag loads the channel-wake patch
    # so the session RECEIVES Hermes server wake-push — re-run#20: without it the session
    # connects (comm=True) but #HERMES-WAKE never renders → woke=False. Mirrors the proven
    # issue_launch wake mechanics (tool_shim.py:544-564); the launch dialog the flag raises is
    # dismissed by the post-launch 2-Enter below. (WAKE-path-scoped re-add of the flag #52
    # dropped — see the re-run#20 root-cause memo.)
    launch_sh.write_text(
        "#!/bin/bash\n"
        f"PROMPT=$(cat {shlex.quote(str(prompt_file))})\n"
        "exec claude "
        f"--model {_CLAUDE_MODEL} "
        "--dangerously-load-development-channels server:hermes "
        f'--session-id {session_id} {extra_str} "$PROMPT"\n',
        encoding="utf-8",
    )
    launch_sh.chmod(0o755)

    # TODO: Phase D — replace direct tmux subprocess with SPAWN_TMUX_SESSION RPC
    # when Phase D lands. Per PM-Argus P5 (2026-05-18): Phase D is post-v1.5;
    # direct tmux subprocess is v1.5 expedient.

    errand_session = _ensure_errand_session(parent_agent_id)
    # _errand_window_name produces "errand-<id_short>" — letter-leading + hyphen-containing so
    # tmux CANNOT parse the target as a window index (bare all-decimal id_short ≈ 2.3% of UUIDs
    # were silently misrouted; this is the single source of truth for every tmux target below).
    errand_win = _errand_window_name(errand_id)

    pane_spawned = False
    try:
        subprocess.run(
            [
                "tmux",
                "new-window",
                "-d",
                "-t",
                f"{errand_session}:",
                "-n",
                errand_win,
                "-c",
                str(workdir),
                str(launch_sh),
            ],
            check=True,
        )
        pane_spawned = True
        _log.info(
            "dispatch: spawned errand pane %s:%s", errand_session, errand_id[:8]
        )
    except subprocess.CalledProcessError as exc:
        _log.error("dispatch: tmux spawn failed for errand %s: %s", errand_id, exc)
        raise

    try:
        insert_errand(errand_id, parent_agent_id, dispatched_at_epoch)
    except Exception as exc:
        _log.error(
            "dispatch: registry insert failed for errand %s; killing spawned pane: %s",
            errand_id,
            exc,
        )
        if pane_spawned:
            _kill_tmux_window(errand_session, errand_win)
        raise

    _emit_event(
        "errand_dispatched",
        {
            "errand_id": errand_id,
            "parent_agent_id": parent_agent_id,
            "dispatched_at": dispatched_at_iso,
        },
    )

    # Post-launch: dismiss the CC channels-flag confirmation dialog raised by
    # --dangerously-load-development-channels (Option 1 default-highlighted; Enter confirms).
    # ★ LOAD-BEARING (not polish): the flag WITHOUT a working dismiss leaves the session wedged
    # at the dialog → channel-conn never establishes → no wakes land, AND the CC sits frozen
    # (the 2026-05-27 incident: 24 crewmate CCs stuck on launch dialogs, ~2.3GB RAM). STANDING
    # requirement per ~/Projects/ideas/kyle/argus-v3/2026-05-27-ceo-flag-crews-spawn-trust-prompt.md
    # Item 2 (the spawn MUST handle BOTH the trust-folder AND the --dangerously dialog,
    # auto-dismiss via send-keys). 2 Enters, spaced (mirrors issue_launch:556-564); returncode
    # logged on non-zero (a silently-undismissed dialog MUST surface — CEO load-bearing-dismiss
    # flag). A missing dialog (already-trusted / CC build without it) returns non-zero but is
    # tolerated; we log rather than raise so that case remains a harmless no-op.
    errand_pane = f"{errand_session}:{errand_win}"
    await asyncio.sleep(_DIALOG_DISMISS_DELAY_S)
    _rc1 = subprocess.run(
        ["tmux", "send-keys", "-t", errand_pane, "Enter"], check=False
    ).returncode
    if _rc1 != 0:
        _log.warning(
            "dispatch: errand dismiss send-keys-1 rc=%d for pane %s "
            "(dialog may not have appeared or pane gone)",
            _rc1, errand_pane,
        )
    await asyncio.sleep(_DIALOG_DISMISS_REPEAT_S)
    _rc2 = subprocess.run(
        ["tmux", "send-keys", "-t", errand_pane, "Enter"], check=False
    ).returncode
    if _rc2 != 0:
        _log.warning(
            "dispatch: errand dismiss send-keys-2 rc=%d for pane %s "
            "(dialog may not have appeared or pane gone)",
            _rc2, errand_pane,
        )

    return {
        "errand_id": errand_id,
        "hermes_id": hermes_id,  # DNS-label-compliant registered id (single source of truth)
        "window_name": errand_win,  # unambiguous tmux window name (single source of truth)
        "status": "active",
        "dispatched_at": dispatched_at_iso,
    }


def kill_errand(resolved: ResolvedRequest, errand_id: str) -> dict[str, Any]:
    """Kill an active errand and record an autopsy.

    Gated at Phase E router-gate via errand_rule (rules.py:103) +
    ancestor_walk.resolve_relationship (ancestor_walk.py:147).
    By the time this runs, resolved.is_primary or resolved.is_direct_parent.

    OS-level kill supplements tmux kill-window: Hermes kill_agent MCP returns
    ok but does not terminate the underlying process
    (banked feedback_hermes_kill_agent_op_gap).

    # TODO(W6-path-a): wire ResolvedRequest construction from MCP request +
    # RouterGate.check() pass.
    """
    errand = get_errand(errand_id)
    if errand is None:
        raise ValueError(f"errand {errand_id!r} not found in registry")

    parent_id: str = errand["parent_id"]
    pane_target = _get_pane_target(parent_id, errand_id)

    autopsy_path = _capture_autopsy(pane_target, errand_id)
    pane_pid = _get_pane_pid(pane_target)

    subprocess.run(
        ["tmux", "kill-window", "-t", pane_target],
        capture_output=True,
    )
    _log.info("dispatch: killed tmux window %s for errand %s", pane_target, errand_id)

    # kill -9 the process directly; tmux kill-window alone may leave the
    # claude child running (banked feedback_hermes_kill_agent_op_gap).
    if pane_pid is not None:
        subprocess.run(["kill", "-9", str(pane_pid)], capture_output=True)

    now = int(time.time())
    mark_errand_failed(errand_id, now, str(autopsy_path) if autopsy_path else None)

    killed_at_iso = datetime.fromtimestamp(now, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    _emit_event(
        "errand_failed",
        {
            "errand_id": errand_id,
            "parent_agent_id": parent_id,
            "killed_at": killed_at_iso,
        },
    )

    return {
        "errand_id": errand_id,
        "status": "failed",
        "killed_at": killed_at_iso,
        "autopsy_path": str(autopsy_path) if autopsy_path else None,
    }


def compact_errand(resolved: ResolvedRequest, errand_id: str) -> dict[str, Any]:
    """Compact an errand's conversation context via /compact.

    Slash commands are external-only; cannot be self-fired
    (banked feedback_slash_commands_external_only). This function sends
    /compact into the errand's tmux pane on its behalf.

    A wake-prompt is sent immediately after /compact to re-engage the errand
    once CC resumes post-compact (banked feedback_post_compact_wake_prompt_required).
    No registry status change — errand remains active.

    Gated at Phase E router-gate via errand_rule (rules.py:103) +
    ancestor_walk.resolve_relationship (ancestor_walk.py:147).

    # TODO(W6-path-a): wire ResolvedRequest construction from MCP request +
    # RouterGate.check() pass.
    """
    errand = get_errand(errand_id)
    if errand is None:
        raise ValueError(f"errand {errand_id!r} not found in registry")

    parent_id: str = errand["parent_id"]
    pane_target = _get_pane_target(parent_id, errand_id)

    # /compact is a CC slash command; must be sent externally via send-keys
    subprocess.run(
        ["tmux", "send-keys", "-t", pane_target, "/compact", "Enter"],
        check=True,
    )
    _log.info("dispatch: sent /compact to errand %s pane %s", errand_id, pane_target)

    # Wake-prompt required post-compact so the errand re-engages its task
    # after CC context is rebuilt (banked feedback_post_compact_wake_prompt_required)
    wake_prompt = (
        f"Post-compact wake: you are errand {errand_id}. "
        f"Continue your task per your Layer 3 user prompt. "
        f"Re-read your errand instructions (Layer 1) if context was lost."
    )
    subprocess.run(
        ["tmux", "send-keys", "-t", pane_target, wake_prompt, "Enter"],
        check=True,
    )
    _log.info("dispatch: sent wake-prompt to errand %s", errand_id)

    return {"errand_id": errand_id, "status": "active", "compact_requested": True}


async def spawn_crewmate_session(
    parent_agent_id: str,
    crew_id: str,
    crewmate_id: str,
    prompt: str,
    extra_args: list[str] | None = None,
) -> dict[str, Any]:
    """Spawn a crewmate tmux session for a persistent worker.

    Called by crews_tools.py spawn_crewmate after registry insertion via
    insert_crewmate. Does NOT call insert_crewmate — registry insertion
    happens at the tool layer, not here.
    """
    dispatched_at_epoch = int(time.time())
    dispatched_at_iso = datetime.fromtimestamp(
        dispatched_at_epoch, tz=timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    _log.info(
        "dispatch: spawning crewmate %s for parent %s (crew %s)",
        crewmate_id,
        parent_agent_id,
        crew_id,
    )

    launch_prompt = _build_crewmate_launch_prompt(
        parent_agent_id=parent_agent_id,
        crew_id=crew_id,
        crewmate_id=crewmate_id,
        dispatched_at=dispatched_at_iso,
        prompt=prompt,
    )

    workdir = _CREWMATE_WORKDIR_BASE / crewmate_id
    workdir.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------------------
    # #52 Option-A primitive-wake: Hermes channel + broker.register BEFORE launch.
    # Mirror of _fleet_plain_launch (spawn_taxonomy.py:331) and issue_launch
    # (tool_shim.py:449) — the two canonical broker-connect siblings.
    # DIVERGENCE NOTE: this is direct-in-dispatch.py per #52 gate-0 ruling (no
    # shared helper; the #55-validated _fleet_plain_launch shape must NOT be
    # refactored here — re-validation cost). If a 4th consumer appears, promote
    # these 5 steps to a shared helper in tool_shim.py.
    # WAKE NOTE (re-run#20): the LAUNCH command below mirrors issue_launch (WITH the
    # --dangerously-load-development-channels server:hermes flag + 2-Enter dismiss) — the
    # PROVEN wake path. It deliberately does NOT mirror _fleet_plain_launch's plain no-flag
    # launch (that is register/communicate-context only, never wake-tested — see its SCOPE
    # NOTE). The .mcp.json/register orchestration above is still the shared mirrored shape.
    # ---------------------------------------------------------------------------
    T = secrets.token_hex(16)  # noqa: N806 — single-token: both ?ht= and register() arg
    session_id = str(uuid.uuid4())
    # hermes_id MUST satisfy the Hermes AgentId pattern (^[a-z][a-z0-9-]{0,62}[a-z0-9]$,
    # hermes_client.RegisterResult). A raw UUID can start with a DIGIT → fails the pattern
    # (re-run#19 blocker: RegisterResult ValidationError, 3/4 nodes register-FAIL). The
    # 'crewmate-' prefix guarantees a lowercase-letter start; the UUID body is hex+hyphen
    # (pattern-compliant); total ≤45 chars (≤64 limit). The raw crewmate_id still keys the
    # workforce-DB row + the tmux window name (both unchanged). RETURNED below as the
    # single source of truth for wake-addressing (harness COMMUNICATES poll + wake-targets).
    hermes_id = f"crewmate-{crewmate_id}"
    # Step 1: claudeMdExcludes settings.local.json (workdir/.claude/).
    # Pre-trust settings.json (bypassPermissions) written below; settings.local is separate.
    _claude_dir = workdir / ".claude"
    _claude_dir.mkdir(exist_ok=True)
    # Pre-trust: seed bypassPermissions so CC skips the "Do you trust this folder?" dialog —
    # deterministic, no send-keys timing race. bypassPermissions mirrors the fleet global setting.
    (_claude_dir / "settings.json").write_text(
        '{"permissions": {"defaultMode": "bypassPermissions"}}\n',
        encoding="utf-8",
    )
    (_claude_dir / "settings.local.json").write_text(
        json.dumps({"claudeMdExcludes": _tool_shim._CLAUDEMD_EXCLUDES}),
        encoding="utf-8",
    )
    # Step 2: .mcp.json — Hermes http channel with single-token ?ht=T. 0o600: T is a
    # per-session credential; chmod before any subprocess sees the workdir.
    # server_url default MUST match get_broker's default (_tool_shim._HERMES_SERVER_URL_DEFAULT,
    # :9876) — register (via get_broker) + the child's .mcp.json must hit the SAME broker. A
    # literal :9898 here (the E2E port) would split prod: token registers at get_broker's :9876
    # while the child connects to :9898 → different brokers → wake silently broken (MAJOR-1).
    server_url = os.environ.get("HERMES_SERVER_URL", _tool_shim._HERMES_SERVER_URL_DEFAULT)
    mcp_path = workdir / ".mcp.json"
    mcp_path.write_text(
        json.dumps({"mcpServers": {"hermes": {"type": "http", "url": f"{server_url}?ht={T}"}}}),
        encoding="utf-8",
    )
    os.chmod(mcp_path, 0o600)
    # Step 3: brick-wall CLAUDE.md — prevents spawned CC from inheriting ancestor
    # CLAUDE.md (CEO instructions) and claiming live Aletheia (H6 security guard).
    claude_md = workdir / "CLAUDE.md"
    claude_md.write_text(
        _tool_shim._BRICK_WALL_CLAUDE_MD_TEMPLATE.format(workdir=workdir, agent_id=crewmate_id),
        encoding="utf-8",
    )
    _tool_shim._verify_brick_wall_or_raise(claude_md, crewmate_id)
    # Step 4: register BEFORE tmux launch (H6 register-before-spawn invariant —
    # the broker's _async_bind correlates ?ht=T to the registered session; if register
    # fires AFTER the child connects, the token is unrecognised → WAKE fails). Raises
    # on failure — spawn MUST NOT proceed silently past a failed register.
    await _tool_shim.get_broker().register(session_id, hermes_id, T)
    _log.info(
        "dispatch: broker.register OK crewmate=%s session=%s", crewmate_id[:8], session_id[:8]
    )

    prompt_file = workdir / "prompt.txt"
    prompt_file.write_text(launch_prompt, encoding="utf-8")

    extra_str = " ".join(shlex.quote(a) for a in (extra_args or []))
    launch_sh = workdir / "launch.sh"
    # Step 5: launch `claude` WITH the channel-wake dev-flag + --session-id. The
    # --dangerously-load-development-channels server:hermes flag loads the channel-wake patch
    # so the session RECEIVES Hermes server wake-push — re-run#20: without it the session
    # connects (comm=True) but #HERMES-WAKE never renders → woke=False. Mirrors the proven
    # issue_launch wake mechanics (tool_shim.py:544-564); the launch dialog the flag raises is
    # dismissed by the post-launch 2-Enter below. (WAKE-path-scoped re-add of the flag #52
    # dropped — see the re-run#20 root-cause memo.)
    launch_sh.write_text(
        "#!/bin/bash\n"
        f"PROMPT=$(cat {shlex.quote(str(prompt_file))})\n"
        "exec claude "
        f"--model {_CLAUDE_MODEL} "
        "--dangerously-load-development-channels server:hermes "
        f'--session-id {session_id} {extra_str} "$PROMPT"\n',
        encoding="utf-8",
    )
    launch_sh.chmod(0o755)

    crews_session = _ensure_crews_session(parent_agent_id)
    # _crewmate_window_name produces "crewmate-<id_short>" — letter-leading + hyphen-containing so
    # tmux CANNOT parse the target as a window index (bare all-decimal id_short ≈ 2.3% of UUIDs
    # were silently misrouted; this is the single source of truth for every tmux target below).
    crewmate_win = _crewmate_window_name(crewmate_id)

    subprocess.run(
        [
            "tmux",
            "new-window",
            "-d",
            "-t",
            f"{crews_session}:",
            "-n",
            crewmate_win,
            "-c",
            str(workdir),
            str(launch_sh),
        ],
        check=True,
    )
    _log.info(
        "dispatch: spawned crewmate pane %s:%s", crews_session, crewmate_id[:8]
    )

    _emit_event(
        "crewmate_spawned",
        {
            "crewmate_id": crewmate_id,
            "crew_id": crew_id,
            "parent_agent_id": parent_agent_id,
            "dispatched_at": dispatched_at_iso,
        },
    )

    # Post-launch: dismiss the CC channels-flag confirmation dialog raised by
    # --dangerously-load-development-channels (Option 1 default-highlighted; Enter confirms).
    # ★ LOAD-BEARING (not polish): the flag WITHOUT a working dismiss leaves the session wedged
    # at the dialog → channel-conn never establishes → no wakes land, AND the CC sits frozen
    # (the 2026-05-27 incident: 24 crewmate CCs stuck on launch dialogs, ~2.3GB RAM). STANDING
    # requirement per ~/Projects/ideas/kyle/argus-v3/2026-05-27-ceo-flag-crews-spawn-trust-prompt.md
    # Item 2 (the spawn MUST handle BOTH the trust-folder AND the --dangerously dialog,
    # auto-dismiss via send-keys). 2 Enters, spaced (mirrors issue_launch:556-564); returncode
    # logged on non-zero (a silently-undismissed dialog MUST surface — CEO load-bearing-dismiss
    # flag). A missing dialog (already-trusted / CC build without it) returns non-zero but is
    # tolerated; we log rather than raise so that case remains a harmless no-op.
    crewmate_pane = f"{crews_session}:{crewmate_win}"
    await asyncio.sleep(_DIALOG_DISMISS_DELAY_S)
    _rc1 = subprocess.run(
        ["tmux", "send-keys", "-t", crewmate_pane, "Enter"], check=False
    ).returncode
    if _rc1 != 0:
        _log.warning(
            "dispatch: crewmate dismiss send-keys-1 rc=%d for pane %s "
            "(dialog may not have appeared or pane gone)",
            _rc1, crewmate_pane,
        )
    await asyncio.sleep(_DIALOG_DISMISS_REPEAT_S)
    _rc2 = subprocess.run(
        ["tmux", "send-keys", "-t", crewmate_pane, "Enter"], check=False
    ).returncode
    if _rc2 != 0:
        _log.warning(
            "dispatch: crewmate dismiss send-keys-2 rc=%d for pane %s "
            "(dialog may not have appeared or pane gone)",
            _rc2, crewmate_pane,
        )

    return {
        "crewmate_id": crewmate_id,
        "hermes_id": hermes_id,  # DNS-label-compliant registered id (single source of truth)
        "window_name": crewmate_win,  # unambiguous tmux window name (single source of truth)
        "status": "active",
        "dispatched_at": dispatched_at_iso,
    }
