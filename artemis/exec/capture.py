"""Sentinel-bracketed output capture via tmux pipe-pane.

Implements the CaptureSink Protocol from queue.py. begin() attaches a
per-command pipe-pane stream to a temp file; end() polls for SENTINEL_END,
stops the pipe, extracts the bracketed region (SENTINEL_BEGIN excluded,
SENTINEL_END line included), and deletes the file.

PIPE_PANE_FILE_FORMAT is the W2↔W3 shared path constant: W2 (this file)
creates + deletes per-command files; W3's interactive_detector.py imports
this constant to tail the same file during command execution.
"""
from __future__ import annotations

import asyncio
import os
import re
import shlex
import subprocess
from pathlib import Path

from artemis.exec.queue import SENTINEL_BEGIN, SENTINEL_END

PIPE_PANE_FILE_FORMAT: str = "/tmp/artemis/pipe-{cmd_id}.log"
"""Per-command pipe-pane capture file. Owned by W2 (capture.py creates + deletes);
W3's interactive_detector.py imports this constant to tail the same file."""

_POLL_INTERVAL: float = 0.05
_DEFAULT_TIMEOUT: float = 60.0
_TMP_DIR = Path("/tmp/artemis")


class CaptureTimeoutError(RuntimeError):
    """Raised when end() times out waiting for SENTINEL_END."""


class TmuxPipePaneCapture:
    """Implements queue.CaptureSink. Manages tmux pipe-pane for one command
    lifecycle per begin/end pair. Stateless across commands."""

    async def begin(self, pane_id: str, cmd_id: str) -> None:
        """Start tmux pipe-pane streaming to a per-command file.

        Creates /tmp/artemis/ on first call (idempotent). The -o flag opens the
        pipe only if none exists, preventing accidental toggle-off.
        """
        _TMP_DIR.mkdir(parents=True, exist_ok=True)
        path = PIPE_PANE_FILE_FORMAT.format(cmd_id=cmd_id)
        subprocess.run(
            ["tmux", "pipe-pane", "-o", "-t", pane_id, f"cat > {shlex.quote(path)}"],
            check=True,
            capture_output=True,
        )

    async def end(self, pane_id: str, cmd_id: str) -> str:
        """Wait for SENTINEL_END, stop pipe, extract region, delete file.

        Returns the captured region: all lines after SENTINEL_BEGIN through the
        SENTINEL_END line (inclusive). The SENTINEL_END line carries the
        shell-expanded exit code, e.g. __ARTEMIS_END_<cmd_id>__ exit=0; callers
        (queue.py _dispatch) parse it via regex for CommandResult.exit_code.

        Pipe-pane lifecycle invariant: pipe-pane is always stopped and file
        deleted before return, including on timeout. No /tmp leak path.
        """
        path = PIPE_PANE_FILE_FORMAT.format(cmd_id=cmd_id)

        end_template = SENTINEL_END.format(cmd_id=cmd_id)
        end_prefix, _, _ = end_template.partition("$?")
        end_pattern = re.compile(re.escape(end_prefix) + r"(\d+)")

        begin_sentinel = SENTINEL_BEGIN.format(cmd_id=cmd_id)

        content = ""
        timed_out = False
        elapsed = 0.0

        while True:
            try:
                content = Path(path).read_text(errors="replace")
            except FileNotFoundError:
                content = ""

            if end_pattern.search(content):
                break

            if elapsed >= _DEFAULT_TIMEOUT:
                timed_out = True
                break

            await asyncio.sleep(_POLL_INTERVAL)
            elapsed += _POLL_INTERVAL

        # Invariant: always stop pipe-pane and delete file before returning
        self._stop_pipe_pane(pane_id)
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass

        if timed_out:
            raise CaptureTimeoutError(
                f"cmd_id={cmd_id}: SENTINEL_END not seen within {_DEFAULT_TIMEOUT}s"
            )

        return self._extract_region(content, begin_sentinel, end_pattern)

    def _stop_pipe_pane(self, pane_id: str) -> None:
        """Close pipe-pane (no command argument = toggle off). Silently ok if not open."""
        subprocess.run(
            ["tmux", "pipe-pane", "-t", pane_id],
            capture_output=True,
        )

    def _extract_region(
        self,
        content: str,
        begin_sentinel: str,
        end_pattern: re.Pattern[str],
    ) -> str:
        """Extract sentinel-bracketed region from captured file content.

        Lines containing begin_sentinel are excluded; the SENTINEL_END line
        (matched by end_pattern) is included. Falls back gracefully when
        sentinels are missing (degenerate or timeout path).
        """
        lines = content.splitlines(keepends=True)

        begin_idx: int | None = None
        for i, line in enumerate(lines):
            if begin_sentinel in line:
                begin_idx = i
                break

        end_idx: int | None = None
        for i, line in enumerate(lines):
            if end_pattern.search(line):
                end_idx = i
                break

        if begin_idx is None:
            return "".join(lines[: end_idx + 1]) if end_idx is not None else content
        if end_idx is None:
            return "".join(lines[begin_idx + 1 :])
        return "".join(lines[begin_idx + 1 : end_idx + 1])
