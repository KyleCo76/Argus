"""Workforce plugin — SQLite errand registry schema + retention sweeper.

Plugin-local SQLite at ~/.artemis/plugins/workforce/errands.db (TL-Workforce
decision: isolates plugin state from Argus core DB; supports removable-plugin
v2 vision).

Schema and retention windows are SEALED per plan §H D17 / line 901:
  active    = indefinite while running (never swept)
  completed = 4 hours after completed_at
  failed    = 15 days  after completed_at
"""

from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Retention windows — SEALED per plan §H D17 line 901 — do NOT change
# ---------------------------------------------------------------------------

COMPLETED_RETENTION_SECONDS = 4 * 60 * 60         # 4 hours
FAILED_RETENTION_SECONDS    = 15 * 24 * 60 * 60   # 15 days


# ---------------------------------------------------------------------------
# DB path
# ---------------------------------------------------------------------------

def _db_path() -> Path:
    p = Path("~/.artemis/plugins/workforce/errands.db").expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------
# Schema init — idempotent; called by W1 main.py on pending → spawning
# ---------------------------------------------------------------------------

def _init_schema() -> None:
    """Create errands table and indexes if they do not exist."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS errands (
                errand_id    TEXT    PRIMARY KEY,
                parent_id    TEXT    NOT NULL,
                dispatched_at INTEGER NOT NULL,
                status       TEXT    NOT NULL CHECK (status IN ('active', 'completed', 'failed')),
                completed_at INTEGER,
                signal_used  TEXT,
                autopsy_path TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_errands_status_completed_at
                ON errands (status, completed_at)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_errands_parent_id
                ON errands (parent_id)
            """
        )
    _log.info("workforce.retention: schema ready at %s", _db_path())


# ---------------------------------------------------------------------------
# Retention sweeper — clock-injectable for CR-H item 13 CI testability
# ---------------------------------------------------------------------------

def sweep_expired_errands(now: int | None = None) -> dict[str, int]:
    """Delete expired completed + failed errands. Active records are never swept.

    Args:
        now: Unix epoch seconds. Pass a synthetic value in CI to test clock-
             dependent deletion boundaries (CR-H item 13). Defaults to
             int(time.time()) when None.

    Returns:
        {"completed_deleted": <int>, "failed_deleted": <int>}
    """
    now = now if now is not None else int(time.time())

    completed_cutoff = now - COMPLETED_RETENTION_SECONDS
    failed_cutoff    = now - FAILED_RETENTION_SECONDS

    with sqlite3.connect(_db_path()) as conn:
        c1 = conn.execute(
            "DELETE FROM errands WHERE status = 'completed' AND completed_at < ?",
            (completed_cutoff,),
        )
        c2 = conn.execute(
            "DELETE FROM errands WHERE status = 'failed' AND completed_at < ?",
            (failed_cutoff,),
        )

    result = {"completed_deleted": c1.rowcount, "failed_deleted": c2.rowcount}
    if result["completed_deleted"] or result["failed_deleted"]:
        _log.info("workforce.retention: sweep deleted %s", result)
    return result


# ---------------------------------------------------------------------------
# Hourly sweep coroutine — registered at plugin healthy state entry by W1
# ---------------------------------------------------------------------------

async def run_hourly_sweeper() -> None:
    """Asyncio task: sweep expired errands every 3600 seconds indefinitely."""
    import asyncio

    while True:
        await asyncio.sleep(3600)
        try:
            sweep_expired_errands()
        except Exception:
            _log.exception("workforce.retention: hourly sweep failed")


# ---------------------------------------------------------------------------
# CRUD helpers — used by W2 dispatch.py + W3 signals.py; no raw SQL elsewhere
# ---------------------------------------------------------------------------

def _row_factory(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row


def insert_errand(errand_id: str, parent_id: str, dispatched_at: int) -> None:
    """Insert a new errand in 'active' status."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            INSERT INTO errands (errand_id, parent_id, dispatched_at, status)
            VALUES (?, ?, ?, 'active')
            """,
            (errand_id, parent_id, dispatched_at),
        )


def mark_errand_completed(
    errand_id: str, completed_at: int, signal_used: str
) -> None:
    """Transition errand to 'completed'; record signal_used and completed_at."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            UPDATE errands
               SET status = 'completed', completed_at = ?, signal_used = ?
             WHERE errand_id = ?
            """,
            (completed_at, signal_used, errand_id),
        )


def mark_errand_failed(
    errand_id: str, completed_at: int, autopsy_path: str | None
) -> None:
    """Transition errand to 'failed'; record completed_at and optional autopsy_path."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            UPDATE errands
               SET status = 'failed', completed_at = ?, autopsy_path = ?
             WHERE errand_id = ?
            """,
            (completed_at, autopsy_path, errand_id),
        )


def get_errand(errand_id: str) -> dict | None:
    """Return errand row as dict, or None if not found (for mcp://errands/{id})."""
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        row = conn.execute(
            "SELECT * FROM errands WHERE errand_id = ?", (errand_id,)
        ).fetchone()
    return dict(row) if row is not None else None


def list_errands_by_parent(parent_id: str) -> list[dict]:
    """Return all errands for parent_id (Phase E ancestor-walk filters at router-gate)."""
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        rows = conn.execute(
            "SELECT * FROM errands WHERE parent_id = ?", (parent_id,)
        ).fetchall()
    return [dict(r) for r in rows]
