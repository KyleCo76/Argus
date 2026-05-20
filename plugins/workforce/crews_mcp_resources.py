"""Workforce plugin — MCP resource handlers for crews/crewmates registry (V2 Phase I).

Three read-only handlers:
  mcp://crews                  → list_crews_resource()
  mcp://crews/{name}           → crew_by_name_resource()
  mcp://crews/{name}/crewmates → crew_crewmates_resource()

Stage-state note: no ancestor-aggregation precedent found (errands resource is a stub);
defaulting to owner-only filter (list_crews_by_parent) per brief §3 fallback.
_caller_session_id_var must be set by the plugin host before resource dispatch; returns
empty list when unset (safe default — no data leak without caller identity).
"""

from __future__ import annotations

import contextvars
import json
import logging
from typing import Any

from plugins.workforce.crews import (
    get_crew_by_name,
    list_crewmates_in_crew,
    list_crews_by_parent,
)

_log = logging.getLogger(__name__)

# Set by the plugin host before dispatching resource requests; defaults to "<unknown>".
_caller_session_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "crews_caller_session_id", default="<unknown>"
)


async def list_crews_resource() -> str:
    """mcp://crews — list crews owned by the current caller with active crewmate counts."""
    caller_id = _caller_session_id_var.get()
    crew_rows = list_crews_by_parent(caller_id)
    crews: list[dict[str, Any]] = []
    for row in crew_rows:
        crewmates = list_crewmates_in_crew(row["crew_id"])
        active_count = sum(1 for c in crewmates if c["status"] == "active")
        crews.append(
            {
                "crew_id": row["crew_id"],
                "name": row["name"],
                "parent_id": row["parent_id"],
                "kind": row["kind"],
                "status": row["status"],
                "created_at": row["created_at"],
                "crewmate_count": active_count,
            }
        )
    _log.debug("mcp://crews: caller=%s returned %d crews", caller_id, len(crews))
    return json.dumps({"crews": crews})


async def crew_by_name_resource(name: str) -> str:
    """mcp://crews/{name} — single crew row + active crewmate count.

    Raises ValueError if the named crew does not exist.
    """
    row = get_crew_by_name(name)
    if row is None:
        raise ValueError(f"mcp://crews/{name}: crew not found")
    crewmates = list_crewmates_in_crew(row["crew_id"])
    active_count = sum(1 for c in crewmates if c["status"] == "active")
    crew: dict[str, Any] = {
        "crew_id": row["crew_id"],
        "name": row["name"],
        "parent_id": row["parent_id"],
        "kind": row["kind"],
        "status": row["status"],
        "created_at": row["created_at"],
        "dismissed_at": row.get("dismissed_at"),
        "killed_at": row.get("killed_at"),
        "active_crewmate_count": active_count,
    }
    _log.debug("mcp://crews/%s: found crew_id=%s", name, row["crew_id"])
    return json.dumps({"crew": crew})


async def crew_crewmates_resource(name: str) -> str:
    """mcp://crews/{name}/crewmates — active crewmates in the named crew.

    Raises ValueError if the named crew does not exist.
    """
    crew_row = get_crew_by_name(name)
    if crew_row is None:
        raise ValueError(f"mcp://crews/{name}/crewmates: crew not found")
    all_crewmates = list_crewmates_in_crew(crew_row["crew_id"])
    active = [
        {
            "crewmate_id": c["crewmate_id"],
            "crew_id": c["crew_id"],
            "parent_id": c["parent_id"],
            "status": c["status"],
            "created_at": c["created_at"],
            "last_cleared_at": c.get("last_cleared_at"),
            "killed_at": c.get("killed_at"),
        }
        for c in all_crewmates
        if c["status"] == "active"
    ]
    _log.debug(
        "mcp://crews/%s/crewmates: crew_id=%s returned %d active",
        name,
        crew_row["crew_id"],
        len(active),
    )
    return json.dumps({"crewmates": active})
