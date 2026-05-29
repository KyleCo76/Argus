"""Interactive-prompt detection for exec-pane commands.

Tails the per-command pipe-pane capture file (from W2's capture.py) for known
interactive-prompt patterns and a 15-second silent-wait threshold. On
detection, emits an `interactive_blocked` event via a callback wired by W4.

INVIOLABLE: NO auto-recovery on detection. This module EMITS the event; the
supervisor (CEO / PM / TL / operator) decides whether to send input, cancel,
or escalate. Adding any remediation here is an architectural violation.

Design choices:
- Pattern matching: substring (simpler; DEFAULT_PATTERNS are literal strings
  with no regex metacharacter intent; substring is sufficient and faster).
- Tail window: 256 bytes — large enough for all DEFAULT_PATTERNS; small
  enough to avoid re-scanning large outputs.
- Operator extensibility: configure(extra_patterns=) for v1; config-file load
  is a Phase D/E concern.
- Event fields: pane_id + cmd_id + probable_cause + matched_at; session_id
  resolution is W4's concern (it has the pane→session registry).
- Silent threshold: reset after each fire to avoid spamming; fires again if
  the file remains silent for another 15s.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable
from pathlib import Path
from typing import Callable

from artemis.exec.capture import PIPE_PANE_FILE_FORMAT

DEFAULT_PATTERNS: list[str] = [
    "Password:",
    "[y/N]",
    "(continue)",
    "Enter passphrase",
    "Are you sure?",
]

_SILENT_THRESHOLD_SECONDS: float = 15.0
_POLL_INTERVAL_SECONDS: float = 0.5
_TAIL_BYTES: int = 256
# Consecutive unchanged polls that trigger the silent-threshold event.
_SILENT_POLLS: int = int(_SILENT_THRESHOLD_SECONDS / _POLL_INTERVAL_SECONDS)

_emit_interactive_blocked: Callable[[dict], Awaitable[None]] | None = None
# Mutable so configure() can append operator patterns without mutating the module constant.
_patterns: list[str] = list(DEFAULT_PATTERNS)


def configure(
    *,
    emit_interactive_blocked: Callable[[dict], Awaitable[None]],
    extra_patterns: list[str] | None = None,
) -> None:
    """W4 calls at MCP-tool setup. Wires event callback + appends operator
    patterns (if any) to DEFAULT_PATTERNS."""
    global _emit_interactive_blocked, _patterns
    _emit_interactive_blocked = emit_interactive_blocked
    _patterns = list(DEFAULT_PATTERNS) + list(extra_patterns or [])


async def _fire_interactive_blocked(event: dict) -> None:
    if _emit_interactive_blocked is not None:
        await _emit_interactive_blocked(event)


def _read_tail(path: Path, nbytes: int) -> str:
    """Read the last `nbytes` bytes of path as UTF-8, ignoring decode errors."""
    try:
        with path.open("rb") as f:
            size = path.stat().st_size
            f.seek(max(0, size - nbytes))
            return f.read(nbytes).decode("utf-8", errors="replace")
    except FileNotFoundError:
        return ""


class PatternInteractiveDetector:
    """Implements queue.InteractiveDetector. Stateless across commands;
    each watch() call operates on the per-cmd_id file."""

    async def watch(self, pane_id: str, cmd_id: str) -> None:
        """Tail PIPE_PANE_FILE_FORMAT.format(cmd_id=cmd_id) for known
        prompt patterns + 15s silent threshold. On detection, fire
        interactive_blocked event. Runs until cancelled by queue.py's
        _dispatch finally block.

        Tolerant of FileNotFoundError (W2's capture.end may delete the
        file at the lifecycle boundary). Pattern check fires only on new
        content to avoid re-emitting on static tail.
        """
        log_path = Path(PIPE_PANE_FILE_FORMAT.format(cmd_id=cmd_id))
        last_size: int = 0
        unchanged_polls: int = 0

        while True:
            try:
                current_size = log_path.stat().st_size
            except FileNotFoundError:
                return  # W2's end() deleted the file; done watching.

            if current_size > last_size:
                unchanged_polls = 0
                tail = _read_tail(log_path, _TAIL_BYTES)
                for pattern in _patterns:
                    if pattern in tail:
                        await _fire_interactive_blocked({
                            "event_type": "interactive_blocked",
                            "pane_id": pane_id,
                            "cmd_id": cmd_id,
                            "probable_cause": pattern,
                            "matched_at": time.time(),
                        })
                        break  # one event per content chunk; supervisor responds
                last_size = current_size
            else:
                unchanged_polls += 1
                if unchanged_polls >= _SILENT_POLLS:
                    await _fire_interactive_blocked({
                        "event_type": "interactive_blocked",
                        "pane_id": pane_id,
                        "cmd_id": cmd_id,
                        "probable_cause": "silent_15s",
                        "matched_at": time.time(),
                    })
                    unchanged_polls = 0  # reset; fire again if still silent

            await asyncio.sleep(_POLL_INTERVAL_SECONDS)
