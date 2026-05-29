"""Per-session lazy-spawned tmux exec pane.

Each managed CC session gets exactly one exec pane, created on first
get_or_create_pane() call. Panes live in dedicated windows (named
artemis-exec-<session_id>) inside the existing 'claude' tmux session.

Design — new-window isolation (option a): decouples exec-pane lifetime from
the CC pane's window. Closing a CC window does NOT auto-kill the exec pane;
cleanup is explicit via close_pane(). Same tmux session for easy inspection.

Shell: zsh-primary (/bin/zsh -i). The spawned interactive shell is always zsh;
state_echo.py's printf block is portable to bash as well.

Caching: module-level _panes dict. Python GIL + queue.py's per-session
asyncio.Lock ensure safe concurrent access across sessions for v1.

All subprocess calls use list form (not shell=True) — subprocess passes args
directly to exec, so session_id metacharacters never reach a shell interpreter.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass

_TMUX_SESSION = "claude"

_panes: dict[str, ExecPane] = {}


@dataclass(frozen=True)
class ExecPane:
    """Immutable handle to a per-session tmux exec pane.

    Frozen: pane state lives in tmux, not in this object.
    """

    session_id: str
    pane_id: str    # tmux pane-id like '%23' — for -t targeting
    window_id: str  # tmux window-id like '@36' — for window-level ops
    tty_path: str   # /dev/pts/N — W2's capture.py uses this for pipe-pane


def get_or_create_pane(session_id: str) -> ExecPane:
    """Return cached ExecPane for session_id, or lazy-spawn a new one.

    Creates a new tmux window named artemis-exec-<session_id> running interactive
    zsh inside the 'claude' tmux session. Idempotent for the same session_id.
    """
    if session_id in _panes:
        return _panes[session_id]

    window_name = f"artemis-exec-{session_id}"
    result = subprocess.run(
        [
            "tmux", "new-window",
            "-P", "-F", "#{pane_id}|#{window_id}|#{pane_tty}",
            "-t", f"{_TMUX_SESSION}:",
            "-n", window_name,
            "-d",
            "/bin/zsh", "-i",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    pane_id, window_id, tty_path = result.stdout.strip().split("|")
    pane = ExecPane(
        session_id=session_id,
        pane_id=pane_id,
        window_id=window_id,
        tty_path=tty_path,
    )
    _panes[session_id] = pane
    return pane


def send_line(pane: ExecPane, line: str) -> None:
    """Write a single line + Enter to the pane via tmux send-keys.

    -l (literal mode) prevents tmux from interpreting metacharacters in the
    line content. Enter is sent as a separate send-keys call (the word 'Enter'
    without -l is the tmux key name, not literal text).

    STATE_ECHO_BLOCK contains an embedded newline — the shell treats it as two
    separate commands; the trailing Enter submits any remaining input (harmless
    if empty).
    """
    subprocess.run(
        ["tmux", "send-keys", "-t", pane.pane_id, "-l", line],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["tmux", "send-keys", "-t", pane.pane_id, "Enter"],
        check=True,
        capture_output=True,
    )


def pane_alive(pane: ExecPane) -> bool:
    """Non-blocking liveness check via tmux list-panes -t <window_id>."""
    result = subprocess.run(
        ["tmux", "list-panes", "-t", pane.window_id],
        capture_output=True,
    )
    return result.returncode == 0


def close_pane(pane: ExecPane) -> None:
    """Idempotent cleanup. Kills the tmux pane and removes from cache.

    Silently succeeds if the pane is already dead (kill-pane may return
    non-zero; cache removal is unconditional).
    """
    subprocess.run(
        ["tmux", "kill-pane", "-t", pane.pane_id],
        capture_output=True,
    )
    _panes.pop(pane.session_id, None)
