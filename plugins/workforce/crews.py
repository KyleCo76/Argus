"""Workforce plugin — SQLite crew + crewmate registries (V2 Phase I).

Plugin-local SQLite at ~/.artemis/plugins/workforce/crews.db (SEPARATE from
errands.db per v2-crew-crewmate-persistence-notes.md §4.2 belt-and-suspenders:
Signal B's get_errand() lookup returns None for non-errand-registered senders,
protecting Crew/Crewmate sessions from spurious Signal-B close).

PERSISTENCE INVARIANT (SEALED — v2-crew-crewmate-persistence-notes.md §3):
Crew and Crewmate exit ONLY via:
  1. Explicit tool call (dismiss_crew / kill_crewmate / kill_crew); ancestor-
     of-target permission-gated at Phase E router-gate.
  2. Parent exit cascade triggered by registry session-graph traversal.

Crew/Crewmate MUST NOT exit via Signal A (Stop-hook idle) or Signal B
(Hermes 'complete:' prefix). Protection: separate table → get_errand(crewmate_id)
returns None at signals.py:102 → Signal B no-op; signals.py:76 role filter
(role=='errand' only) → Signal A no-op for role=='crewmate' or role=='crew'.

Retention windows mirror v1.5 errand windows:
  active     = indefinite while running (never swept)
  dismissed  = 4 hours after dismissed_at  (crew analog of 'completed')
  killed     = 15 days after killed_at     (crew/crewmate analog of 'failed')
"""

from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Retention windows — SEALED per v2-crew-crewmate-persistence-notes.md §3
# ---------------------------------------------------------------------------

DISMISSED_CREW_RETENTION_SECONDS  = 4 * 60 * 60         # 4 hours (analog to completed errands)
KILLED_CREW_RETENTION_SECONDS     = 15 * 24 * 60 * 60   # 15 days (analog to failed errands)
KILLED_CREWMATE_RETENTION_SECONDS = 15 * 24 * 60 * 60   # 15 days (failure-class for autopsy)


# ---------------------------------------------------------------------------
# DB path — SEPARATE file from errands.db per memo §4.2 registry-separation
# ---------------------------------------------------------------------------

def _db_path() -> Path:
    p = Path("~/.artemis/plugins/workforce/crews.db").expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------
# Schema init — idempotent; creates crews + crewmates tables + all indexes
# ---------------------------------------------------------------------------

