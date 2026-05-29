"""Read-only core-internal accessor for workforce-plugin crews.db.

Needed by the friendly-name resolver (T1 §2 cascade + #team/member).
Does NOT import plugins/workforce/crews.py; opens crews.db read-only.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

_log = logging.getLogger(__name__)


def default_workforce_db_path() -> Path:
    return Path("~/.artemis/plugins/workforce/crews.db").expanduser()


def open_workforce_db(db_path: Path | None = None) -> sqlite3.Connection | None:
    """Open crews.db read-only. Returns None if the DB does not exist."""
    path = db_path if db_path is not None else default_workforce_db_path()
    if not path.exists():
        _log.debug("workforce_name_accessor: crews.db absent at %s", path)
        return None
    uri = f"file:{path}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def get_caller_crew(
    conn: sqlite3.Connection, caller_id: str
) -> tuple[str, str] | None:
    """Return (crew_id, crew_parent_id) if caller_id is an active crewmate, else None."""
    row = conn.execute(
        "SELECT cm.crew_id, c.parent_id"
        " FROM crewmates cm JOIN crews c ON cm.crew_id = c.crew_id"
        " WHERE cm.crewmate_id = ? AND cm.status = 'active' AND c.status = 'active'"
        " LIMIT 1",
        (caller_id,),
    ).fetchone()
    return (row[0], row[1]) if row else None


def find_crew_by_name(
    conn: sqlite3.Connection, name: str
) -> tuple[str, str] | None:
    """Return (crew_id, parent_id) for an active crew by name, or None."""
    row = conn.execute(
        "SELECT crew_id, parent_id FROM crews"
        " WHERE name = ? AND status = 'active' LIMIT 1",
        (name,),
    ).fetchone()
    return (row[0], row[1]) if row else None


def find_crewmate_in_crew(
    conn: sqlite3.Connection, crew_id: str, name: str
) -> str | None:
    """Return crewmate_id for an active crewmate with given name in given crew, or None."""
    row = conn.execute(
        "SELECT crewmate_id FROM crewmates"
        " WHERE crew_id = ? AND name = ? AND status = 'active' LIMIT 1",
        (crew_id, name),
    ).fetchone()
    return row[0] if row else None


def find_caller_crewmates_by_name(
    conn: sqlite3.Connection,
    caller_id: str,
    name: str,
) -> list[str]:
    """Return crewmate_ids in caller's active crews that have the given crewmate name."""
    rows = conn.execute(
        "SELECT cm.crewmate_id FROM crewmates cm"
        " JOIN crews c ON cm.crew_id = c.crew_id"
        " WHERE c.parent_id = ? AND cm.name = ?"
        " AND cm.status = 'active' AND c.status = 'active'",
        (caller_id, name),
    ).fetchall()
    return [r[0] for r in rows]
