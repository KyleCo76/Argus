"""Session-safety primitives for Artemis V3 spawn/kill paths.

Fixes the V2 `kill_agent` defect where a bare admin-socket kill returned `ok`
while `claude`/sidecar PIDs survived.  Every spawn/kill path MUST route
through `process_tree_sigkill` (not a bare socket kill) to guarantee no orphan
PID survives.

Public surface (Phase 6 deliverable — FROZEN v1.1):
  - process_tree_sigkill   recursive SIGKILL + tmux kill-window
  - session_pane_health    at_prompt + claude_alive detection
  - verify_launch          PANE_READY / REGISTERED / BOTH poll
  - self_clean_failed_launch  kill + workdir + registry-row teardown

Module path: argus/exec/session_safety.py
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

from artemis.exec import signals

_log = logging.getLogger(__name__)

_POLL_INTERVAL: float = 0.25


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class KillResult:
    killed_pids: list[int]
    window_killed: bool


@dataclass(frozen=True)
class PaneHealth:
    at_prompt: bool
    claude_alive: bool


class ReadinessCheck(Enum):
    REGISTERED = "registered"
    PANE_READY = "pane_ready"
    BOTH = "both"


@dataclass(frozen=True)
class LaunchResult:
    verified: bool
    reason: str | None
    signal_seen: str


# ---------------------------------------------------------------------------
# Registry-status provider Protocol (injectable; real impl is V3-Hermes/Phase-3-H)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RegistryStatus:
    registered: bool
    connection_active: bool


class RegistryStatusProvider(Protocol):
    """Query Hermes per-session registry state.

    The real implementation is Hermes Phase-3-H (registry-status resource).
    Wire the Protocol; mock in tests.  verify_launch requires this when
    readiness includes REGISTERED.
    """

    def get_status(self, session_id: str) -> RegistryStatus:
        """Return registry state for session_id.  May be called from asyncio
        context (sync is acceptable — no I/O in mocks)."""
        ...


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _get_window_id(pane: str) -> str | None:
    """Return the tmux window-id (e.g. '@36') for the given pane target."""
    try:
        result = subprocess.run(
            ["tmux", "display-message", "-p", "-t", pane, "#{window_id}"],
            check=True,
            capture_output=True,
            text=True,
        )
        wid = result.stdout.strip()
        return wid if wid else None
    except subprocess.CalledProcessError:
        _log.warning("session_safety: could not get window_id for pane %s", pane)
        return None


def _get_all_descendants(root_pid: int) -> list[int]:
    """Return the FULL recursive descendant PID list rooted at root_pid.

    Uses repeated pgrep -P calls until the frontier is empty.  The returned
    list is sorted ascending (lowest PID first) — oldest-first kill order.
    Idempotent on already-dead root: returns [].
    """
    all_pids: set[int] = set()
    frontier = [root_pid]
    while frontier:
        next_frontier: list[int] = []
        for pid in frontier:
            children = signals._get_children(pid)
            for child in children:
                if child not in all_pids:
                    all_pids.add(child)
                    next_frontier.append(child)
        frontier = next_frontier
    return sorted(all_pids)


def _proc_name(pid: int) -> str:
    """Return the comm (process name) for pid, or '' if gone."""
    result = subprocess.run(
        ["ps", "-p", str(pid), "-o", "comm="],
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # process exists but we lack permission


def _sigkill_pid(pid: int) -> None:
    try:
        os.kill(pid, 9)
    except ProcessLookupError:
        pass  # already gone — idempotent


def _capture_pane(pane: str) -> str:
    """Return the visible content of the given tmux pane, or '' on failure."""
    result = subprocess.run(
        ["tmux", "capture-pane", "-p", "-t", pane],
        capture_output=True,
        text=True,
    )
    return result.stdout if result.returncode == 0 else ""


def _kill_window(window_id: str) -> bool:
    """Kill the tmux window by window_id.  Returns True on success."""
    result = subprocess.run(
        ["tmux", "kill-window", "-t", window_id],
        capture_output=True,
    )
    return result.returncode == 0


# ---------------------------------------------------------------------------
# Primitive 1: process_tree_sigkill
# ---------------------------------------------------------------------------


async def process_tree_sigkill(
    pane: str,
    *,
    session_id: str | None = None,
) -> KillResult:
    """SIGKILL the full recursive process tree rooted at pane's shell PID.

    Steps:
      1. Resolve shell PID from tmux pane (display-message #{pane_pid}).
      2. Enumerate the FULL recursive descendant tree (pgrep -P repeated
         until no new PIDs — extends signals._get_children direct-only).
      3. SIGKILL each descendant oldest-first (ascending PID order).
      4. tmux kill-window for the pane's window.

    Returns KillResult{killed_pids, window_killed}.

    Documented limits:
      - Zombie processes are already reaped by init; they appear in ps but
        os.kill(pid, 9) is a no-op — safe.
      - True daemon processes that detach from the session (double-fork,
        setsid) are out of scope; they won't appear in the pgrep tree.
      - TIME_WAIT socket residue may linger ~60s after the process tree is
        gone — this is OS-level and outside the kill primitive's scope.

    Idempotent / safe if the pane or processes are already dead.
    """
    shell_pid = signals._get_shell_pid(pane)
    if shell_pid is None:
        _log.warning(
            "process_tree_sigkill: could not resolve shell PID for pane %s "
            "(session_id=%s); skipping process kill",
            pane,
            session_id,
        )
        window_id = _get_window_id(pane)
        window_killed = _kill_window(window_id) if window_id else False
        return KillResult(killed_pids=[], window_killed=window_killed)

    descendants = _get_all_descendants(shell_pid)

    killed: list[int] = []
    for pid in descendants:  # already sorted ascending — oldest-first
        if _pid_alive(pid):
            _sigkill_pid(pid)
            killed.append(pid)
            _log.debug(
                "process_tree_sigkill: SIGKILL pid=%d (session_id=%s)", pid, session_id
            )

    window_id = _get_window_id(pane)
    window_killed = _kill_window(window_id) if window_id else False

    if not window_killed:
        # F3 fallback: tmux kill-window failed (window already gone or tmux error).
        # SIGKILL the shell itself so it cannot linger even if no tmux window exists.
        _sigkill_pid(shell_pid)
        _log.warning(
            "process_tree_sigkill: tmux kill-window failed for pane %s; "
            "SIGKILL'd shell_pid=%d as fallback (session_id=%s)",
            pane,
            shell_pid,
            session_id,
        )

    _log.info(
        "process_tree_sigkill: killed %d PIDs, window_killed=%s (session_id=%s)",
        len(killed),
        window_killed,
        session_id,
    )
    return KillResult(killed_pids=killed, window_killed=window_killed)


# ---------------------------------------------------------------------------
# Primitive 2: session_pane_health
# ---------------------------------------------------------------------------


async def session_pane_health(pane: str) -> PaneHealth:
    """Detect pane liveness: responsive prompt + claude process in tree.

    at_prompt: capture-pane output contains '❯' (the CC prompt indicator).
    claude_alive: a process named 'claude' exists in the pane's recursive
                  process tree.

    Pure detection — no side effects; safely mockable.
    """
    content = _capture_pane(pane)
    at_prompt = "❯" in content

    shell_pid = signals._get_shell_pid(pane)
    claude_alive = False
    if shell_pid is not None:
        descendants = _get_all_descendants(shell_pid)
        for pid in descendants:
            name = _proc_name(pid)
            if "claude" in name.lower():
                claude_alive = True
                break

    return PaneHealth(at_prompt=at_prompt, claude_alive=claude_alive)


# ---------------------------------------------------------------------------
# Primitive 3: verify_launch
# ---------------------------------------------------------------------------


async def verify_launch(
    session_id: str,
    *,
    pane: str,
    workdir: Path,
    timeout_s: float = 15.0,
    readiness: ReadinessCheck = ReadinessCheck.BOTH,
    registry_provider: RegistryStatusProvider | None = None,
) -> LaunchResult:
    """Poll until the session satisfies the requested readiness check.

    ReadinessCheck.PANE_READY:
      Poll session_pane_health until at_prompt AND claude_alive, or timeout.

    ReadinessCheck.REGISTERED:
      Poll registry_provider.get_status(session_id) until connection_active
      (NOT bare registered — a registered-but-wedged session must NOT verify).
      Requires registry_provider to be supplied.

    ReadinessCheck.BOTH (default):
      Both PANE_READY and REGISTERED must pass within timeout_s.

    verify_launch does NOT emit events and does NOT kill on failure.
    The CALLER emits spawn.{succeeded|failed} + argus.session.{registered|
    launch_failed} and calls process_tree_sigkill / self_clean_failed_launch
    per the FROZEN caller contract.

    Returns LaunchResult{verified, reason, signal_seen}.
    """
    if readiness in (ReadinessCheck.REGISTERED, ReadinessCheck.BOTH):
        if registry_provider is None:
            return LaunchResult(
                verified=False,
                reason="registry_provider required for REGISTERED/BOTH readiness",
                signal_seen="none",
            )

    deadline = asyncio.get_event_loop().time() + timeout_s
    pane_ok = readiness == ReadinessCheck.REGISTERED  # skip pane check if REGISTERED-only
    reg_ok = readiness == ReadinessCheck.PANE_READY   # skip registry check if PANE-only

    last_signal = "none"

    while asyncio.get_event_loop().time() < deadline:
        if not pane_ok and readiness in (ReadinessCheck.PANE_READY, ReadinessCheck.BOTH):
            health = await session_pane_health(pane)
            if health.at_prompt and health.claude_alive:
                pane_ok = True
                last_signal = "pane_ready"

        if not reg_ok and readiness in (ReadinessCheck.REGISTERED, ReadinessCheck.BOTH):
            assert registry_provider is not None
            status = registry_provider.get_status(session_id)
            if status.connection_active:
                reg_ok = True
                last_signal = (
                    "connection_active"
                    if last_signal == "none"
                    else f"{last_signal}+connection_active"
                )

        if pane_ok and reg_ok:
            return LaunchResult(verified=True, reason=None, signal_seen=last_signal)

        await asyncio.sleep(_POLL_INTERVAL)

    # Timeout: build a clear reason
    missing: list[str] = []
    if not pane_ok:
        missing.append("pane_ready (at_prompt+claude_alive not seen)")
    if not reg_ok:
        missing.append("connection_active not seen in registry")
    reason = f"timeout after {timeout_s}s: {'; '.join(missing)}"
    return LaunchResult(verified=False, reason=reason, signal_seen=last_signal)


# ---------------------------------------------------------------------------
# Primitive 4: self_clean_failed_launch
# ---------------------------------------------------------------------------


async def self_clean_failed_launch(
    session_id: str,
    *,
    pane: str,
    workdir: Path,
    db: object | None = None,
) -> None:
    """Teardown a failed launch: kill process tree + remove workdir + remove registry row.

    Teardown-parity (LC-T34): kill + workdir + claimed_sessions row are removed
    together so they cannot diverge.  Only the row for THIS session_id is removed.

    db: Database-Protocol instance.  If None, imports get_db() from artemis.db at
    call time (lazy-import avoids circular-load risk in module scope).
    """
    await process_tree_sigkill(pane, session_id=session_id)

    if workdir.exists():
        try:
            shutil.rmtree(workdir)
            _log.info("self_clean_failed_launch: removed workdir %s", workdir)
        except OSError:
            _log.warning(
                "self_clean_failed_launch: failed to remove workdir %s", workdir,
                exc_info=True,
            )

    _db = db
    if _db is None:
        # Lazy-import to avoid circular-load risk at module import time.
        from artemis.db import get_db  # noqa: PLC0415
        _db = get_db()

    try:
        await _db.execute(  # type: ignore[union-attr]
            "DELETE FROM claimed_sessions WHERE claimed_by_agent_id = ?",
            (session_id,),
        )
        _log.info(
            "self_clean_failed_launch: removed claimed_sessions row for session_id=%s",
            session_id,
        )
    except Exception:
        _log.warning(
            "self_clean_failed_launch: failed to remove registry row for session_id=%s",
            session_id,
            exc_info=True,
        )
