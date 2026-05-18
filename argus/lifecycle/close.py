"""Session graceful + force close primitives.

close_session(agent_id, graceful=True) issues /exit send-keys to the CC pane,
waits up to 10 seconds for the process to terminate, then escalates to
process-group kill via setsid + kill(-pid). force=True skips the graceful
phase entirely.

Audit log payload (per joint schema memo §4):
    {"agent_id": ..., "mode": "graceful"|"force", "close_ts": int,
     "exit_path": "exit_send_keys"|"setsid_kill"|"force_kill"}
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from typing import Literal, Protocol

from argus._interfaces import Database
from argus.db import get_db

_log = logging.getLogger(__name__)

_POLL_INTERVAL: float = 0.25   # seconds between pid-alive polls
_SIGTERM_WAIT: float = 2.0     # seconds between SIGTERM and SIGKILL


# ---------------------------------------------------------------------------
# AuditLogWriter protocol + concrete implementation
# ---------------------------------------------------------------------------


class AuditLogWriter(Protocol):
    """Injected dependency for writing audit_log rows asynchronously."""

    async def write(
        self, *, source: str, agent_id: str, event_type: str, details: str
    ) -> None: ...


class AsyncAuditWriter:
    """Concrete AuditLogWriter backed by the argus Database Protocol."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def write(
        self, *, source: str, agent_id: str, event_type: str, details: str
    ) -> None:
        await self._db.execute(
            "INSERT INTO audit_log"
            " (ts, source, agent_id, plugin_id, event_type, details)"
            " VALUES (?, ?, ?, NULL, ?, ?)",
            (int(time.time() * 1000), source, agent_id, event_type, details),
        )


# ---------------------------------------------------------------------------
# Public result type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CloseResult:
    agent_id: str
    mode: Literal["graceful", "force"]
    exit_path: Literal["exit_send_keys", "setsid_kill", "force_kill"]
    close_ts: int
    pid_was_alive: bool  # True if process-group escalation was needed


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------

_SQL_CHECK_SESSION = (
    "SELECT status FROM sessions WHERE agent_id = ?"
    " ORDER BY created_at DESC LIMIT 1"
)
_SQL_RESOLVE_PANE = (
    "SELECT tmux_session_name FROM claimed_sessions"
    " WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1"
)


# ---------------------------------------------------------------------------
# Tmux + process helpers
# ---------------------------------------------------------------------------


def _pane_pid(session_name: str) -> int | None:
    """Return the shell PID of the CC pane via tmux display-message."""
    try:
        r = subprocess.run(
            ["tmux", "display-message", "-p", "-t", session_name, "#{pane_pid}"],
            check=True,
            capture_output=True,
            text=True,
        )
        return int(r.stdout.strip())
    except (subprocess.CalledProcessError, ValueError):
        _log.warning("close: cannot get pane PID for session %r", session_name)
        return None


def _cc_child_pid(shell_pid: int) -> int | None:
    """Return the PID of the CC process (first child of shell_pid), or None."""
    r = subprocess.run(
        ["pgrep", "--parent", str(shell_pid)],
        capture_output=True,
        text=True,
    )
    pids = [int(p) for p in r.stdout.split() if p.strip()]
    return min(pids) if pids else None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists but unprivileged to signal


async def _poll_dead(pid: int, timeout: float) -> bool:
    """Return True if pid dies within timeout seconds, False if still alive."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not _pid_alive(pid):
            return True
        await asyncio.sleep(_POLL_INTERVAL)
    return not _pid_alive(pid)


async def _force_kill(shell_pid: int) -> Literal["setsid_kill", "force_kill"]:
    """Kill the process group via SIGTERM → SIGKILL. Returns exit_path."""
    try:
        pgid = os.getpgid(shell_pid)
    except ProcessLookupError:
        return "setsid_kill"

    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return "setsid_kill"

    if await _poll_dead(shell_pid, _SIGTERM_WAIT):
        return "setsid_kill"

    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        return "setsid_kill"

    await asyncio.sleep(0.5)
    return "force_kill"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def close_session(
    agent_id: str,
    *,
    graceful: bool = True,
    audit_writer: AuditLogWriter,
    grace_seconds: int = 10,
) -> CloseResult:
    """Close session by agent_id. See module docstring for behavior.

    Idempotency: sessions with status='closed' return immediately without an
    audit write (no-op return; tl-lifecycle preference documented in STATUS_REPORT).

    Error path: if tmux send-keys returns non-zero (window gone), falls through
    to force-kill path; never raises unless agent_id is unknown or unclaimed.
    """
    db = await get_db()

    session_row = await db.fetch_one(_SQL_CHECK_SESSION, (agent_id,))
    if session_row is None:
        raise ValueError(f"close_session: unknown agent_id {agent_id!r}")
    if str(session_row[0]) == "closed":
        _log.info("close_session: %r already closed; no-op return", agent_id)
        return CloseResult(
            agent_id=agent_id,
            mode="graceful" if graceful else "force",
            exit_path="exit_send_keys",
            close_ts=int(time.time()),
            pid_was_alive=False,
        )

    pane_row = await db.fetch_one(_SQL_RESOLVE_PANE, (agent_id,))
    if pane_row is None:
        raise ValueError(f"close_session: no active claim found for {agent_id!r}")
    session_name = str(pane_row[0])
    close_ts = int(time.time())

    shell_pid = _pane_pid(session_name)

    if graceful and shell_pid is not None:
        ok = (
            subprocess.run(
                ["tmux", "send-keys", "-t", session_name, "-l", "/exit"],
                capture_output=True,
            ).returncode
            == 0
        )
        if ok:
            subprocess.run(
                ["tmux", "send-keys", "-t", session_name, "Enter"],
                capture_output=True,
            )
        else:
            _log.warning(
                "close_session: send-keys /exit failed for %r; falling through to force",
                agent_id,
            )

        cc_pid = _cc_child_pid(shell_pid)
        if cc_pid is None or await _poll_dead(cc_pid, grace_seconds):
            result = CloseResult(
                agent_id=agent_id,
                mode="graceful",
                exit_path="exit_send_keys",
                close_ts=close_ts,
                pid_was_alive=False,
            )
            await _emit_closed(audit_writer, result)
            return result

    pid_was_alive = shell_pid is not None
    exit_path = (
        await _force_kill(shell_pid) if shell_pid is not None else "setsid_kill"
    )
    mode: Literal["graceful", "force"] = "force" if not graceful else "graceful"
    result = CloseResult(
        agent_id=agent_id,
        mode=mode,
        exit_path=exit_path,
        close_ts=close_ts,
        pid_was_alive=pid_was_alive,
    )
    await _emit_closed(audit_writer, result)
    return result


async def _emit_closed(audit_writer: AuditLogWriter, result: CloseResult) -> None:
    details = json.dumps(
        {
            "agent_id": result.agent_id,
            "close_ts": result.close_ts,
            "exit_path": result.exit_path,
            "mode": result.mode,
        },
        sort_keys=True,
    )
    await audit_writer.write(
        source="core",
        agent_id=result.agent_id,
        event_type="session_closed",
        details=details,
    )
