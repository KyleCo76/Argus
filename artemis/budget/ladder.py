"""artemis.budget.ladder — 5h + 7d budget ladder + plateau detector (Phase 5).

Implements:
  - 5h ladder:  70/80/87/90/95/98 thresholds with escalating actions.
  - 7d (T) total ladder: 70/80/87/90/94/98.
  - 7d (R) relative-per-day ladder: 70/80/87/90/96/101/105.
      Day-N threshold = floor(98*N/7); daily roll at local midnight;
      override persists current-day-only, auto-clears on roll.
  - Plateau detector: no burn-down over N consecutive readings → alert.

Events emitted:
  argus.budget.threshold_crossed  (passive, state-change)
  argus.session.ctx_changed       (passive, state-change)

Force-exit: 98% → artemis.exec.session_safety.process_tree_sigkill (active-first).
Alerts: injectable InternalSender (Phase 3-H stub until that phase lands).
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections import deque
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from artemis.budget._interfaces import (
        InternalSender,
        ScheduleCancel,
        SessionMessenger,
        SessionProvider,
    )
    from artemis.plugin.event_router import EventRouter

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Threshold definitions
# ---------------------------------------------------------------------------

_5H_THRESHOLDS = [70, 80, 87, 90, 95, 98]
_7DT_THRESHOLDS = [70, 80, 87, 90, 94, 98]
_7DR_THRESHOLDS = [70, 80, 87, 90, 96, 101, 105]

# Thresholds at which (R) falls back to (T)-only.
_R_T_ONLY_AT = 90

_PRIMARY_RECIPIENTS = ["primary"]

_5H_ACTION_LABELS = {
    70: "warn",
    80: "focus",
    87: "wrap-up+pause",
    90: "high-severity pause",
    95: "save-and-halt broadcast",
    98: "force-exit",
}

_7DT_ACTION_LABELS = {
    70: "warn",
    80: "focus",
    87: "wrap-up+pause",
    90: "high-severity pause",
    94: "force-shutdown alert",
    98: "force-exit",
}

_7DR_ACTION_LABELS = {
    70: "warn",
    80: "focus",
    87: "wrap-up+pause",
    90: "high-severity pause",
    96: "force-stop broadcast",
    101: "exceeded-usage",
    105: "esc-submit + cancel-scheduled",
}

_PLATEAU_WINDOW = 5  # consecutive readings with no decrease → plateau
_PLATEAU_DELTA = 0.1  # minimum pct-point decrease to count as burn-down


class BudgetLadder:
    """Stateful budget ladder processor.

    Maintains fired-threshold sets and handles midnight roll. Must be driven
    by the BudgetMonitor background task (one call to process_turn per poll).
    """

    def __init__(
        self,
        *,
        event_bus: EventRouter,
        sender: InternalSender,
        schedule_cancel: ScheduleCancel,
        session_messenger: SessionMessenger,
        session_provider: SessionProvider,
    ) -> None:
        self._event_bus = event_bus
        self._sender = sender
        self._schedule_cancel = schedule_cancel
        self._session_messenger = session_messenger
        self._session_provider = session_provider

        # Fired threshold sets — reset on period reset / midnight roll.
        self._5h_fired: set[int] = set()
        self._7dt_fired: set[int] = set()
        self._7dr_fired: set[int] = set()

        # Override-R state (persisted to argus_state by caller; loaded at startup).
        self._override_r_pct: float | None = None
        self._override_r_day: date | None = None

        # Midnight roll tracking.
        self._last_roll_date: date | None = None

        # 95% grace timer (5h ladder).
        self._grace_task: asyncio.Task[None] | None = None

        # Plateau detection: last N (five_hour_pct, seven_day_pct) readings.
        self._5h_history: deque[float] = deque(maxlen=_PLATEAU_WINDOW)
        self._7d_history: deque[float] = deque(maxlen=_PLATEAU_WINDOW)
        self._plateau_alerted_5h = False
        self._plateau_alerted_7d = False

    # ------------------------------------------------------------------
    # Override-R
    # ------------------------------------------------------------------

    def set_override_r(self, pct: float) -> None:
        """Set current-day-only (R) override. Caps at 98%."""
        pct = min(pct, 98.0)
        self._override_r_pct = pct
        self._override_r_day = date.today()
        _log.info("override-r set to %.1f%% (day=%s)", pct, self._override_r_day)

    def get_override_r(self) -> float | None:
        return self._override_r_pct

    def get_override_r_day(self) -> date | None:
        return self._override_r_day

    def load_override_r(self, pct: float | None, day: date | None) -> None:
        """Restore override from persisted state (called at daemon startup)."""
        self._override_r_pct = pct
        self._override_r_day = day

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def process_turn(
        self,
        *,
        five_hour_pct: float | None,
        seven_day_pct: float | None,
        recorded_at: int | None = None,
    ) -> None:
        """Process one rate-limits snapshot through all ladders + plateau."""
        now_date = date.today()

        # Midnight roll: reset (R) thresholds + clear current-day override.
        if self._last_roll_date is not None and self._last_roll_date != now_date:
            await self._midnight_roll(now_date)
        self._last_roll_date = now_date

        # Emit argus.session.ctx_changed (LOAD-BEARING — ctx-monitor plugin listens).
        # V3: emitter is "argus" (daemon-wide budget); no session_name in payload.
        # Per-session ctx emit is V5.L scope (requires BudgetLadder per-session support).
        ctx_payload: dict[str, Any] = {
            "five_hour_pct": five_hour_pct,
            "seven_day_pct": seven_day_pct,
            "recorded_at": recorded_at or int(time.time()),
        }
        await self._broadcast("argus.session.ctx_changed", ctx_payload)

        # Run ladders only when data is available.
        if five_hour_pct is not None:
            self._5h_history.append(five_hour_pct)
            await self._run_5h_ladder(five_hour_pct)

        if seven_day_pct is not None:
            self._7d_history.append(seven_day_pct)
            day_n = _current_day_n()
            r_threshold = _r_day_threshold(day_n)
            await self._run_7d_ladders(seven_day_pct, r_threshold)

        # Plateau detection.
        await self._check_plateau()

    # ------------------------------------------------------------------
    # Midnight roll
    # ------------------------------------------------------------------

    async def _midnight_roll(self, new_date: date) -> None:
        _log.info(
            "midnight roll: %s → %s; resetting (R) thresholds", self._last_roll_date, new_date
        )
        self._7dr_fired.clear()
        self._plateau_alerted_5h = False
        self._plateau_alerted_7d = False
        # Auto-clear current-day-only override.
        if self._override_r_pct is not None:
            _log.info("override-r auto-cleared at midnight roll (was %.1f%%)", self._override_r_pct)
            self._override_r_pct = None
            self._override_r_day = None

    # ------------------------------------------------------------------
    # 5h ladder
    # ------------------------------------------------------------------

    async def _run_5h_ladder(self, pct: float) -> None:
        for threshold in _5H_THRESHOLDS:
            if threshold in self._5h_fired or pct < threshold:
                continue
            self._5h_fired.add(threshold)
            label = _5H_ACTION_LABELS[threshold]
            _log.info("5h ladder: %.1f%% ≥ %d%% (%s)", pct, threshold, label)
            await self._emit_threshold_crossed("5h", threshold, pct, label)

            if threshold <= 90:
                await self._alert_primary(f"[argus] 5h budget {threshold}%: {label} ({pct:.1f}%)")
            elif threshold == 95:
                await self._session_messenger.broadcast_save_halt()
                self._grace_task = asyncio.create_task(
                    self._grace_timer_98(), name="budget-95pct-grace"
                )
            elif threshold == 98:
                if self._grace_task and not self._grace_task.done():
                    self._grace_task.cancel()
                await self._force_exit_all("5h 98%")

    async def _grace_timer_98(self) -> None:
        """2-minute grace: if 98% not already fired, force-exit after grace."""
        try:
            await asyncio.sleep(120)
        except asyncio.CancelledError:
            return
        if 98 not in self._5h_fired:
            self._5h_fired.add(98)
            await self._emit_threshold_crossed("5h-grace", 98, 95.0, "force-exit (post-grace)")
            await self._force_exit_all("5h 95%+grace")

    # ------------------------------------------------------------------
    # 7d ladders
    # ------------------------------------------------------------------

    async def _run_7d_ladders(self, total_pct: float, r_threshold: float) -> None:
        # Determine (R) effective value.
        if self._override_r_pct is not None:
            effective_r = self._override_r_pct
            r_t_only = effective_r >= _R_T_ONLY_AT
        else:
            effective_r = r_threshold
            r_t_only = False

        # 7d (T) ladder.
        for threshold in _7DT_THRESHOLDS:
            if threshold in self._7dt_fired or total_pct < threshold:
                continue
            self._7dt_fired.add(threshold)
            label = _7DT_ACTION_LABELS[threshold]
            _log.info("7d(T) ladder: %.1f%% ≥ %d%% (%s)", total_pct, threshold, label)
            await self._emit_threshold_crossed("7d-T", threshold, total_pct, label)

            if threshold <= 90:
                msg = f"[argus] 7d(T) {threshold}%: {label} ({total_pct:.1f}%)"
                await self._alert_primary(msg)
            elif threshold == 94:
                msg = f"[argus] 7d(T) 94% force-shutdown alert ({total_pct:.1f}%)"
                await self._alert_primary(msg)
            elif threshold == 98:
                await self._force_exit_all("7d(T) 98%")

        # 7d (R) ladder — skip if override ≥ 90% (T-only mode).
        if r_t_only:
            return

        # Convert total_pct to percentage-of-R-threshold for (R) ladder comparisons.
        # The (R) ladder fires when total_pct exceeds effective_r*threshold/100.
        if effective_r <= 0:
            return

        # Compute usage as percentage of the day-N (R) budget.
        r_usage_pct = (total_pct / effective_r) * 100.0 if effective_r > 0 else 0.0

        for threshold in _7DR_THRESHOLDS:
            if threshold in self._7dr_fired or r_usage_pct < threshold:
                continue
            self._7dr_fired.add(threshold)
            label = _7DR_ACTION_LABELS[threshold]
            _log.info(
                "7d(R) ladder: %.1f%% of R-budget(%.1f%%) ≥ %d%% (%s)",
                r_usage_pct,
                effective_r,
                threshold,
                label,
            )
            await self._emit_threshold_crossed("7d-R", threshold, r_usage_pct, label)

            if threshold <= 90:
                msg = (
                    f"[argus] 7d(R) {threshold}%: {label}"
                    f" (usage={total_pct:.1f}%, budget={effective_r:.1f}%)"
                )
                await self._alert_primary(msg)
            elif threshold == 96:
                await self._session_messenger.broadcast_save_halt()
            elif threshold == 101:
                msg = (
                    f"[argus] 7d(R) 101%: exceeded-usage"
                    f" (usage={total_pct:.1f}%, budget={effective_r:.1f}%)"
                )
                await self._alert_primary(msg)
            elif threshold == 105:
                await self._session_messenger.send_esc_submit_to_all(3)
                await self._schedule_cancel.cancel_all_scheduled()

    # ------------------------------------------------------------------
    # Plateau detector
    # ------------------------------------------------------------------

    async def _check_plateau(self) -> None:
        if len(self._5h_history) == _PLATEAU_WINDOW and not self._plateau_alerted_5h:
            hi = max(self._5h_history)
            lo = min(self._5h_history)
            if hi - lo < _PLATEAU_DELTA and hi > 0:
                self._plateau_alerted_5h = True
                msg = (
                    f"[argus] 5h budget plateau: no burn-down over"
                    f" {_PLATEAU_WINDOW} readings (cur={hi:.1f}%)"
                )
                _log.warning("%s", msg)
                await self._alert_primary(msg)

        if len(self._7d_history) == _PLATEAU_WINDOW and not self._plateau_alerted_7d:
            hi = max(self._7d_history)
            lo = min(self._7d_history)
            if hi - lo < _PLATEAU_DELTA and hi > 0:
                self._plateau_alerted_7d = True
                msg = (
                    f"[argus] 7d budget plateau: no burn-down over"
                    f" {_PLATEAU_WINDOW} readings (cur={hi:.1f}%)"
                )
                _log.warning("%s", msg)
                await self._alert_primary(msg)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _emit_threshold_crossed(
        self, ladder: str, threshold: int, pct: float, action: str
    ) -> None:
        await self._broadcast(
            "argus.budget.threshold_crossed",
            {"ladder": ladder, "threshold": threshold, "pct": pct, "action": action},
        )

    async def _alert_primary(self, message: str) -> None:
        try:
            await self._sender.send_alert(message, _PRIMARY_RECIPIENTS)
        except Exception:
            _log.exception("Failed to send alert: %s", message)

    async def _force_exit_all(self, reason: str) -> None:
        """Force-exit all sessions: active first, idle last."""
        _log.warning("force-exit triggered: %s", reason)
        try:
            sessions = await self._session_provider.get_sessions()
        except Exception:
            _log.exception("force_exit_all: could not get sessions")
            sessions = []

        # Active first, idle last.
        active_panes = [p for p, is_active in sessions if is_active]
        idle_panes = [p for p, is_active in sessions if not is_active]
        ordered = active_panes + idle_panes

        from artemis.exec.session_safety import process_tree_sigkill  # noqa: PLC0415

        for pane in ordered:
            try:
                # session_id=None: pane ≠ session_id; None is documented-acceptable
                result = await process_tree_sigkill(pane, session_id=None)
                _log.info(
                    "force-exit pane=%s killed_pids=%d window=%s",
                    pane,
                    len(result.killed_pids),
                    result.window_killed,
                )
            except Exception:
                _log.exception("force-exit failed for pane=%s", pane)

    async def _broadcast(self, topic: str, data: dict[str, Any]) -> None:
        try:
            await self._event_bus.broadcast(topic, data)
        except Exception:
            _log.exception("broadcast %s failed", topic)


# ---------------------------------------------------------------------------
# Day-N helpers
# ---------------------------------------------------------------------------


def _current_day_n() -> int:
    """Return the current day within the 7-day period (1-indexed, based on weekday).

    Uses local midnight roll: day 1 = Monday (weekday 0), day 7 = Sunday.
    Falls back to ISO weekday (1=Mon, 7=Sun) aligned with 7-day budget periods.
    """
    return datetime.now().isoweekday()  # 1=Mon ... 7=Sun


def _r_day_threshold(day_n: int) -> float:
    """Return (R) day-N budget threshold: floor(98*N/7)."""
    return math.floor(98 * day_n / 7)