def _init_schema() -> None:
    """Create crews + crewmates tables and indexes if they do not exist."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS crews (
                crew_id      TEXT    PRIMARY KEY,
                name         TEXT    NOT NULL UNIQUE,
                parent_id    TEXT    NOT NULL,
                kind         TEXT,
                created_at   INTEGER NOT NULL,
                status       TEXT    NOT NULL CHECK (status IN ('active', 'dismissed', 'killed')),
                dismissed_at INTEGER,
                killed_at    INTEGER
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_crews_parent_id
                ON crews (parent_id)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_crews_status_dismissed_at
                ON crews (status, dismissed_at)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS crewmates (
                crewmate_id     TEXT    PRIMARY KEY,
                crew_id         TEXT    NOT NULL,
                parent_id       TEXT    NOT NULL,
                created_at      INTEGER NOT NULL,
                status          TEXT    NOT NULL CHECK (status IN ('active', 'killed')),
                killed_at       INTEGER,
                last_cleared_at INTEGER,
                name            TEXT
            )
            """
        )
        # Idempotent ALTER for existing DBs (fresh DBs already have the column above)
        existing = {row[1] for row in conn.execute("PRAGMA table_info(crewmates)")}
        if "name" not in existing:
            conn.execute("ALTER TABLE crewmates ADD COLUMN name TEXT")
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_crewmates_crew_id
                ON crewmates (crew_id)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_crewmates_parent_id
                ON crewmates (parent_id)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_crewmates_status_killed_at
                ON crewmates (status, killed_at)
            """
        )
    _log.info("workforce.crews: schema ready at %s", _db_path())


# ---------------------------------------------------------------------------
# Row factory helper — mirroring retention.py pattern
# ---------------------------------------------------------------------------

def _row_factory(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row


# ---------------------------------------------------------------------------
# Crew CRUD
# ---------------------------------------------------------------------------

def insert_crew(
    crew_id: str,
    name: str,
    parent_id: str,
    kind: str | None,
    created_at: int,
) -> None:
    """Insert a new crew in 'active' status."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            INSERT INTO crews (crew_id, name, parent_id, kind, created_at, status)
            VALUES (?, ?, ?, ?, ?, 'active')
            """,
            (crew_id, name, parent_id, kind, created_at),
        )


def get_crew(crew_id: str) -> dict | None:
    """Return crew row as dict, or None if not found (for mcp://crews/{id})."""
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        row = conn.execute(
            "SELECT * FROM crews WHERE crew_id = ?", (crew_id,)
        ).fetchone()
    return dict(row) if row is not None else None


def get_crew_by_name(name: str) -> dict | None:
    """Return crew row as dict by name, or None if not found (for dismiss_crew(name) ergonomics)."""
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        row = conn.execute(
            "SELECT * FROM crews WHERE name = ?", (name,)
        ).fetchone()
    return dict(row) if row is not None else None


def list_crews_by_parent(parent_id: str) -> list[dict]:
    """Return all crews for parent_id (for mcp://crews resource + parent-cascade)."""
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        rows = conn.execute(
            "SELECT * FROM crews WHERE parent_id = ?", (parent_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def mark_crew_dismissed(crew_id: str, dismissed_at: int) -> None:
    """Transition crew to 'dismissed'; record dismissed_at (graceful exit)."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            UPDATE crews
               SET status = 'dismissed', dismissed_at = ?
             WHERE crew_id = ?
            """,
            (dismissed_at, crew_id),
        )


def mark_crew_killed(crew_id: str, killed_at: int) -> None:
    """Transition crew to 'killed'; populate dismissed_at + killed_at (force exit)."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            UPDATE crews
               SET status = 'killed', dismissed_at = ?, killed_at = ?
             WHERE crew_id = ?
            """,
            (killed_at, killed_at, crew_id),
        )


# ---------------------------------------------------------------------------
# Crewmate CRUD
# ---------------------------------------------------------------------------

def insert_crewmate(
    crewmate_id: str,
    crew_id: str,
    parent_id: str,
    created_at: int,
    name: str | None = None,
) -> None:
    """Insert a new crewmate in 'active' status. name stored if provided."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            INSERT INTO crewmates (crewmate_id, crew_id, parent_id, created_at, status, name)
            VALUES (?, ?, ?, ?, 'active', ?)
            """,
            (crewmate_id, crew_id, parent_id, created_at, name),
        )


def get_crewmate(crewmate_id: str) -> dict | None:
    """Return crewmate row as dict, or None if not found."""
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        row = conn.execute(
            "SELECT * FROM crewmates WHERE crewmate_id = ?", (crewmate_id,)
        ).fetchone()
    return dict(row) if row is not None else None


