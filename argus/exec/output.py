"""Bounded output truncation, full-output cache, and MCP resource helper.

Truncates command output to the last 500 lines for CommandResult.stdout;
retains full output in memory keyed by cmd_id for tail_command and
mcp_full_output_resource (wired by W4's MCP server).

Design choices (see completion STATUS_REPORT for rationale):
- Tail truncation (last 500 lines): diagnostic value at command end > head.
- In-memory dict: simpler + adequate for v1; no eviction (Phase D concern).
- record_full_output caller: queue.py _dispatch after capture.end() returns.
"""
from __future__ import annotations

from dataclasses import dataclass

_TRUNCATION_LINE_LIMIT: int = 500


@dataclass(frozen=True)
class BoundedOutput:
    """Public result of truncate()."""

    stdout: str
    truncated: bool
    total_lines: int


_full_outputs: dict[str, str] = {}
"""In-memory cache of full output per cmd_id. Populated by record_full_output;
read by tail_command + mcp_full_output_resource. v1: no eviction; retention
is a Phase D concern (no W2 scope to implement cleanup)."""


def truncate(stdout: str) -> BoundedOutput:
    """Truncate to last 500 lines. Most-recent lines kept; head dropped.

    Keeps the tail because errors, final state, and summaries surface at the
    end of command output — the tail has higher diagnostic value than the head.
    """
    lines = stdout.splitlines(keepends=True)
    total = len(lines)
    if total <= _TRUNCATION_LINE_LIMIT:
        return BoundedOutput(stdout=stdout, truncated=False, total_lines=total)
    kept = lines[-_TRUNCATION_LINE_LIMIT:]
    return BoundedOutput(
        stdout="".join(kept),
        truncated=True,
        total_lines=total,
    )


def record_full_output(cmd_id: str, full_stdout: str) -> None:
    """Stash full output for later tail/full_output lookups.

    Called by queue.py _dispatch after capture.end() returns the captured
    region. Keyed by cmd_id; no eviction in v1.
    """
    _full_outputs[cmd_id] = full_stdout


def tail_command(cmd_id: str, lines: int = 500) -> str:
    """Return the last <lines> lines of the full output for cmd_id.

    Raises KeyError if cmd_id is unknown (command never completed or not
    recorded). Callers should catch KeyError for unknown cmd_ids.
    """
    full = _full_outputs[cmd_id]
    result_lines = full.splitlines(keepends=True)
    return "".join(result_lines[-lines:])


def mcp_full_output_resource(cmd_id: str) -> str:
    """Return complete full output for cmd_id.

    Used by W4's MCP resource handler for mcp://commands/{id}/full_output.
    Raises KeyError if cmd_id is unknown.
    """
    return _full_outputs[cmd_id]
