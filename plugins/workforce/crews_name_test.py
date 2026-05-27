"""crewmates.name column smoke-test — fresh DB + existing-DB idempotent upgrade.

Tests:
 1. Fresh DB (via _init_schema) has name column.
 2. Existing DB without name column gains it after _init_schema.
 3. Re-running _init_schema on a DB that already has name is safe (no error).

Run: .venv/bin/python plugins/workforce/crews_name_test.py
"""

import sqlite3
import tempfile
from pathlib import Path
from unittest import mock


def _col_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _make_db_without_name(path: str) -> None:
    """Create a crewmates table WITHOUT the name column (simulates a pre-Phase-1 DB)."""
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE crews (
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
        CREATE TABLE crewmates (
            crewmate_id     TEXT    PRIMARY KEY,
            crew_id         TEXT    NOT NULL,
            parent_id       TEXT    NOT NULL,
            created_at      INTEGER NOT NULL,
            status          TEXT    NOT NULL CHECK (status IN ('active', 'killed')),
            killed_at       INTEGER,
            last_cleared_at INTEGER
        )
        """
    )
    conn.commit()
    conn.close()


def test_fresh_db_has_name_column() -> None:
    """Cell 1: fresh DB (via _init_schema) has crewmates.name."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews import _init_schema
            _init_schema()

        conn = sqlite3.connect(str(db_path))
        try:
            cols = _col_names(conn, "crewmates")
            assert "name" in cols, f"crewmates missing name column (cols={cols})"
        finally:
            conn.close()
    print("PASS cell 1: fresh DB has crewmates.name")


def test_existing_db_without_name_gains_column() -> None:
    """Cell 2: existing DB without name column gets it after _init_schema."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _make_db_without_name(str(db_path))

        # Verify name is absent before
        conn = sqlite3.connect(str(db_path))
        cols_before = _col_names(conn, "crewmates")
        conn.close()
        assert "name" not in cols_before, "test setup error: name already present"

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews import _init_schema
            _init_schema()

        conn2 = sqlite3.connect(str(db_path))
        try:
            cols_after = _col_names(conn2, "crewmates")
            assert "name" in cols_after, (
                f"name column missing after _init_schema (cols={cols_after})"
            )
        finally:
            conn2.close()
    print("PASS cell 2: existing DB without name gains it after _init_schema")


def test_existing_db_with_name_idempotent() -> None:
    """Cell 3: re-running _init_schema when name already present is safe (no error)."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews import _init_schema
            _init_schema()  # First run — creates name column
            _init_schema()  # Second run — must not raise

        conn = sqlite3.connect(str(db_path))
        try:
            cols = _col_names(conn, "crewmates")
            assert "name" in cols, "name column gone after second _init_schema"
        finally:
            conn.close()
    print("PASS cell 3: _init_schema idempotent when name already present")


def test_name_column_accepts_null_and_text() -> None:
    """Cell 4: name column is nullable (TEXT, no NOT NULL) and accepts values."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews import _init_schema
            _init_schema()

        conn = sqlite3.connect(str(db_path))
        try:
            # NULL name allowed
            conn.execute(
                "INSERT INTO crewmates (crewmate_id, crew_id, parent_id, created_at, status)"
                " VALUES ('cm-null', 'crew-1', 'tl-test', 1000, 'active')"
            )
            # Named crewmate
            conn.execute(
                "INSERT INTO crewmates (crewmate_id, crew_id, parent_id, created_at, status, name)"
                " VALUES ('cm-named', 'crew-1', 'tl-test', 1001, 'active', 'my-worker')"
            )
            conn.commit()
            null_row = conn.execute(
                "SELECT name FROM crewmates WHERE crewmate_id='cm-null'"
            ).fetchone()
            named_row = conn.execute(
                "SELECT name FROM crewmates WHERE crewmate_id='cm-named'"
            ).fetchone()
            assert null_row[0] is None, f"expected NULL name; got {null_row[0]!r}"
            assert named_row[0] == "my-worker", f"expected 'my-worker'; got {named_row[0]!r}"
        finally:
            conn.close()
    print("PASS cell 4: name column accepts NULL and TEXT values")


def main() -> int:
    test_fresh_db_has_name_column()
    test_existing_db_without_name_gains_column()
    test_existing_db_with_name_idempotent()
    test_name_column_accepts_null_and_text()
    print("\nPASS: all 4 crewmates.name cells")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