def list_crewmates_in_crew(crew_id: str) -> list[dict]:
    """Return all crewmates for crew_id (for mcp://crews/{name}/crewmates + crew-cascade)."""
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        rows = conn.execute(
            "SELECT * FROM crewmates WHERE crew_id = ?", (crew_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def list_crewmates_by_parent(parent_id: str) -> list[dict]:
    """Return all crewmates for parent_id (for parent-cascade)."""
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        rows = conn.execute(
            "SELECT * FROM crewmates WHERE parent_id = ?", (parent_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_active_crewmate_by_name_in_crew(crew_id: str, name: str) -> dict | None:
    """Return the first active crewmate in crew with the given name, or None.

    Used by spawn_crewmate C3 collision guard (§2.6): raises crewmate_name_collision
    if this returns non-None before insert.
    """
    with sqlite3.connect(_db_path()) as conn:
        _row_factory(conn)
        row = conn.execute(
            "SELECT * FROM crewmates WHERE crew_id = ? AND name = ? AND status = 'active'",
            (crew_id, name),
        ).fetchone()
    return dict(row) if row is not None else None


def mark_crewmate_killed(crewmate_id: str, killed_at: int) -> None:
    """Transition crewmate to 'killed'; record killed_at (explicit kill or crew-cascade)."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            UPDATE crewmates
               SET status = 'killed', killed_at = ?
             WHERE crewmate_id = ?
            """,
            (killed_at, crewmate_id),
        )


def mark_crewmate_cleared(crewmate_id: str, cleared_at: int) -> None:
    """Update last_cleared_at only; does NOT change status (/clear resets context only)."""
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            UPDATE crewmates
               SET last_cleared_at = ?
             WHERE crewmate_id = ?
            """,
            (cleared_at, crewmate_id),
        )


def mark_crewmates_killed_batch(crewmate_ids: list[str], killed_at: int) -> int:
    """Transition multiple active crewmates to 'killed' in one transaction.

    Used for bulk cleanup after confirmed OS-level kill (e.g. dead tmux session
    fleet with no live processes). Returns the number of rows updated.
    Only transitions 'active' rows; already-killed rows are left unchanged.
    """
    if not crewmate_ids:
        return 0
    placeholders = ",".join("?" * len(crewmate_ids))
    with sqlite3.connect(_db_path()) as conn:
        cur = conn.execute(
            f"""
            UPDATE crewmates
               SET status = 'killed', killed_at = ?
             WHERE crewmate_id IN ({placeholders}) AND status = 'active'
            """,
            [killed_at, *crewmate_ids],
        )
    return cur.rowcount


# ---------------------------------------------------------------------------
# Retention sweeper — clock-injectable for CI testability
# ---------------------------------------------------------------------------

def sweep_expired_crews_and_crewmates(now: int | None = None) -> dict[str, int]:
    """Delete expired dismissed/killed crews + killed crewmates. Active records are never swept.

    Args:
        now: Unix epoch seconds. Pass a synthetic value in CI to test clock-
             dependent deletion boundaries. Defaults to int(time.time()) when None.

    Returns:
        {"crews_dismissed_deleted": N, "crews_killed_deleted": N, "crewmates_killed_deleted": N}
    """
    now = now if now is not None else int(time.time())

    dismissed_cutoff        = now - DISMISSED_CREW_RETENTION_SECONDS
    crew_killed_cutoff      = now - KILLED_CREW_RETENTION_SECONDS
    crewmate_killed_cutoff  = now - KILLED_CREWMATE_RETENTION_SECONDS

    with sqlite3.connect(_db_path()) as conn:
        c1 = conn.execute(
            "DELETE FROM crews WHERE status = 'dismissed' AND dismissed_at < ?",
            (dismissed_cutoff,),
        )
        c2 = conn.execute(
            "DELETE FROM crews WHERE status = 'killed' AND killed_at < ?",
            (crew_killed_cutoff,),
        )
        c3 = conn.execute(
            "DELETE FROM crewmates WHERE status = 'killed' AND killed_at < ?",
            (crewmate_killed_cutoff,),
        )

    result = {
        "crews_dismissed_deleted":  c1.rowcount,
        "crews_killed_deleted":     c2.rowcount,
        "crewmates_killed_deleted": c3.rowcount,
    }
    if any(result.values()):
        _log.info("workforce.crews: sweep deleted %s", result)
    return result


# ---------------------------------------------------------------------------
# Hourly sweep coroutine — registered at plugin healthy state entry
# ---------------------------------------------------------------------------

async def run_hourly_sweeper() -> None:
    """Asyncio task: sweep expired crews + crewmates every 3600 seconds indefinitely."""
    import asyncio

    while True:
        await asyncio.sleep(3600)
        try:
            sweep_expired_crews_and_crewmates()
        except Exception:
            _log.exception("workforce.crews: hourly sweep failed")
