"""Per-plugin lifecycle state machine for Argus Phase A.a2 (Surface C).

Source of truth for plugin health: ``is_eligible_to_dispatch(plugin_id)``
answers whether downstream consumers (Phase F aggregator, Phase B hook
injector, Phase H Workforce) may forward work to a given plugin.

Implements Surface B's LifecycleHandler Protocol (argus.plugin.control_plane)
structurally. Explicit inheritance is added once Surface B lands on disk.
"""

from __future__ import annotations

import json
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from argus._interfaces import Database, ExitInfo

# ---------------------------------------------------------------------------
# Sealed constants — do not modify without both-TL + PM-Argus coordination
# ---------------------------------------------------------------------------

_BACKOFF_CURVE: tuple[int, ...] = (1, 2, 4, 8, 16, 32, 64, 128, 256, 300)
_BACKOFF_CAP: int = 300  # 5 minutes
_RESTART_WINDOW_SECONDS: float = 60.0
_MAX_RESTARTS_PER_WINDOW: int = 5


# ---------------------------------------------------------------------------
# State enum — 8 sealed states
# ---------------------------------------------------------------------------


class PluginState(str, Enum):
    DISCOVERED = "discovered"
    PENDING = "pending"
    SPAWNING = "spawning"
    HEALTHY = "healthy"
    DRAINING = "draining"
    DEAD = "dead"
    FAILED_BACKOFF = "failed_backoff"
    DISABLED = "disabled"


# ---------------------------------------------------------------------------
# Transition table — 12 sealed pairs
# ---------------------------------------------------------------------------

_VALID_TRANSITIONS: frozenset[tuple[PluginState, PluginState]] = frozenset(
    {
        (PluginState.DISCOVERED, PluginState.PENDING),       # supervisor decides to start
        (PluginState.PENDING, PluginState.SPAWNING),         # supervisor spawned sub-process
        (PluginState.SPAWNING, PluginState.HEALTHY),         # REGISTER landed
        (PluginState.SPAWNING, PluginState.FAILED_BACKOFF),  # spawning_timeout fired
        (PluginState.HEALTHY, PluginState.DRAINING),         # graceful shutdown initiated
        (PluginState.HEALTHY, PluginState.FAILED_BACKOFF),   # plugin crashed while healthy
        (PluginState.DRAINING, PluginState.DEAD),            # drain completed cleanly
        (PluginState.DRAINING, PluginState.FAILED_BACKOFF),  # drain timeout or mid-drain crash
        (PluginState.DEAD, PluginState.PENDING),             # manual restart via argus-ctl
        (PluginState.FAILED_BACKOFF, PluginState.SPAWNING),  # backoff elapsed; re-spawn
        (PluginState.FAILED_BACKOFF, PluginState.DISABLED),  # max_restart_per_window exceeded
        (PluginState.DISABLED, PluginState.PENDING),         # manual override via argus-ctl
    }
)


# ---------------------------------------------------------------------------
# Per-plugin in-memory entry
# ---------------------------------------------------------------------------


@dataclass
class _PluginEntry:
    """Per-plugin in-memory tracking (not persisted; rebuilt from audit_log on daemon restart)."""

    plugin_id: str
    plugin_name: str
    state: PluginState
    spawning_timeout_seconds: int
    restart_history: deque[float] = field(default_factory=deque)
    next_backoff_seconds: int = field(default=1)


# ---------------------------------------------------------------------------
# Backoff curve calculator — pure function; sealed exact values
# ---------------------------------------------------------------------------


def _next_backoff(restart_count: int) -> int:
    """Return the backoff delay seconds at position restart_count in _BACKOFF_CURVE."""
    if restart_count < len(_BACKOFF_CURVE):
        return _BACKOFF_CURVE[restart_count]
    return _BACKOFF_CAP


