"""Migration runner for Argus core + plugin schema.

Discovers SQL migration files from:
  - argus/db/migrations/   (a1 core tables; this package)
  - argus/plugin/migrations/ (a2 plugin tables; may not exist yet)

Applied migrations are tracked in the `_migrations` meta-table.
Re-applying an already-applied migration is a no-op (idempotent).
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

_CORE_MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_PLUGIN_MIGRATIONS_DIR = Path(__file__).parent.parent / "plugin" / "migrations"

_DEPENDS_ON_RE = re.compile(r"--\s*depends_on:\s*\[([^\]]*)\]")


def _parse_depends_on(sql: str) -> list[str]:
    m = _DEPENDS_ON_RE.search(sql)
    if not m:
        return []
    raw = m.group(1).strip()
    if not raw:
        return []
    return [dep.strip().strip("'\"") for dep in raw.split(",") if dep.strip()]


def _collect_migrations(directory: Path) -> dict[str, Path]:
    """Return {migration_name: path} for all .sql files in directory.

    Migration name is derived from the filename stem (e.g., '0001_core_initial').
    Returns empty dict if directory does not exist (graceful — plugin dir may be absent).
    """
    if not directory.exists():
        return {}
    return {p.stem: p for p in sorted(directory.glob("*.sql"))}


def _topological_order(migrations: dict[str, Path]) -> list[str]:
    """Return migration names in dependency-resolved lexicographic order.

    Within a dependency tier, names are sorted lexicographically so the
    application order is deterministic.
    """
    deps: dict[str, list[str]] = {}
    for name, path in migrations.items():
        sql = path.read_text(encoding="utf-8")
        deps[name] = _parse_depends_on(sql)

    ordered: list[str] = []
    visited: set[str] = set()
    in_progress: set[str] = set()

    def visit(name: str) -> None:
        if name in visited:
            return
        if name in in_progress:
            raise RuntimeError(f"Circular dependency in migrations involving '{name}'")
        in_progress.add(name)
        for dep in deps.get(name, []):
            if dep not in migrations:
                # Dependency from another package already applied; skip gracefully.
                continue
            visit(dep)
        in_progress.discard(name)
        visited.add(name)
        ordered.append(name)

    for name in sorted(migrations):
        visit(name)

    return ordered


def apply_pending_migrations(db_path: str) -> None:
    """Apply all pending migrations to the SQLite database at db_path.

    Uses a synchronous sqlite3 connection (called at daemon startup before the
    async event loop is running). WAL pragma is set here so the database is in
    WAL mode before the aiosqlite async connection opens.

    Raises RuntimeError if a migration file cannot be applied.
    """
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS _migrations (
                name        TEXT PRIMARY KEY,
                applied_at  INTEGER NOT NULL
            )
            """
        )
        conn.commit()

        already_applied: set[str] = {
            row[0] for row in conn.execute("SELECT name FROM _migrations")
        }

        core = _collect_migrations(_CORE_MIGRATIONS_DIR)
        plugin = _collect_migrations(_PLUGIN_MIGRATIONS_DIR)
        all_migrations = {**core, **plugin}

        ordered = _topological_order(all_migrations)

        for name in ordered:
            if name in already_applied:
                continue
            path = all_migrations[name]
            sql = path.read_text(encoding="utf-8")
            try:
                conn.executescript(sql)
                conn.execute(
                    "INSERT INTO _migrations (name, applied_at) VALUES (?, strftime('%s', 'now'))",
                    (name,),
                )
                conn.commit()
            except sqlite3.Error as exc:
                conn.rollback()
                raise RuntimeError(
                    f"Failed to apply migration '{name}' from {path}: {exc}"
                ) from exc
    finally:
        conn.close()
