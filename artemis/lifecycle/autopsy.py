"""Autopsy snapshot writer for Argus Phase D Sub-TL Stalled-Detection.

Synchronously generates a 6-field JSON snapshot on stalled-transition and
writes it atomically (tempfile + os.replace + fsync). Emits `autopsy_ready`
to audit_log AFTER fsync (ordering invariant — supervisors open the file
when the event arrives).

The snapshot is READ-ONLY for supervisors; Argus NEVER analyzes its
contents. No parser, no classifier, no summarizer.

Closes CR-D item:
  6 — autopsy snapshot at ~/.artemis/sessions/<agent_id>/stalled-<timestamp>.json
      with 6 fields (pane_capture, last_tool_result, current_tool,
                     todowrite_mirror, recent_hook_events, metadata)
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Literal, Protocol

from artemis._interfaces import Database

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_AUTOPSY_ROOT = Path.home() / ".artemis" / "sessions"
_PANE_CAPTURE_LINES = 200
_RECENT_HOOK_EVENT_COUNT = 10
_ARTEMIS_VERSION = "0.1.0.dev0"  # pyproject.toml [project].version; no artemis.__version__ in v1

Role = Literal["PM", "TL", "Specialist", "Worker", "CEO", "Errand"]

# ---------------------------------------------------------------------------
# Read-only data accessor Protocols (injection seams; path-a Wave-5 wires
# real impls; v1 defaults are no-op-style with empty/None fields)
# ---------------------------------------------------------------------------


class LastToolMirror(Protocol):
    """Read-only accessor for per-agent last-tool state."""

    def get_last_tool_result(self, agent_id: str) -> Any | None:
        """Return JSON-serializable summary of agent's last tool result, or None."""
        ...

    def get_current_tool(self, agent_id: str) -> str | None:
        """Return agent's currently in-progress tool name, or None."""
        ...


class TodoMirror(Protocol):
    """Read-only accessor for per-agent TodoWrite entries snapshot."""

    def snapshot_todos(self, agent_id: str) -> list[dict[str, Any]]:
        """Return current TodoWrite entries as a list of JSON-serializable dicts."""
        ...


class RecentHookEvents(Protocol):
    """Read-only accessor for the last N hook events per agent."""

    def get_recent(self, agent_id: str, n: int) -> list[dict[str, Any]]:
        """Return up to N most-recent hook events (newest-last) as dicts.

        Each dict contains at least {event_type, observed_at (epoch_seconds)}.
        Returns [] if none.
        """
        ...


# v1 default no-op implementations (path-a Wave-5 swaps real impls):


class _NoopLastToolMirror:
    def get_last_tool_result(self, agent_id: str) -> Any | None:
        return None

    def get_current_tool(self, agent_id: str) -> str | None:
        return None


class _NoopTodoMirror:
    def snapshot_todos(self, agent_id: str) -> list[dict[str, Any]]:
        return []


class _NoopRecentHookEvents:
    def get_recent(self, agent_id: str, n: int) -> list[dict[str, Any]]:
        return []


# ---------------------------------------------------------------------------
# Public AutopsyWriter (W1 calls this; matches AutopsyWriter Protocol)
# ---------------------------------------------------------------------------


