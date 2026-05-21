"""Argus-side friendly-name → agent_id translation (V2 Phase II II.1).

Name-keyed addressing is Argus-only; Hermes routing stays canonical agent_id.
Schema lives in argus.db. Shim wiring into send_message is added at II.2.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from typing import Annotated

from pydantic import StringConstraints

_log = logging.getLogger(__name__)

# §2.5 T5 canonical AgentId regex — cross-PR ID-shape contract.
# Other wave-1 workers IMPORT from here; do NOT re-declare elsewhere.
AgentId = Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9-]{0,62}[a-z0-9]$', strict=True)]

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS hermes_names (
    name_lower      TEXT NOT NULL,
    canonical_name  TEXT NOT NULL,
    agent_id        TEXT NOT NULL,
    registered_at   REAL NOT NULL,
    deregistered_at REAL,
    PRIMARY KEY (name_lower, registered_at)
);
CREATE UNIQUE INDEX IF NOT EXISTS hermes_names_active_name_idx
    ON hermes_names (name_lower) WHERE deregistered_at IS NULL;
"""


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA_SQL)
    conn.commit()


def register_name(conn: sqlite3.Connection, name: str, agent_id: str) -> dict:
    """Bind name → agent_id. Returns error dict if name already has an active binding."""
    name_lower = name.lower()
    existing = conn.execute(
        "SELECT agent_id FROM hermes_names WHERE name_lower = ? AND deregistered_at IS NULL",
        (name_lower,),
    ).fetchone()
    if existing is not None:
        return {
            "error": "name_in_use",
            "detail": f"name '{name}' already bound to agent_id '{existing[0]}'; deregister first",
        }
    conn.execute(
        "INSERT INTO hermes_names (name_lower, canonical_name, agent_id, registered_at)"
        " VALUES (?, ?, ?, ?)",
        (name_lower, name, agent_id, time.time()),
    )
    conn.commit()
    return {"ok": True, "name": name, "agent_id": agent_id}


def deregister_name(conn: sqlite3.Connection, name: str) -> dict:
    """Soft-delete active binding for name. Idempotent-safe if no binding exists."""
    name_lower = name.lower()
    cur = conn.execute(
        "UPDATE hermes_names SET deregistered_at = ?"
        " WHERE name_lower = ? AND deregistered_at IS NULL",
        (time.time(), name_lower),
    )
    conn.commit()
    if cur.rowcount == 0:
        return {"error": "no_active_binding"}
    return {"ok": True, "name": name}


def resolve_name(conn: sqlite3.Connection, name: str) -> str | None:
    """Return canonical agent_id for name, or None if no active binding exists."""
    name_lower = name.lower()
    row = conn.execute(
        "SELECT agent_id FROM hermes_names WHERE name_lower = ? AND deregistered_at IS NULL",
        (name_lower,),
    ).fetchone()
    return row[0] if row is not None else None
