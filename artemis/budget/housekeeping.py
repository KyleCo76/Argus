"""artemis.budget.housekeeping — 30-day budget_history prune (Phase 5)."""

from __future__ import annotations

import logging
import time

_log = logging.getLogger(__name__)

_RETENTION_DAYS = 30


async def prune_budget_history(db: object, retention_days: int = _RETENTION_DAYS) -> int:
    """Delete budget_history rows older than retention_days. Returns deleted count.

    Uses a SELECT COUNT(*) pre-check so we can report how many were pruned.
    The execute() calls are autocommitted (isolation_level=None).
    """
    cutoff = int(time.time()) - retention_days * 86400

    from artemis.db import Database  # noqa: PLC0415
    _db: Database = db  # type: ignore[assignment]

    rows = await _db.fetch_one(
        "SELECT COUNT(*) FROM budget_history WHERE recorded_at < ?", (cutoff,)
    )
    deleted = rows[0] if rows else 0
    if deleted:
        await _db.execute("DELETE FROM budget_history WHERE recorded_at < ?", (cutoff,))
        _log.info("budget_history: pruned %d rows older than %d days", deleted, retention_days)
    return deleted
