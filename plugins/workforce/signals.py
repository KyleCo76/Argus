"""Workforce Signals — dual-close triggers for errands (Phase H).

Signal A: session_stalled from Phase B (threshold_used_s >= 30; errands-only).
Signal B: hermes.message_sent from Phase G (content.startswith("complete:") from errand to parent).

First-to-fire-wins: atomic SQLite UPDATE WHERE status='active' (W5
mark_errand_completed lacks this guard; W3 wraps per brief §4 note).
v1.5 close_session: direct tmux kill-window (Phase D not built).
"""
from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import subprocess
import time
from typing import Any

from artemis.plugin.argus_internal_signals import emit_internal_signal
from artemis.plugin.events import EventBusImpl
from plugins.workforce.retention import _db_path, get_errand, mark_errand_failed

_log = logging.getLogger(__name__)

_SIGNAL_A = "signal_a"
_SIGNAL_B = "signal_b"
_SIGNAL_A_THRESHOLD_S = 30
_PLUGIN_ID = "workforce"


class WorkforceSignals:
    """Dual close-on-idle signal handlers for errands.

    Constructed and started by W6 daemon-startup wiring. start() registers
    with EventBusImpl; stop() removes own registrations only — distinct from
    rebroadcaster lifecycle (CEO §13 R5 sealed).
    """

    def __init__(self, event_bus: EventBusImpl) -> None:
        self._event_bus = event_bus

    async def start(self) -> None:
        """Register subscriptions and callback with EventBusImpl."""
        self._event_bus.subscribe(_PLUGIN_ID, "session_stalled")
        self._event_bus.subscribe(_PLUGIN_ID, "hermes.message_sent")
        self._event_bus.subscribe(_PLUGIN_ID, "session_closed")  # per manifest; no handler in v1.5
        self._event_bus.register_plugin_callback(_PLUGIN_ID, self._on_event_broadcast)
        _log.info("workforce.signals: started")

    async def stop(self) -> None:
        """Remove own EventBus registrations. Own-state cleanup only."""
        self._event_bus.unregister_plugin_callback(_PLUGIN_ID)
        self._event_bus.unsubscribe(_PLUGIN_ID)
        _log.info("workforce.signals: stopped")

    async def _on_event_broadcast(
        self, _plugin_id: str, event_topic: str, event_data: dict[str, Any]
    ) -> None:
        if event_topic == "session_stalled":
            await self._on_signal_a(event_data)
        elif event_topic == "hermes.message_sent":
            await self._on_signal_b(event_data)
        # session_closed: no Signal C handler in v1.5 scope

    async def _on_signal_a(self, event_data: dict[str, Any]) -> None:
        """Signal A: session stalled long enough — close the errand.

        Filters: role=='errand' AND threshold_used_s >= 30 AND status=='active'.
        v1.5 NOTE: SessionStalledEvent lacks in_progress_count; zero-in-progress
        filter deferred to v1.6 when Phase D enriches the schema.
        """
        agent_id = event_data.get("agent_id")
        if not agent_id:
            _log.warning("signal_a: missing agent_id in event_data")
            return

        if event_data.get("role") != "errand":
            return

        if event_data.get("threshold_used_s", 0) < _SIGNAL_A_THRESHOLD_S:
            return

        errand = await asyncio.to_thread(get_errand, agent_id)
        if errand is None or errand["status"] != "active":
            return

        await self._close_errand(agent_id, _SIGNAL_A)

    async def _on_signal_b(self, event_data: dict[str, Any]) -> None:
        """Signal B: errand sent complete: reply to parent — close the errand.

        Filters: sender==registered errand AND target==errand.parent_id
                 AND content.startswith('complete:').
        Registry-separation (sender in registered errands) is belt-and-suspenders:
        Crew/Crewmate sessions are not in the errands table, so even a stray
        complete: message from a non-errand cannot match.
        """
        sender = event_data.get("sender")
        if not sender:
            return

        errand = await asyncio.to_thread(get_errand, sender)
        if errand is None or errand["status"] != "active":
            return

        if event_data.get("target") != errand["parent_id"]:
            return

        if not event_data.get("content", "").startswith("complete:"):
            return

        await self._close_errand(sender, _SIGNAL_B)

    async def _close_errand(self, errand_id: str, signal_used: str) -> None:
        """First-to-fire-wins close path: atomic claim → tmux close → emit."""
        now = int(time.time())

        won = await asyncio.to_thread(_atomic_claim, errand_id, now, signal_used)
        if not won:
            return

        success = await asyncio.to_thread(_close_session_v15, errand_id)
        if not success:
            await asyncio.to_thread(mark_errand_failed, errand_id, now, None)
            await self._event_bus.broadcast(
                "errand_failed",
                {
                    "errand_id": errand_id,
                    "signal_used": signal_used,
                    "failed_at": now,
                    "reason": "close_session_v15_failed",
                },
            )
            _log.error(
                "workforce.signals: close_session failed for errand %r (signal=%s)",
                errand_id,
                signal_used,
            )
            return

        event_name = "errand_auto_closed" if signal_used == _SIGNAL_A else "errand_completed"
        await self._event_bus.broadcast(
            event_name,
            {"errand_id": errand_id, "signal_used": signal_used, "completed_at": now},
        )
        _log.info(
            "workforce.signals: errand %r closed via %s → event=%s",
            errand_id,
            signal_used,
            event_name,
        )
        _wc_payload = json.dumps({
            "errand_id": errand_id,
            "signal_used": signal_used,
            "event_name": event_name,
            "completed_at": now,
        })
        await emit_internal_signal(
            signal_name="worker_complete",
            target="pm-argus",
            payload=_wc_payload,
            audit_conn=None,  # workforce plugin DB ≠ core DB; II.7 ContextVar will inject
        )


