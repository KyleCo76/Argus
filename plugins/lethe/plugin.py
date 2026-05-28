"""Lethe plugin — ctx-monitor alert-only (V3 Phase 9).

In-process plugin registered with the Argus event bus.
Subscribes to argus.session.ctx_changed + artemis.config.reloaded.

Daemon wiring (server.py): instantiate LethePlugin and call await plugin.start().
  from plugins.lethe.plugin import LethePlugin
  _lethe_plugin = LethePlugin(event_bus=_event_bus, send_fn=_hermes_send_partial)
  await _lethe_plugin.start()

V5 fence: no auto-compaction, no own-compaction method, no tool-call interception.
"""
from __future__ import annotations

import logging
import pathlib
from collections.abc import Callable
from typing import Any

from plugins.lethe import LETHE_PLUGIN_ID
from plugins.lethe.compaction_ladder import (
    DEFAULT_CONFIG_DIR,
    STATE_FILENAME,
    AlertDispatcher,
    ConfigLoader,
    ThresholdState,
)

_log = logging.getLogger(__name__)

_EVENT_CTX_CHANGED = "argus.session.ctx_changed"
_EVENT_CONFIG_RELOAD = "artemis.config.reloaded"


class LethePlugin:
    """Lethe ctx-monitor plugin lifecycle.

    start(): registers listener callbacks with the event bus.
    stop(): unregisters callbacks + cleans up state.
    disable_session() / enable_session(): opt-out per tool or config flag.

    send_fn: async callable with signature compatible with artemis_hermes_send_internal
    positional (recipient, content) + keyword args (sender, broker, hermes_conn,
    sessions_conn).  Caller pre-binds the daemon-level resources before passing.
    If None, alerts are logged but not sent (useful for early-startup / testing stubs).
    """

    def __init__(
        self,
        event_bus: Any,
        *,
        send_fn: Callable[..., Any] | None = None,
        config_dir: pathlib.Path = DEFAULT_CONFIG_DIR,
    ) -> None:
        self._event_bus = event_bus
        self._config_loader = ConfigLoader(config_dir=config_dir)
        self._threshold_state = ThresholdState(config_dir / STATE_FILENAME)
        self._config_loader.reload()
        self._alert_dispatcher = AlertDispatcher(
            config_loader=self._config_loader,
            threshold_state=self._threshold_state,
            send_fn=send_fn if send_fn is not None else self._null_send,
        )

    @staticmethod
    async def _null_send(recipient: str, content: str, **_kwargs: Any) -> None:
        _log.warning(
            "lethe: send_fn not wired — alert suppressed (recipient=%r)", recipient
        )

    async def start(self) -> None:
        """Register event listeners with the event bus."""
        self._event_bus.register_listener_callback(
            LETHE_PLUGIN_ID, _EVENT_CTX_CHANGED, self._on_ctx_changed
        )
        self._event_bus.register_listener_callback(
            LETHE_PLUGIN_ID, _EVENT_CONFIG_RELOAD, self._on_config_reload
        )
        _log.info(
            "lethe: started — subscribed to %r and %r",
            _EVENT_CTX_CHANGED,
            _EVENT_CONFIG_RELOAD,
        )

    async def stop(self) -> None:
        """Unregister event listeners."""
        self._event_bus.unsubscribe(LETHE_PLUGIN_ID)
        _log.info("lethe: stopped")

    async def _on_ctx_changed(self, ctx: Any) -> None:
        """Handle argus.session.ctx_changed — check thresholds, dispatch alerts."""
        body = dict(ctx.body)
        # V3 scope: ctx.emitter is "argus" (daemon-wide budget; BudgetLadder emits
        # a single daemon-wide ctx_changed event, not per-session).  The body has no
        # session_name key in V3, so session_name falls back to ctx.emitter ("argus").
        # Per-session config paths (sessions/<name>/compaction-ladder.yaml) are wired
        # for V5.L evolution and will activate when BudgetLadder gains per-session emit
        # (V5.L scope, NOT V3).  Do NOT add session_name to ctx_payload here.
        session_name = body.get("session_name") or ctx.emitter
        five_hour_pct = body.get("five_hour_pct")
        seven_day_pct = body.get("seven_day_pct")

        # Prefer 5-hour pct as primary; fall back to 7-day.
        pct = five_hour_pct if five_hour_pct is not None else seven_day_pct
        if pct is None:
            return

        await self._alert_dispatcher.handle_ctx_changed(
            session_name=str(session_name),
            new_pct=float(pct),
        )

    async def _on_config_reload(self, _ctx: Any) -> None:
        """Handle artemis.config.reloaded — re-read Lethe configs without restart."""
        _log.info("lethe: config reload triggered")
        self._config_loader.reload()

    # ── Tool: artemis_lethe_disable ────────────────────────────────────────────

    def disable_session(self, session_name: str) -> dict[str, Any]:
        """Opt-out a session from Lethe alerts (artemis_lethe_disable tool handler)."""
        self._alert_dispatcher.disable_session(session_name)
        _log.info("lethe: session %r disabled", session_name)
        return {"status": "ok", "session": session_name, "lethe": "disabled"}

    def enable_session(self, session_name: str) -> dict[str, Any]:
        """Re-enable a previously disabled session."""
        self._alert_dispatcher.enable_session(session_name)
        _log.info("lethe: session %r enabled", session_name)
        return {"status": "ok", "session": session_name, "lethe": "enabled"}