class StalledAutopsyWriter:
    """Writes the 6-field autopsy snapshot atomically + emits autopsy_ready.

    Constructor injection:
      db: Database — for audit_log INSERT
      last_tool_mirror: LastToolMirror — default _NoopLastToolMirror
      todo_mirror: TodoMirror — default _NoopTodoMirror
      recent_hooks: RecentHookEvents — default _NoopRecentHookEvents
      autopsy_root: Path — default ~/.artemis/sessions (overridable for tests)
    """

    def __init__(
        self,
        *,
        db: Database,
        last_tool_mirror: LastToolMirror | None = None,
        todo_mirror: TodoMirror | None = None,
        recent_hooks: RecentHookEvents | None = None,
        autopsy_root: Path | None = None,
    ) -> None:
        self._db = db
        self._tools = last_tool_mirror or _NoopLastToolMirror()
        self._todos = todo_mirror or _NoopTodoMirror()
        self._hooks = recent_hooks or _NoopRecentHookEvents()
        self._root = autopsy_root or _AUTOPSY_ROOT

    async def write_autopsy(
        self,
        *,
        agent_id: str,
        role: Role,
        threshold_used: int,
        stalled_since: int,
        autopsy_ts: int,
        tmux_window_name: str,
    ) -> str:
        """Generate + atomically write snapshot + emit autopsy_ready event.

        Returns absolute autopsy_path. MUST NOT raise — log + swallow on failure
        (autopsy is a best-effort forensic signal; failure here MUST NOT cascade
        into the stalled-detector's hot path).
        """
        try:
            snapshot = self._build_snapshot(
                agent_id=agent_id,
                role=role,
                threshold_used=threshold_used,
                stalled_since=stalled_since,
                autopsy_ts=autopsy_ts,
                tmux_window_name=tmux_window_name,
            )
            autopsy_path = await asyncio.to_thread(
                self._atomic_write_snapshot, agent_id, autopsy_ts, snapshot
            )
            await self._emit_autopsy_ready(
                agent_id=agent_id,
                autopsy_path=autopsy_path,
                autopsy_ts=autopsy_ts,
            )
            return autopsy_path
        except Exception:
            _log.exception(
                "autopsy write failed for agent_id=%s autopsy_ts=%s",
                agent_id,
                autopsy_ts,
            )
            return ""

    # -- private -------------------------------------------------------------

    def _build_snapshot(
        self,
        *,
        agent_id: str,
        role: Role,
        threshold_used: int,
        stalled_since: int,
        autopsy_ts: int,
        tmux_window_name: str,
    ) -> dict[str, Any]:
        return {
            "pane_capture": self._capture_pane(tmux_window_name),
            "last_tool_result": self._tools.get_last_tool_result(agent_id),
            "current_tool": self._tools.get_current_tool(agent_id),
            "todowrite_mirror": self._todos.snapshot_todos(agent_id),
            "recent_hook_events": self._hooks.get_recent(agent_id, _RECENT_HOOK_EVENT_COUNT),
            "metadata": {
                "agent_id": agent_id,
                "role": role,
                "threshold_used": threshold_used,
                "since": stalled_since,
                "autopsy_ts": autopsy_ts,
                "artemis_version": _ARTEMIS_VERSION,
            },
        }

    def _capture_pane(self, tmux_window_name: str) -> list[str]:
        """Run `tmux capture-pane -t <window> -p` and return last 200 lines.

        Returns [] on subprocess error (capture is best-effort forensic data).
        """
        try:
            result = subprocess.run(
                ["tmux", "capture-pane", "-t", tmux_window_name, "-p"],
                capture_output=True,
                text=True,
                check=False,
            )
            lines = result.stdout.splitlines()
            return lines[-_PANE_CAPTURE_LINES:] if len(lines) > _PANE_CAPTURE_LINES else lines
        except Exception:
            _log.exception("pane capture failed for window=%s", tmux_window_name)
            return []

    def _atomic_write_snapshot(
        self, agent_id: str, autopsy_ts: int, snapshot: dict[str, Any]
    ) -> str:
        """Atomic write: tempfile in same directory + os.replace + fsync the file
        AND fsync the directory. Returns absolute autopsy_path.
        """
        session_dir = self._root / agent_id
        session_dir.mkdir(parents=True, exist_ok=True)
        autopsy_path = session_dir / f"stalled-{autopsy_ts}.json"

        fd, tmp_path = tempfile.mkstemp(
            prefix=f".stalled-{autopsy_ts}-", suffix=".json.tmp", dir=session_dir
        )
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(snapshot, f, sort_keys=True, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, autopsy_path)
            # fsync directory so the rename is durable across crash+remount.
            dir_fd = os.open(str(session_dir), os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except Exception:
            try:
                os.unlink(tmp_path)
            except FileNotFoundError:
                pass
            raise
        return str(autopsy_path)

    async def _emit_autopsy_ready(
        self,
        *,
        agent_id: str,
        autopsy_path: str,
        autopsy_ts: int,
    ) -> None:
        """INSERT audit_log row with event_type='autopsy_ready'. AFTER fsync.

        details payload per joint memo §4: {agent_id, autopsy_path, autopsy_ts}.
        json.dumps(sort_keys=True) for grep/diff stability.
        """
        payload_json = json.dumps(
            {
                "agent_id": agent_id,
                "autopsy_path": autopsy_path,
                "autopsy_ts": autopsy_ts,
            },
            sort_keys=True,
        )
        await self._db.execute(
            "INSERT INTO audit_log (ts, source, agent_id, plugin_id, event_type, details)"
            " VALUES (?, 'core', ?, NULL, 'autopsy_ready', ?)",
            (autopsy_ts, agent_id, payload_json),
        )
