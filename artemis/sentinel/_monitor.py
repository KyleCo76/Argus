"""Phase 4 Sentinel — background monitoring coroutine (~15s cycle).

Runs as a single asyncio Task registered in server.py lifespan.
Per-role functions are called each cycle; Role 4 (foundation) runs every N=10
cycles. State persists in argus_state (DB) across daemon restarts.
"""
from __future__ import annotations

import asyncio
import logging
import subprocess
import time
from typing import TYPE_CHECKING, Any

from artemis.sentinel._roles import (
    role1_permission_prompt,
    role2_tag_driven,
    role3_crashed_shell,
    role4_foundation_integrity,
)
from artemis.sentinel._state import is_session_disabled
from artemis.sentinel._types import AlertPayload, InternalSender, PaneInfo, SkipConfig

if TYPE_CHECKING:
    from artemis.db import Database
    from artemis.plugin.event_router import EventRouter

_log = logging.getLogger(__name__)


class NullInternalSender:
    """Stub InternalSender: logs a warning but does not fail.

    Replace with the real Phase 3-H artemis_hermes_send_internal when available.
    """

    async def send(self, target: str, payload: AlertPayload, *, kind: str) -> None:
        _log.warning(
            "NullInternalSender: alert not delivered to %r (kind=%s, reason=%s) — "
            "wire Phase 3-H artemis_hermes_send_internal to enable delivery",
            target,
            kind,
            payload.reason,
        )


