"""Background-process tracking for exec-pane sessions.

Tracks processes that survive across run_command invocations (e.g., `npm run
dev &`). Uses (pid, start_time) pairs — NOT bare PIDs — to detect PID reuse
after long-running sessions (CR-C known risk #3).

Design choices:
- start_time source: `ps -o lstart= -p <pid>`. Readable; unique per process
  instance (resolution ~1s; sufficient for PID-reuse detection).
- Refresh trigger: called by queue.py after each command completes. Periodic
  polling adds complexity for marginal benefit and risks race conditions.
  queue.py requires a minor modification (flagged in W3 completion report).
- shell_pid sourcing (brief rec. i): query `tmux display-message #{pane_pid}`
  INSIDE refresh_session. Caller (queue.py) passes pane_id (which it already
  has); this module owns the tmux lookup. Keeps queue.py free of tmux coupling.
- Zombie filter: approach (b) — accept transient stale entries; next refresh
  cleans them up. ps -o lstart= fails for zombies (exit immediately), so
  they're skipped naturally.
"""
from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass

_log = logging.getLogger(__name__)

# Per-session registry: session_id -> { (pid, start_time): BgProc }
_bg_procs: dict[str, dict[tuple[int, str], "BgProc"]] = {}


@dataclass(frozen=True)
class BgProc:
    pid: int
    start_time: str   # from `ps -o lstart= -p <pid>`; opaque string
    cmd_summary: str  # from `ps -o args= -p <pid>`; truncated for readability


def refresh_session(session_id: str, pane_id: str) -> None:
    """Re-query pgrep --parent <shell_pid> and reconcile the per-session
    registry. Called by queue.py's _dispatch after each command completes.
    Queries the shell PID from tmux internally (brief recommendation i).

    Reconciliation:
      - For each (pid, start_time) in pgrep output: add to registry if missing.
      - For each (pid, start_time) in registry NOT in pgrep output: remove
        (process is dead OR PID reused with a different start_time).
    """
    shell_pid = _get_shell_pid(pane_id)
    if shell_pid is None:
        return
    current = _snapshot(shell_pid)

    if session_id not in _bg_procs:
        _bg_procs[session_id] = {}

    registry = _bg_procs[session_id]

    # Add new processes.
    for key, proc in current.items():
        if key not in registry:
            registry[key] = proc
            _log.debug("bg_procs: tracking pid=%d (%s)", proc.pid, proc.cmd_summary)

    # Remove dead / PID-reused processes.
    stale = [k for k in registry if k not in current]
    for key in stale:
        _log.debug("bg_procs: removing stale pid=%d", key[0])
        del registry[key]


def get_background_procs(session_id: str) -> list[BgProc]:
    """Return tracked background processes for session_id.

    Returns [] if session has no tracked procs or session is unknown.
    Used by W4's MCP resource handler at mcp://sessions/{id}/background_procs.
    """
    return list(_bg_procs.get(session_id, {}).values())


def _get_shell_pid(pane_id: str) -> int | None:
    r = subprocess.run(
        ["tmux", "display-message", "-p", "-t", pane_id, "#{pane_pid}"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return int(r.stdout.strip())
    except ValueError:
        return None


def _snapshot(shell_pid: int) -> dict[tuple[int, str], BgProc]:
    """Query pgrep for current children of shell_pid; return keyed by
    (pid, start_time). Processes whose start_time cannot be retrieved
    (zombies, already-exited) are silently skipped."""
    child_pids = _get_children(shell_pid)
    result: dict[tuple[int, str], BgProc] = {}
    for pid in child_pids:
        start_time = _get_start_time(pid)
        if start_time is None:
            continue
        cmd_summary = _get_cmd_summary(pid)
        key = (pid, start_time)
        result[key] = BgProc(pid=pid, start_time=start_time, cmd_summary=cmd_summary)
    return result


def _get_children(shell_pid: int) -> list[int]:
    r = subprocess.run(
        ["pgrep", "--parent", str(shell_pid)],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        return []
    return [int(p) for p in r.stdout.split() if p.strip()]


def _get_start_time(pid: int) -> str | None:
    r = subprocess.run(
        ["ps", "-o", "lstart=", "-p", str(pid)],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return r.stdout.strip()


def _get_cmd_summary(pid: int) -> str:
    r = subprocess.run(
        ["ps", "-o", "args=", "-p", str(pid)],
        capture_output=True,
        text=True,
    )
    raw = r.stdout.strip() if r.returncode == 0 else ""
    return raw[:120] if raw else "<unknown>"