def _prune_restart_history(entry: _PluginEntry, now: float) -> None:
    """Drop entries from entry.restart_history that fall outside the 60s window."""
    cutoff = now - _RESTART_WINDOW_SECONDS
    while entry.restart_history and entry.restart_history[0] <= cutoff:
        entry.restart_history.popleft()


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------


class StateMachine:
    """Per-daemon-process state machine tracking all registered plugins.

    Implements Surface B's LifecycleHandler Protocol structurally.
    Explicit ``class StateMachine(LifecycleHandler)`` inheritance is added
    once argus/plugin/control_plane.py lands.
    """

    def __init__(self, db: Database) -> None:
        self._db = db
        self._plugins: dict[str, _PluginEntry] = {}

    # === Public lifecycle methods ===

    async def register_plugin(
        self,
        plugin_id: str,
        plugin_name: str,
        spawning_timeout_seconds: int,
    ) -> None:
        """Initial registration when supervisor discovers a plugin manifest.

        Initializes the entry in DISCOVERED state and writes an audit row.
        Idempotent: subsequent calls for an already-known plugin_id are no-ops.
        """
        if plugin_id in self._plugins:
            return
        self._plugins[plugin_id] = _PluginEntry(
            plugin_id=plugin_id,
            plugin_name=plugin_name,
            state=PluginState.DISCOVERED,
            spawning_timeout_seconds=spawning_timeout_seconds,
        )
        await self._write_audit(
            plugin_id,
            "state_transition",
            {"from": None, "to": PluginState.DISCOVERED.value, "reason": "registered"},
        )

    async def transition(
        self,
        plugin_id: str,
        new_state: PluginState,
        *,
        reason: str | None = None,
        extra_details: dict[str, Any] | None = None,
    ) -> None:
        """Validate the transition, update in-memory state, write audit row.

        Raises ValueError on illegal transition or unknown plugin_id.
        """
        try:
            entry = self._plugins[plugin_id]
        except KeyError:
            raise ValueError(f"Unknown plugin_id: {plugin_id!r}")

        pair = (entry.state, new_state)
        if pair not in _VALID_TRANSITIONS:
            raise ValueError(
                f"Illegal transition {entry.state.value!r} → {new_state.value!r}"
                f" for plugin {plugin_id!r}"
            )

        old_state = entry.state
        entry.state = new_state

        details: dict[str, Any] = {
            "from": old_state.value,
            "to": new_state.value,
            "reason": reason,
        }
        if extra_details:
            details.update(extra_details)
        await self._write_audit(plugin_id, "state_transition", details)

    # === LifecycleHandler implementation (Surface B Protocol) ===

    async def on_register(
        self,
        plugin_name: str,
        pid: int,
        started_at: float,
    ) -> None:
        """Called when control_plane receives REGISTER from the plugin.

        Finds plugin_id by plugin_name; transitions SPAWNING → HEALTHY.
        Idempotent: REGISTER on an already-HEALTHY plugin is a no-op.
        """
        entry = self._find_by_name(plugin_name)
        if entry is None:
            return
        if entry.state == PluginState.HEALTHY:
            return
        await self._write_audit(
            entry.plugin_id,
            "register_received",
            {"plugin_name": plugin_name, "pid": pid, "started_at": started_at},
        )
        await self.transition(
            entry.plugin_id,
            PluginState.HEALTHY,
            reason="REGISTER received from plugin",
        )

    # === Crash handling ===

    async def on_exit(
        self,
        plugin_id: str,
        exit_info: ExitInfo,
    ) -> None:
        """Called by supervisor's on_exit callback when the sub-process exits.

        Decision tree:
          - DRAINING: transition → DEAD (drain completed)
          - HEALTHY or SPAWNING (crash): record restart_history; check max-5/60s rule:
            - Exceeded (> _MAX_RESTARTS_PER_WINDOW): → FAILED_BACKOFF → DISABLED
            - Not exceeded: → FAILED_BACKOFF; compute next_backoff_seconds
          - Any other state: no-op (stale callback from timeout-kill path)
        """
        try:
            entry = self._plugins[plugin_id]
        except KeyError:
            raise ValueError(f"Unknown plugin_id: {plugin_id!r}")

        if entry.state == PluginState.DRAINING:
            await self.transition(plugin_id, PluginState.DEAD, reason="drain completed")
            return

        if entry.state not in (PluginState.HEALTHY, PluginState.SPAWNING):
            # Stale on_exit from a timeout-kill path; state already transitioned.
            return

        now = time.time()
        entry.restart_history.append(now)
        _prune_restart_history(entry, now)
        recent_count = len(entry.restart_history)

        if recent_count > _MAX_RESTARTS_PER_WINDOW:
            await self._write_audit(
                plugin_id,
                "disabled",
                {
                    "reason": "max_restarts_exceeded",
                    "restart_count_in_window": recent_count,
                },
            )
            # Only path to DISABLED goes through FAILED_BACKOFF (per sealed transitions).
            await self.transition(
                plugin_id,
                PluginState.FAILED_BACKOFF,
                reason="crash; max restarts exceeded — disabling",
            )
            await self.transition(
                plugin_id,
                PluginState.DISABLED,
                reason="max_restarts_exceeded",
            )
        else:
            backoff = _next_backoff(recent_count - 1)
            entry.next_backoff_seconds = backoff
            await self._write_audit(
                plugin_id,
                "restart_scheduled",
                {
                    "delay_seconds": backoff,
                    "next_backoff": backoff,
                    "recent_restart_count": recent_count,
                },
            )
            await self.transition(
                plugin_id,
                PluginState.FAILED_BACKOFF,
                reason=f"crash; scheduled backoff {backoff}s",
            )

    # === Restart eligibility ===

    def restart_eligible(
        self,
        plugin_id: str,
        *,
        now: float | None = None,
    ) -> tuple[bool, float | None]:
        """Return (should_restart, delay_seconds).

        - FAILED_BACKOFF → (True, next_backoff_seconds)
        - DISABLED or any other state → (False, None)
        """
        entry = self._plugins.get(plugin_id)
        if entry is None:
            return False, None
        if entry.state == PluginState.FAILED_BACKOFF:
            return True, float(entry.next_backoff_seconds)
        return False, None

    # === Queries ===

    def get_state(self, plugin_id: str) -> PluginState:
        """Read current state. Raises KeyError on unknown plugin_id."""
        try:
            return self._plugins[plugin_id].state
        except KeyError:
            raise KeyError(f"Unknown plugin_id: {plugin_id!r}")

    def is_eligible_to_dispatch(self, plugin_id: str) -> bool:
        """True iff state == HEALTHY."""
        entry = self._plugins.get(plugin_id)
        return entry is not None and entry.state == PluginState.HEALTHY

    def all_plugins(self) -> list[tuple[str, str, PluginState]]:
        """Snapshot: [(plugin_id, plugin_name, state), ...]."""
        return [(e.plugin_id, e.plugin_name, e.state) for e in self._plugins.values()]

    # === Private helpers ===

    def _find_by_name(self, plugin_name: str) -> _PluginEntry | None:
        """Linear scan; plugin count is O(tens)."""
        for entry in self._plugins.values():
            if entry.plugin_name == plugin_name:
                return entry
        return None

    async def _write_audit(
        self,
        plugin_id: str,
        event_type: str,
        details: dict[str, Any],
    ) -> None:
        """Single INSERT into audit_log per a1↔a2 convergence column shape."""
        await self._db.execute(
            """
            INSERT INTO audit_log (ts, source, agent_id, plugin_id, event_type, details)
            VALUES (?, 'plugin', NULL, ?, ?, ?)
            """,
            (int(time.time() * 1000), plugin_id, event_type, json.dumps(details)),
        )