def _atomic_claim(errand_id: str, completed_at: int, signal_used: str) -> bool:
    """Atomic first-to-fire-wins UPDATE. Returns True if this call wins the race.

    W5 mark_errand_completed lacks WHERE status='active' guard; W3 provides
    this primitive (brief §4 integration note). SQLite row-level UPDATE lock
    ensures only one signal wins per errand_id.
    """
    with sqlite3.connect(_db_path()) as conn:
        cursor = conn.execute(
            "UPDATE errands SET status='completed', completed_at=?, signal_used=?"
            " WHERE errand_id=? AND status='active'",
            (completed_at, signal_used, errand_id),
        )
    return cursor.rowcount == 1


def _close_session_v15(errand_id: str) -> bool:
    """v1.5 direct tmux close. Phase D close_session RPC not yet built.

    Target: <parent_id>-errands:<errand_id[:8]> per dispatch.py _get_pane_target().
    TODO: Phase D — replace with close_session RPC when Phase D ships.
    Belt-and-suspenders kill -9 per banked feedback_hermes_kill_agent_op_gap.
    """
    errand = get_errand(errand_id)
    if errand is None:
        _log.warning("close_session_v15: errand %r not in registry; cannot close", errand_id)
        return False
    target = f"{errand['parent_id']}-errands:{errand_id[:8]}"

    pane_pid: str | None = None
    try:
        r = subprocess.run(
            ["tmux", "display-message", "-p", "-t", target, "#{pane_pid}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if r.returncode == 0:
            pane_pid = r.stdout.strip() or None
    except Exception:
        pass

    try:
        subprocess.run(
            ["tmux", "kill-window", "-t", target],
            capture_output=True,
            timeout=5,
        )
    except Exception as exc:
        _log.warning(
            "close_session_v15: tmux error for %r: %s", errand_id, exc
        )
        return False

    if pane_pid:
        try:
            subprocess.run(["kill", "-9", pane_pid], capture_output=True, timeout=3)
        except Exception:
            pass

    try:
        pgrep = subprocess.run(
            ["pgrep", "-f", errand_id],
            capture_output=True,
            text=True,
            timeout=3,
        )
        for pid in pgrep.stdout.split():
            try:
                subprocess.run(["kill", "-9", pid], capture_output=True, timeout=3)
            except Exception:
                pass
    except Exception:
        pass

    return True


def create_workforce_signals(event_bus: EventBusImpl) -> WorkforceSignals:
    """Factory. Called by W6 daemon-startup wiring."""
    return WorkforceSignals(event_bus)
