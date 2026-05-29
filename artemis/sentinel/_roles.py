"""Phase 4 Sentinel — 4 native Python roles.

All four roles are deterministic Python; NO `claude -p`.
Each role function takes the pane snapshot + DB + config + injectable alert sender.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import subprocess
import time
from typing import TYPE_CHECKING, Any

from artemis.sentinel._state import (
    _ROLE2,
    _ROLE3,
    clear_hash_state,
    compute_sha256,
    get_all_baselines,
    get_cooldown_until,
    get_hash_state,
    get_permission_times,
    get_primary_respawn_state,
    set_cooldown_until,
    set_hash_state,
    set_permission_times,
    set_primary_respawn_state,
)
from artemis.sentinel._types import AlertPayload, InternalSender, PaneInfo

if TYPE_CHECKING:
    from artemis.db import Database
    from artemis.plugin.event_router import EventRouter

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Role 1 constants (ported from layer1-check.sh)
# ---------------------------------------------------------------------------

_PERM_REGEX = re.compile(
    r"which is a sensitive file|Do you want to proceed"
    r"|Quick safety check|trust this folder",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Role 2 constants (ported from layer1-check.sh v2.8)
# ---------------------------------------------------------------------------

_PROMPT_MARKER = "❯"

# ---------------------------------------------------------------------------
# Role 3 constants
# ---------------------------------------------------------------------------

_SHELL_REGEX = re.compile(r"➜|\$ $|claude@|~\$")

# ---------------------------------------------------------------------------
# Tmux helpers
# ---------------------------------------------------------------------------


def _send_keys(pane_target: str, *keys: str) -> None:
    """Send one or more key sequences to a tmux pane."""
    for key in keys:
        subprocess.run(
            ["tmux", "send-keys", "-t", pane_target, key],
            capture_output=True,
        )


def _capture_pane(pane_target: str, lines: int = 25) -> str:
    result = subprocess.run(
        ["tmux", "capture-pane", "-p", "-t", pane_target, "-S", f"-{lines}"],
        capture_output=True,
        text=True,
    )
    return result.stdout if result.returncode == 0 else ""


def _get_pane_pid(pane_target: str) -> int | None:
    result = subprocess.run(
        ["tmux", "display-message", "-t", pane_target, "-p", "#{pane_pid}"],
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        pid_str = result.stdout.strip()
        try:
            return int(pid_str)
        except ValueError:
            pass
    return None


def _get_children(pid: int) -> list[int]:
    result = subprocess.run(
        ["pgrep", "-P", str(pid)],
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return [int(p) for p in result.stdout.split() if p.strip().isdigit()]
    return []


def _proc_name(pid: int) -> str:
    result = subprocess.run(
        ["ps", "-p", str(pid), "-o", "comm="],
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _has_claude_in_tree(shell_pid: int) -> bool:
    """Recursive pgrep tree walk; return True if any 'claude' process found."""
    frontier = [shell_pid]
    visited: set[int] = set()
    while frontier:
        next_frontier: list[int] = []
        for pid in frontier:
            if pid in visited:
                continue
            visited.add(pid)
            if "claude" in _proc_name(pid).lower():
                return True
            next_frontier.extend(_get_children(pid))
        frontier = next_frontier
    return False


# ---------------------------------------------------------------------------
# Role 1 — permission-prompt force-submit
# ---------------------------------------------------------------------------


async def role1_permission_prompt(
    pane: PaneInfo,
    db: "Database",
    event_bus: "EventRouter | None",
    sender: "InternalSender",
    cfg: dict[str, Any],
) -> bool:
    """Detect permission/trust prompts and submit Enter.

    Returns True if a prompt was detected and actioned.
    """
    if not _PERM_REGEX.search(pane.content):
        return False

    pane_target = pane.pane_target

    await asyncio.get_event_loop().run_in_executor(
        None, lambda: _send_keys(pane_target, "Enter")
    )
    _log.info("role1: sent Enter to %s (permission prompt)", pane_target)

    await asyncio.sleep(5)

    recheck = await asyncio.get_event_loop().run_in_executor(
        None, lambda: _capture_pane(pane_target)
    )
    if _PERM_REGEX.search(recheck):
        await asyncio.get_event_loop().run_in_executor(
            None, lambda: _send_keys(pane_target, "Enter")
        )
        _log.info("role1: sent 2nd Enter to %s (prompt still present)", pane_target)

    # Repeat-tracker
    repeat_count = cfg.get("repeat_permission_count", 3)
    window_sec = cfg.get("repeat_permission_window_sec", 300)
    now = int(time.time())
    cutoff = now - window_sec

    times = await get_permission_times(db, pane.window)
    times = [t for t in times if t > cutoff]
    times.append(now)
    await set_permission_times(db, pane.window, times)

    if len(times) >= repeat_count:
        payload = AlertPayload(
            reason="repeated_permission_prompt",
            human_message=(
                f"Window {pane.window!r} has triggered {len(times)} permission prompts "
                f"in the last {window_sec}s — possible stuck approval loop."
            ),
            recovery_hint="Check the session; it may need manual intervention.",
        )
        await _emit_alert(event_bus, pane.window, payload, "repeated_permission")
        await sender.send(pane.window, payload, kind="repeated_permission")
        await sender.send("#ceo", payload, kind="repeated_permission")

    return True


# ---------------------------------------------------------------------------
# Role 2 — tag-driven send-keys
# ---------------------------------------------------------------------------


async def role2_tag_driven(
    pane: PaneInfo,
    db: "Database",
    event_bus: "EventRouter | None",
    sender: "InternalSender",
    cfg: dict[str, Any],
) -> bool:
    """Detect configured tags in the input field and submit Enter.

    Returns True if a tag was found and Enter was injected.
    """
    tags: list[str] = cfg.get("tags", ["#SEND-KEYS", "#HERMES", "#USAGE-ALERT"])
    cooldown_sec: int = cfg.get("tag_cooldown_sec", 30)
    hash_backoff_threshold: int = cfg.get("tag_hash_backoff_threshold", 4)
    hash_backoff_cooldown: int = cfg.get("tag_hash_backoff_cooldown_sec", 120)

    now = int(time.time())
    cooldown_until = await get_cooldown_until(db, _ROLE2, pane.window)
    if cooldown_until > now:
        return False

    input_area = _extract_input_area(pane.content)
    if input_area is None:
        return False

    matched_tag = None
    for tag in tags:
        if tag in input_area:
            matched_tag = tag
            break

    if matched_tag is None:
        await clear_hash_state(db, pane.window)
        return False

    # Hash-based prediction-text backoff (ported from V2.8.5/2.8.6)
    current_hash = hashlib.sha256(input_area.encode()).hexdigest()[:16]
    last_hash, count = await get_hash_state(db, pane.window)

    if current_hash == last_hash:
        new_count = count + 1
    else:
        new_count = 1

    if new_count >= hash_backoff_threshold:
        # Likely CC prediction-text; back off
        await set_cooldown_until(db, _ROLE2, pane.window, now + hash_backoff_cooldown)
        await set_hash_state(db, pane.window, "", 0)
        _log.debug(
            "role2: hash-backoff for %s (unchanged %d times) — likely prediction text",
            pane.window,
            new_count,
        )
        return False

    await asyncio.get_event_loop().run_in_executor(
        None, lambda: _send_keys(pane.pane_target, "Enter")
    )
    _log.info("role2: injected Enter to %s (tag: %s)", pane.window, matched_tag)

    await set_cooldown_until(db, _ROLE2, pane.window, now + cooldown_sec)
    await set_hash_state(db, pane.window, current_hash, new_count)
    return True


def _extract_input_area(content: str) -> str | None:
    """Find the ❯ prompt line and return up to 4 lines starting there.

    Returns None if no prompt marker found (not at CC input field).
    """
    lines = content.splitlines()
    tail = lines[-12:] if len(lines) > 12 else lines
    prompt_idx = None
    for i, line in enumerate(tail):
        if _PROMPT_MARKER in line:
            prompt_idx = i
    if prompt_idx is None:
        return None
    return "\n".join(tail[prompt_idx : prompt_idx + 4])


# ---------------------------------------------------------------------------
# Role 3 — crashed-shell recovery (incl. primary)
# ---------------------------------------------------------------------------


async def role3_crashed_shell(
    pane: PaneInfo,
    db: "Database",
    event_bus: "EventRouter | None",
    sender: "InternalSender",
    cfg: dict[str, Any],
) -> bool:
    """Detect crashed shell (no claude in process tree) and attempt recovery.

    Returns True if a crash was detected (regardless of recovery outcome).
    """
    cooldown_sec: int = cfg.get("crashed_shell_cooldown_sec", 1800)
    primary_respawn_window_min: int = cfg.get("primary_respawn_window_min", 15)
    primary_respawn_max: int = cfg.get("primary_respawn_max", 3)

    now = int(time.time())
    cooldown_until = await get_cooldown_until(db, _ROLE3, pane.window)
    if cooldown_until > now:
        return False

    # Regex fast-path: secondary signal — a bare shell prompt suggests crash
    regex_hint = bool(_SHELL_REGEX.search(pane.content))

    # Process-investigation PRIMARY: check for claude in process tree
    shell_pid = await asyncio.get_event_loop().run_in_executor(
        None, lambda: _get_pane_pid(pane.pane_target)
    )
    if shell_pid is None:
        # Can't determine — skip
        return False

    claude_alive = await asyncio.get_event_loop().run_in_executor(
        None, lambda: _has_claude_in_tree(shell_pid)
    )

    if claude_alive:
        # Claude is alive — healthy (even if regex hint fired)
        return False

    # Shell-only: claude is NOT in the process tree → crashed shell
    _log.info(
        "role3: crashed shell detected on %s (regex_hint=%s, shell_pid=%d)",
        pane.pane_target,
        regex_hint,
        shell_pid,
    )

    # Look up session info for recovery
    session_row = await db.fetch_one(
        """SELECT cs.claimed_by_agent_id, cs.launch_command
           FROM claimed_sessions cs
           WHERE cs.tmux_session_name = ? AND cs.status = 'active'""",
        (pane.window,),
    )

    if session_row is None:
        _log.warning("role3: no active claimed_session for window %s", pane.window)
        await _alert_crash(pane, sender, event_bus, reason="no_session_record")
        await set_cooldown_until(db, _ROLE3, pane.window, now + cooldown_sec)
        return True

    agent_id, launch_command_raw = session_row

    # Check if this is the primary session
    primary_row = await db.fetch_one(
        "SELECT id FROM sessions WHERE agent_id = ? AND is_primary = 1",
        (agent_id,),
    )
    is_primary = primary_row is not None

    if is_primary:
        await _role3_primary_recovery(
            pane=pane,
            db=db,
            sender=sender,
            event_bus=event_bus,
            agent_id=agent_id,
            launch_command_raw=launch_command_raw,
            primary_respawn_window_min=primary_respawn_window_min,
            primary_respawn_max=primary_respawn_max,
            cooldown_sec=cooldown_sec,
        )
    else:
        await _role3_regular_recovery(
            pane=pane,
            db=db,
            sender=sender,
            event_bus=event_bus,
            agent_id=agent_id,
            launch_command_raw=launch_command_raw,
            cooldown_sec=cooldown_sec,
        )

    return True


async def _role3_regular_recovery(
    pane: PaneInfo,
    db: "Database",
    sender: "InternalSender",
    event_bus: "EventRouter | None",
    agent_id: str,
    launch_command_raw: str | None,
    cooldown_sec: int,
) -> None:
    """Attempt to resume a crashed non-primary session via claude --resume."""
    import json as _json

    now = int(time.time())

    if not launch_command_raw:
        _log.warning("role3: no launch_command for window %s; alerting only", pane.window)
        await _alert_crash(pane, sender, event_bus, reason="no_launch_command")
        await set_cooldown_until(db, _ROLE3, pane.window, now + cooldown_sec)
        return

    try:
        lc = _json.loads(launch_command_raw)
        session_id = lc.get("session_id") or agent_id
    except (ValueError, TypeError):
        session_id = agent_id

    pane_target = pane.pane_target

    # Clear any stuck input, then resume
    await asyncio.get_event_loop().run_in_executor(
        None,
        lambda: (
            _send_keys(pane_target, "C-c"),
            _send_keys(pane_target, "C-u"),
        ),
    )
    await asyncio.sleep(0.5)
    resume_cmd = f"claude --resume {session_id}"
    await asyncio.get_event_loop().run_in_executor(
        None, lambda: _send_keys(pane_target, resume_cmd, "Enter")
    )
    _log.info("role3: sent '%s' to %s", resume_cmd, pane_target)

    # Wait for recovery (15-20s) then verify
    await asyncio.sleep(18)
    restored = await _verify_recovery(pane_target)

    if restored:
        _log.info("role3: recovery verified for %s", pane.window)
        await set_cooldown_until(db, _ROLE3, pane.window, now + cooldown_sec)
        await _alert_crash(
            pane,
            sender,
            event_bus,
            reason="crashed_shell_recovered",
        )
    else:
        _log.warning("role3: recovery NOT verified for %s — alerting", pane.window)
        await set_cooldown_until(db, _ROLE3, pane.window, now + cooldown_sec)
        await _alert_crash(pane, sender, event_bus, reason="recovery_failed")


async def _role3_primary_recovery(
    pane: PaneInfo,
    db: "Database",
    sender: "InternalSender",
    event_bus: "EventRouter | None",
    agent_id: str,
    launch_command_raw: str | None,
    primary_respawn_window_min: int,
    primary_respawn_max: int,
    cooldown_sec: int,
) -> None:
    """Primary crash: check short-circuit, then alert for external respawn."""
    now = int(time.time())
    window_sec = primary_respawn_window_min * 60

    count, window_start = await get_primary_respawn_state(db)

    # Reset window if expired
    if now - window_start > window_sec:
        count = 0
        window_start = now

    count += 1
    await set_primary_respawn_state(db, count, window_start)

    if count >= primary_respawn_max:
        # Short-circuit: critical alert
        payload = AlertPayload(
            reason="primary_respawn_critical",
            human_message=(
                f"Primary session crashed {count} times in the last "
                f"{primary_respawn_window_min}min. Short-circuit triggered — "
                f"no more auto-respawn attempts. Manual intervention required."
            ),
            recovery_hint=(
                "Investigate root cause before manually relaunching the primary session."
            ),
        )
        _log.critical(
            "role3: PRIMARY short-circuit after %d respawns in %dmin",
            count,
            primary_respawn_window_min,
        )
        await _emit_alert(event_bus, pane.window, payload, "primary_respawn_critical")
        await sender.send("#ceo", payload, kind="primary_respawn_critical")
        await set_cooldown_until(db, _ROLE3, pane.window, now + cooldown_sec)
        return

    # Issue alert for external respawn (primary respawn requires Phase 2/3-H mint-token
    # infrastructure — stub alert so orchestrator can act)
    payload = AlertPayload(
        reason="primary_crashed",
        human_message=(
            f"Primary session (window={pane.window!r}, agent_id={agent_id!r}) crashed. "
            f"Respawn attempt {count}/{primary_respawn_max}. "
            f"Launch command stored; fresh bootstrap token required for respawn."
        ),
        recovery_hint=(
            "Orchestrator should mint a primary-bootstrap token and relaunch "
            f"using stored launch_command for agent_id={agent_id!r}."
        ),
    )
    _log.warning(
        "role3: PRIMARY crashed (%s) — respawn alert #%d/%d",
        pane.window,
        count,
        primary_respawn_max,
    )
    await _emit_alert(event_bus, pane.window, payload, "primary_crashed")
    await sender.send("#ceo", payload, kind="primary_crashed")
    await set_cooldown_until(db, _ROLE3, pane.window, now + cooldown_sec)


async def _verify_recovery(pane_target: str) -> bool:
    """Return True if pane shows ❯ and claude is in the process tree."""
    from artemis.exec.session_safety import session_pane_health  # noqa: PLC0415
    health = await session_pane_health(pane_target)
    return health.at_prompt and health.claude_alive


async def _alert_crash(
    pane: PaneInfo,
    sender: "InternalSender",
    event_bus: "EventRouter | None",
    reason: str,
) -> None:
    msg_map = {
        "crashed_shell_recovered": (
            f"Session {pane.window!r} crashed and was auto-recovered via claude --resume.",
            "Verify session is functioning correctly.",
        ),
        "recovery_failed": (
            f"Session {pane.window!r} crashed. Recovery attempt failed — "
            "manual intervention needed.",
            "SSH in and check the tmux window; manually resume if needed.",
        ),
        "no_launch_command": (
            f"Session {pane.window!r} crashed but no launch_command found — cannot auto-recover.",
            "Manually relaunch the session.",
        ),
        "no_session_record": (
            f"Session {pane.window!r} crashed but no claimed_sessions record found.",
            "Manually relaunch the session.",
        ),
    }
    human_msg, hint = msg_map.get(reason, (f"Session {pane.window!r} alert: {reason}", ""))
    payload = AlertPayload(
        reason=reason,
        human_message=human_msg,
        recovery_hint=hint,
    )
    await _emit_alert(event_bus, pane.window, payload, reason)
    await sender.send(pane.window, payload, kind=reason)
    await sender.send("#ceo", payload, kind=reason)


# ---------------------------------------------------------------------------
# Role 4 — foundation integrity
# ---------------------------------------------------------------------------


async def role4_foundation_integrity(
    db: "Database",
    event_bus: "EventRouter | None",
    sender: "InternalSender",
    cfg: dict[str, Any],
) -> list[str]:
    """Check SHA256 of all tracked baselines vs stored hashes.

    Returns list of mismatched file paths (empty = all OK).
    Alert-only; no auto-fix.
    """
    baselines = await get_all_baselines(db)
    if not baselines:
        return []

    mismatches: list[str] = []
    for path, expected_hash in baselines.items():
        actual = await asyncio.get_event_loop().run_in_executor(
            None, lambda p=path: compute_sha256(p)
        )
        if actual is None:
            mismatches.append(f"{path}:missing")
            _log.warning("role4: baseline file missing: %s", path)
        elif actual != expected_hash:
            mismatches.append(f"{path}:hash_mismatch")
            _log.warning(
                "role4: hash mismatch for %s (expected=%s actual=%s)",
                path,
                expected_hash[:8],
                actual[:8],
            )

    if mismatches:
        payload = AlertPayload(
            reason="foundation_mismatch",
            human_message=(
                f"Foundation integrity violation — {len(mismatches)} file(s) changed: "
                + ", ".join(mismatches[:5])
                + ("..." if len(mismatches) > 5 else "")
            ),
            recovery_hint=(
                "Investigate why baseline files changed. If intentional, run "
                "artemis_foundation_baseline_update to re-ground."
            ),
        )
        await _emit_alert(event_bus, "foundation", payload, "foundation_mismatch")
        await sender.send("#ceo", payload, kind="foundation_mismatch")

    return mismatches


# ---------------------------------------------------------------------------
# Event emission helper
# ---------------------------------------------------------------------------


async def _emit_alert(
    event_bus: "EventRouter | None",
    scope: str,
    payload: AlertPayload,
    kind: str,
) -> None:
    if event_bus is None:
        return
    try:
        await event_bus.broadcast(
            "argus.alert.emitted",
            {
                "scope": scope,
                "kind": kind,
                "reason": payload.reason,
                "human_message": payload.human_message,
            },
        )
    except Exception:
        _log.warning("_emit_alert: broadcast failed for %s/%s", scope, kind, exc_info=True)