class SentinelMonitor:
    """Background Sentinel monitor — runs the ~15s cycle with 4 native roles.

    Usage (server.py lifespan):
        monitor = SentinelMonitor(db=_db, event_bus=_event_bus)
        task = asyncio.create_task(monitor.run_loop(), name="phase4-sentinel-monitor")

    Injectable:
        sender: InternalSender — alert delivery (Phase 3-H; default NullInternalSender)
    """

    def __init__(
        self,
        db: "Database",
        event_bus: "EventRouter | None" = None,
        sender: "InternalSender | None" = None,
        *,
        tmux_session: str = "claude",
    ) -> None:
        self._db = db
        self._event_bus = event_bus
        self._sender: InternalSender = sender or NullInternalSender()
        self._tmux_session = tmux_session
        self._cycle_count = 0
        self._foundation_cycle_count = 0
        # Runtime state snapshot for artemis_argus_status
        self._last_role1: dict[str, Any] = {}
        self._last_role2: dict[str, Any] = {}
        self._last_role3: dict[str, Any] = {}
        self._last_role4: dict[str, Any] = {}

    async def run_loop(self) -> None:
        """Main loop — runs until cancelled (CancelledError propagates normally)."""
        from artemis.config import get  # noqa: PLC0415

        _log.info("SentinelMonitor: starting loop")
        while True:
            try:
                cfg = get("sentinel")
                interval: float = float(cfg.get("check_interval_seconds", 15))
                enabled: bool = bool(cfg.get("enabled", True))

                if enabled:
                    await self._run_cycle(cfg)
                else:
                    _log.debug("SentinelMonitor: disabled via config, skipping cycle")

                await asyncio.sleep(interval)
            except asyncio.CancelledError:
                _log.info("SentinelMonitor: cancelled — exiting loop")
                raise
            except Exception:
                _log.exception("SentinelMonitor: unhandled exception in cycle; continuing")
                await asyncio.sleep(15)

    async def _run_cycle(self, cfg: dict[str, Any]) -> None:
        self._cycle_count += 1
        self._foundation_cycle_count += 1
        foundation_check_every: int = int(cfg.get("foundation_check_every", 10))
        skip_config = _build_skip_config(cfg)

        panes = await asyncio.get_event_loop().run_in_executor(
            None, lambda: _enumerate_panes(self._tmux_session)
        )
        _log.debug("SentinelMonitor: cycle %d, %d panes", self._cycle_count, len(panes))

        for pane in panes:
            if skip_config.should_skip(pane.session, pane.window, pane.pane_target):
                _log.debug("SentinelMonitor: skipping %s (skip_targets)", pane.pane_target)
                continue

            if await is_session_disabled(self._db, pane.window):
                _log.debug("SentinelMonitor: skipping %s (artemis_argus_disable)", pane.window)
                continue

            # Emit session idle/working events per pane
            await self._emit_session_state(pane)

            # Role 1 — permission-prompt force-submit
            try:
                acted = await role1_permission_prompt(
                    pane, self._db, self._event_bus, self._sender, cfg
                )
                if acted:
                    self._last_role1 = {
                        "ts": int(time.time()),
                        "window": pane.window,
                        "action": "permission_prompt_submitted",
                    }
            except Exception:
                _log.exception("role1: exception on pane %s", pane.pane_target)

            # Role 2 — tag-driven send-keys
            try:
                acted = await role2_tag_driven(
                    pane, self._db, self._event_bus, self._sender, cfg
                )
                if acted:
                    self._last_role2 = {
                        "ts": int(time.time()),
                        "window": pane.window,
                        "action": "tag_enter_injected",
                    }
            except Exception:
                _log.exception("role2: exception on pane %s", pane.pane_target)

            # Role 3 — crashed-shell recovery
            try:
                acted = await role3_crashed_shell(
                    pane, self._db, self._event_bus, self._sender, cfg
                )
                if acted:
                    self._last_role3 = {
                        "ts": int(time.time()),
                        "window": pane.window,
                        "action": "crashed_shell_recovery",
                    }
            except Exception:
                _log.exception("role3: exception on pane %s", pane.pane_target)

        # Role 4 — foundation integrity (every N cycles)
        if self._foundation_cycle_count >= foundation_check_every:
            self._foundation_cycle_count = 0
            try:
                mismatches = await role4_foundation_integrity(
                    self._db, self._event_bus, self._sender, cfg
                )
                self._last_role4 = {
                    "ts": int(time.time()),
                    "checked": True,
                    "mismatch_count": len(mismatches),
                    "mismatches": mismatches[:10],
                }
            except Exception:
                _log.exception("role4: exception during foundation check")

    async def _emit_session_state(self, pane: PaneInfo) -> None:
        """Emit argus.session.idle or argus.session.working based on pane content."""
        if self._event_bus is None:
            return
        try:
            # Working = pane content has ctx:N% footer (active CC session)
            # Idle = has ❯ prompt marker with claude alive (between turns)
            # We emit idle/working as a best-effort classification
            content = pane.content
            if "ctx:" in content:
                topic = "argus.session.working"
            elif "❯" in content:
                topic = "argus.session.idle"
            else:
                return  # Unknown state — don't emit
            await self._event_bus.broadcast(
                topic,
                {"session": pane.window, "pane_target": pane.pane_target},
            )
        except Exception:
            _log.debug(
                "SentinelMonitor: event emit failed for %s", pane.pane_target, exc_info=True
            )

    def get_status(self, session: str | None = None) -> dict[str, Any]:
        """Return current Sentinel state snapshot for artemis_argus_status."""
        return {
            "enabled": True,
            "cycle_count": self._cycle_count,
            "tmux_session": self._tmux_session,
            "role1_last": self._last_role1,
            "role2_last": self._last_role2,
            "role3_last": self._last_role3,
            "role4_last": self._last_role4,
            "session_filter": session,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _enumerate_panes(tmux_session: str) -> list[PaneInfo]:
    """List all windows in `tmux_session` and capture pane content."""
    result = subprocess.run(
        ["tmux", "list-windows", "-t", tmux_session, "-F", "#{window_name}"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return []

    panes: list[PaneInfo] = []
    for line in result.stdout.strip().splitlines():
        window = line.strip()
        if not window:
            continue
        pane_target = f"{tmux_session}:{window}"
        content_result = subprocess.run(
            ["tmux", "capture-pane", "-p", "-t", pane_target, "-S", "-25"],
            capture_output=True,
            text=True,
        )
        content = content_result.stdout if content_result.returncode == 0 else ""
        panes.append(
            PaneInfo(
                session=tmux_session,
                window=window,
                pane_target=pane_target,
                content=content,
            )
        )
    return panes


def _build_skip_config(cfg: dict[str, Any]) -> SkipConfig:
    targets: list[str] = cfg.get("skip_targets", [])
    return SkipConfig(targets=targets)
