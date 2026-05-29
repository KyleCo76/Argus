"""Signal escalation for exec-pane command cancellation.

interrupt_session contract (CONSUMED by Phase D; NOT implemented here):

Phase D's lifecycle layer publishes an `interrupt_session(agent_id)` operation
that is DISTINCT from `cancel_command`:

- cancel_command (THIS module): targets a single in-flight command on the EXEC
  pane (the lazy-spawned artemis-exec-<session_id> tmux pane). SIGTERM→SIGKILL
  to the command's process group. Does NOT interrupt the CC process itself.

- interrupt_session (Phase D): targets the CC pane (NOT the exec pane). Sends
  Ctrl+C via `tmux send-keys -t <cc-pane-id> C-c`. Used to interrupt CC's
  current generation, not to cancel a bash command.

The contract Phase D depends on:
- These two operations route to DIFFERENT panes. cancel_command uses the
  exec pane (from artemis.exec.pane.get_or_create_pane); interrupt_session
  uses the CC session's primary pane (Phase D's surface).
- Argus' MCP tool registration (Phase C's `cancel_command` MCP tool vs Phase
  D's `interrupt_session` MCP tool) must NOT route the same caller's intent
  to the wrong pane.

This contract is locked HERE (Phase C) and CONSUMED there (Phase D). Phase C
does NOT implement interrupt_session.
"""
from __future__ import annotations

import asyncio
import logging
import subprocess

_log = logging.getLogger(__name__)
_GRACE_SECONDS: float = 5.0


class ProcessGroupSignaller:
    """Implements queue.SignalHandler. Stateless; each cancel() call is
    independent."""

    async def cancel(self, pane_id: str, cmd_id: str) -> None:
        """Cancel the foreground command on the pane via SIGTERM, then
        SIGKILL after _GRACE_SECONDS if still alive.

        Idempotent: if no command is running, returns cleanly. If the
        process exits between TERM and KILL, KILL is suppressed.
        """
        shell_pid = _get_shell_pid(pane_id)
        if shell_pid is None:
            return

        child_pids = _get_children(shell_pid)
        if not child_pids:
            return

        # Pick the leader (lowest PID from pgrep output); kill its PGID to
        # take out whole pipelines.
        leader_pid = min(child_pids)
        pgid = _get_pgid(leader_pid)
        if pgid is None:
            return

        _kill_pgid(pgid, "TERM")
        await _wait_for_death(pgid)
        if _pgid_alive(pgid):
            _kill_pgid(pgid, "KILL")


def _get_shell_pid(pane_id: str) -> int | None:
    try:
        result = subprocess.run(
            ["tmux", "display-message", "-p", "-t", pane_id, "#{pane_pid}"],
            check=True,
            capture_output=True,
            text=True,
        )
        return int(result.stdout.strip())
    except (subprocess.CalledProcessError, ValueError):
        _log.warning("signals: could not get shell PID for pane %s", pane_id)
        return None


def _get_children(shell_pid: int) -> list[int]:
    result = subprocess.run(
        ["pgrep", "--parent", str(shell_pid)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return []
    return [int(p) for p in result.stdout.split() if p.strip()]


def _get_pgid(pid: int) -> int | None:
    result = subprocess.run(
        ["ps", "-o", "pgid=", "-p", str(pid)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return None
    try:
        return int(result.stdout.strip())
    except ValueError:
        return None


def _kill_pgid(pgid: int, sig: str) -> None:
    # `-- -<pgid>` sends the signal to the entire process group.
    subprocess.run(
        ["kill", f"-{sig}", "--", f"-{pgid}"],
        capture_output=True,
    )


def _pgid_alive(pgid: int) -> bool:
    result = subprocess.run(
        ["kill", "-0", "--", f"-{pgid}"],
        capture_output=True,
    )
    return result.returncode == 0


async def _wait_for_death(pgid: int) -> None:
    """Poll every 100ms for up to _GRACE_SECONDS; return early if dead."""
    deadline = asyncio.get_event_loop().time() + _GRACE_SECONDS
    while asyncio.get_event_loop().time() < deadline:
        if not _pgid_alive(pgid):
            return
        await asyncio.sleep(0.1)
