"""artemis.budget._background — daemon background task for Phase 5 budget monitoring.

Polls ~/.artemis/state/rate-limits.json every POLL_INTERVAL seconds, records
each snapshot to budget_history, and drives BudgetLadder for threshold checks
and plateau detection.

Also performs:
  - Statusline re-verify on startup (follows user edits automatically).
  - Daily budget_history prune in housekeeping.
  - Override-R persistence via argus_state (load on startup, save on change).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import date
from pathlib import Path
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

_POLL_INTERVAL = 30.0  # seconds between rate-limits.json polls
_PRUNE_INTERVAL = 86400.0  # prune budget_history once per day (seconds)
_DEFAULT_RATE_LIMITS_PATH = Path.home() / ".artemis" / "state" / "rate-limits.json"
_DEFAULT_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"


def _read_rate_limits(path: Path) -> dict[str, Any] | None:
    """Read rate-limits.json. Returns None if absent or unparseable."""
    try:
        text = path.read_text()
        return json.loads(text)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def _extract_pcts(data: dict[str, Any]) -> tuple[float | None, float | None]:
    """Extract five_hour_pct and seven_day_pct from rate-limits JSON."""
    rl = data.get("rate_limits") or {}
    try:
        five_hour_pct = float(rl["five_hour"]["used_percentage"])
    except (KeyError, TypeError, ValueError):
        five_hour_pct = None
    try:
        seven_day_pct = float(rl["seven_day"]["used_percentage"])
    except (KeyError, TypeError, ValueError):
        seven_day_pct = None
    return five_hour_pct, seven_day_pct


class BudgetMonitor:
    """Background budget monitoring task — instantiated in daemon lifespan."""

    def __init__(
        self,
        *,
        event_bus: EventRouter,
        sender: InternalSender,
        schedule_cancel: ScheduleCancel,
        session_messenger: SessionMessenger | None = None,
        session_provider: SessionProvider | None = None,
        rate_limits_path: Path | None = None,
        settings_path: Path | None = None,
    ) -> None:
        from artemis.budget._interfaces import (  # noqa: PLC0415
            NullSessionMessenger,
            NullSessionProvider,
        )
        from artemis.budget.ladder import BudgetLadder  # noqa: PLC0415

        self._rate_limits_path = rate_limits_path or _DEFAULT_RATE_LIMITS_PATH
        self._settings_path = settings_path or _DEFAULT_SETTINGS_PATH

        self._ladder = BudgetLadder(
            event_bus=event_bus,
            sender=sender,
            schedule_cancel=schedule_cancel,
            session_messenger=session_messenger or NullSessionMessenger(),
            session_provider=session_provider or NullSessionProvider(),
        )
        self._last_prune_date: date | None = None

    async def startup(self) -> None:
        """One-time startup: re-verify statusline + load persisted override."""
        # Re-verify/re-augment statusline (follows user edits automatically).
        try:
            from artemis.budget.statusline import augment_statusline  # noqa: PLC0415
            augment_statusline(settings_path=self._settings_path)
            _log.info("Phase 5: statusline re-verified on daemon start")
        except Exception:
            _log.exception("Phase 5: statusline re-verify failed (non-fatal)")

        # Load persisted override-r from argus_state.
        try:
            await self._load_override()
        except Exception:
            _log.exception("Phase 5: override-r load failed (non-fatal)")

    async def run_loop(self) -> None:
        """Main polling loop. Runs until CancelledError."""
        await self.startup()
        while True:
            try:
                await asyncio.sleep(_POLL_INTERVAL)
                await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                _log.exception("budget monitor tick raised; continuing")

    async def _tick(self) -> None:
        """Single poll: read rate-limits.json, record, drive ladder."""
        data = _read_rate_limits(self._rate_limits_path)
        now = int(time.time())

        five_hour_pct, seven_day_pct = (None, None)
        raw_json: str | None = None
        if data is not None:
            five_hour_pct, seven_day_pct = _extract_pcts(data)
            raw_json = json.dumps(data)

        # Record snapshot to budget_history (autocommit — isolation_level=None).
        try:
            from artemis.db import get_db  # noqa: PLC0415
            db = await get_db()
            await db.execute(
                "INSERT INTO budget_history"
                " (recorded_at, five_hour_pct, seven_day_pct, rate_limits_raw)"
                " VALUES (?, ?, ?, ?)",
                (now, five_hour_pct, seven_day_pct, raw_json),
            )
        except Exception:
            _log.exception("budget_history insert failed")

        # Drive ladder (emits events + threshold actions).
        await self._ladder.process_turn(
            five_hour_pct=five_hour_pct,
            seven_day_pct=seven_day_pct,
            recorded_at=now,
        )

        # Daily prune.
        today = date.today()
        if self._last_prune_date != today:
            self._last_prune_date = today
            try:
                from artemis.budget.housekeeping import prune_budget_history  # noqa: PLC0415
                from artemis.db import get_db as _get_db  # noqa: PLC0415
                await prune_budget_history(await _get_db())
            except Exception:
                _log.exception("budget_history prune failed (non-fatal)")

    # ------------------------------------------------------------------
    # Override-R persistence via argus_state
    # ------------------------------------------------------------------

    async def _load_override(self) -> None:
        """Load persisted override-r from argus_state; apply to ladder."""
        try:
            from artemis.db import get_db  # noqa: PLC0415
            db = await get_db()
            raw_rows = await db.fetch_all(
                "SELECT state_key, state_value FROM argus_state"
                " WHERE role='budget' AND scope_key='override_r'"
            )
            rows = {r[0]: r[1] for r in raw_rows}
        except Exception:
            _log.exception("override-r load: DB query failed")
            return

        pct_str = rows.get("value")
        day_str = rows.get("day")
        if pct_str is None or day_str is None:
            return
        try:
            pct = float(pct_str)
            day = date.fromisoformat(day_str)
        except (ValueError, TypeError):
            return

        # Only restore if the override is for today (current-day-only).
        if day == date.today():
            self._ladder.load_override_r(pct, day)
            _log.info("override-r restored: %.1f%% (day=%s)", pct, day)

    async def save_override(self, pct: float) -> None:
        """Persist override-r to argus_state + apply to in-memory ladder."""
        self._ladder.set_override_r(pct)
        today = date.today()
        try:
            from artemis.db import get_db  # noqa: PLC0415
            db = await get_db()
            now = int(time.time())
            async with db.transaction():
                for key, val in (("value", str(pct)), ("day", today.isoformat())):
                    await db.execute(
                        "INSERT INTO argus_state"
                        " (role, scope_key, state_key, state_value, updated_at)"
                        " VALUES ('budget', 'override_r', ?, ?, ?)"
                        " ON CONFLICT(role, scope_key, state_key) DO UPDATE SET"
                        " state_value=excluded.state_value,"
                        " updated_at=excluded.updated_at",
                        (key, val, now),
                    )
            _log.info("override-r persisted: %.1f%% (day=%s)", pct, today)
        except Exception:
            _log.exception("override-r persist failed")


# ---------------------------------------------------------------------------
# DB-backed SessionProvider (queries claimed_sessions)
# ---------------------------------------------------------------------------


class DbSessionProvider:
    """Queries claimed_sessions for active pane names. Active-first heuristic:
    orders by claimed_at DESC (newer sessions more likely active)."""

    async def get_sessions(self) -> list[tuple[str, bool]]:
        try:
            from artemis.db import get_db  # noqa: PLC0415
            db = await get_db()
            rows = await db.fetch_all(
                "SELECT tmux_session_name FROM claimed_sessions"
                " WHERE status='active' ORDER BY claimed_at DESC"
            )
            # Treat all claimed-active sessions as active (Phase 7 adds ctx_usage).
            return [(r[0], True) for r in rows]
        except Exception:
            _log.exception("DbSessionProvider.get_sessions failed")
            return []
