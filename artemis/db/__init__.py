"""Argus async SQLite database — process singleton.

Usage:
    from artemis.db import get_db

    # At daemon startup (once):
    db = await get_db(db_path="/var/lib/artemis/artemis.db")

    # Everywhere else:
    db = await get_db()
    row = await db.fetch_one("SELECT * FROM sessions WHERE id = ?", (session_id,))
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import aiosqlite

from artemis.db.schema import apply_pending_migrations

_DB: Database | None = None


async def get_db(db_path: str | Path | None = None) -> "Database":
    """Return the process-singleton Database instance.

    First call must supply db_path; it opens the connection, sets pragmas,
    and runs any pending migrations. Subsequent calls return the same instance
    regardless of db_path.
    """
    global _DB
    if _DB is None:
        if db_path is None:
            raise RuntimeError("First get_db() call must specify db_path")
        _DB = await Database._open(db_path)
    return _DB


class Database:
    """Async SQLite wrapper backed by aiosqlite.

    Implements the Database Protocol from artemis._interfaces.
    Pragmas set at open: WAL + busy_timeout=5000 + synchronous=NORMAL + foreign_keys=ON.

    Uses isolation_level=None (SQLite autocommit) so that:
    - Standalone execute() calls are committed immediately by SQLite.
    - transaction() wraps statements in an explicit BEGIN/COMMIT/ROLLBACK block
      without conflicting with Python sqlite3's own implicit transaction management.
    """

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    @classmethod
    async def _open(cls, db_path: str | Path) -> "Database":
        path = str(db_path)

        # Run migrations synchronously before the async connection opens.
        # apply_pending_migrations sets WAL mode so the file is in WAL journal
        # mode before aiosqlite connects.
        apply_pending_migrations(path)

        # isolation_level=None → SQLite autocommit mode. Each DML/DDL statement
        # is committed immediately unless wrapped in an explicit BEGIN by
        # transaction(). This avoids conflicts with Python sqlite3's implicit
        # transaction management.
        conn = await aiosqlite.connect(path, isolation_level=None)
        conn.row_factory = aiosqlite.Row

        await conn.execute("PRAGMA journal_mode = WAL")
        await conn.execute("PRAGMA busy_timeout = 5000")
        await conn.execute("PRAGMA synchronous = NORMAL")
        await conn.execute("PRAGMA foreign_keys = ON")

        return cls(conn)

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> None:
        """Execute INSERT / UPDATE / DELETE / DDL.

        Outside a transaction() block: autocommitted immediately (isolation_level=None).
        Inside a transaction() block: deferred until the block's COMMIT.
        """
        await self._conn.execute(sql, params)

    async def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> aiosqlite.Row | None:
        """Execute SELECT; return the first matching row or None."""
        async with self._conn.execute(sql, params) as cursor:
            return await cursor.fetchone()

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[aiosqlite.Row]:
        """Execute SELECT; return all matching rows."""
        async with self._conn.execute(sql, params) as cursor:
            return list(await cursor.fetchall())

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[None]:
        """Async context manager wrapping statements in BEGIN/COMMIT/ROLLBACK.

        Usage:
            async with db.transaction():
                await db.execute(...)
                await db.execute(...)

        Rolls back automatically on exception.
        """
        await self._conn.execute("BEGIN")
        try:
            yield
            await self._conn.execute("COMMIT")
        except Exception:
            await self._conn.execute("ROLLBACK")
            raise
