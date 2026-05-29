"""Phase 7 MCP resources: session_state_argus + team_membership_argus.

Read-only observation surfaces. Pull-based: serve current SQLite state per read.
No rules.py touch for resources — reuses mcp_resource_sessions_read op_name from Phase E.
artemis_crew_status tool uses its own rules.py entry (action_rule).

Graceful degrades:
  - ctx_usage_percent: NULL (Phase 5 storage path not yet written by listeners)
  - status: NULL (Phase 4 Sentinel per-session classification not DB-persisted)
  - last_active_at: NULL (not tracked yet)
  - inbox_unread_count: OMITTED entirely (Phase 3-P surface not available)
  - crews.db absent: team_membership_argus returns empty/mode-null response
"""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING, Any

from artemis.errors import RejectError

if TYPE_CHECKING:
    from artemis.db import Database

_log = logging.getLogger(__name__)

_DEFAULT_ERRAND_DB_PATH = Path("~/.artemis/plugins/workforce/errands.db").expanduser()
_DEFAULT_WORKFORCE_DB_PATH = Path("~/.artemis/plugins/workforce/crews.db").expanduser()


# ---------------------------------------------------------------------------
# Role detection (agent_id + session metadata)
# ---------------------------------------------------------------------------

def _agent_role(
    agent_id: str,
    is_primary: int,
    session_role: str | None,
    errand_db: sqlite3.Connection | None,
    crews_db: sqlite3.Connection | None,
) -> str:
    """Return canonical role string for a session row."""
    if is_primary:
        return "primary"
    if session_role == "primary-aux":
        return "primary-aux"
    if errand_db is not None:
        try:
            row = errand_db.execute(
                "SELECT errand_id FROM errands"
                " WHERE errand_id = ? AND status = 'active' LIMIT 1",
                (agent_id,),
            ).fetchone()
            if row:
                return "errand"
        except Exception:
            pass
    if crews_db is not None:
        try:
            row = crews_db.execute(
                "SELECT crewmate_id FROM crewmates"
                " WHERE crewmate_id = ? AND status = 'active' LIMIT 1",
                (agent_id,),
            ).fetchone()
            if row:
                return "crewmate"
        except Exception:
            pass
    if agent_id.startswith("ceo-"):
        return "ceo"
    if agent_id.startswith("pm-"):
        return "pm"
    if agent_id.startswith("tl-"):
        return "tl"
    return "worker"


# ---------------------------------------------------------------------------
# Tree helpers
# ---------------------------------------------------------------------------

def _get_descendants(agent_id: str, children_map: dict[str, list[str]]) -> set[str]:
    """Return all descendant agent_ids via BFS.

    # NOTE: V4 task #21 will unify this BFS with Phase 2's HierarchyResolver
    # (argus/daemon/hierarchy_resolver.py:18) + ancestor_walk.resolve_relationship
    # (argus/permissions/ancestor_walk.py:147). Phase 7 BFS is tested + correct;
    # inlined here per gate-3 accept (refactor adds risk for zero runtime gain).
    """
    result: set[str] = set()
    queue = list(children_map.get(agent_id, []))
    while queue:
        child = queue.pop(0)
        if child in result:
            continue
        result.add(child)
        queue.extend(children_map.get(child, []))
    return result


# ---------------------------------------------------------------------------
# Visibility cascade
# ---------------------------------------------------------------------------

def _build_visible_set(
    caller_id: str,
    caller_role: str,
    all_agent_ids: set[str],
    parent_map: dict[str, str | None],
    children_map: dict[str, list[str]],
    session_roles: dict[str, str],
    crews_db: sqlite3.Connection | None,
) -> set[str]:
    """Return set of agent_ids visible to caller per Phase 7 visibility cascade."""

    if caller_role in ("primary", "ceo"):
        return set(all_agent_ids)

    if caller_role == "primary-aux":
        # Primary + own descendant tree only (NO PMs, NO peer primary-aux, NO cross-tree)
        visible: set[str] = {caller_id}
        visible |= _get_descendants(caller_id, children_map)
        for aid, role in session_roles.items():
            if role == "primary":
                visible.add(aid)
        return visible

    if caller_role == "pm":
        # Parent (primary) + peer PMs (same parent) + own descendant tree
        caller_parent = parent_map.get(caller_id)
        visible = {caller_id}
        visible |= _get_descendants(caller_id, children_map)
        if caller_parent:
            visible.add(caller_parent)
            for aid in all_agent_ids:
                if parent_map.get(aid) == caller_parent and session_roles.get(aid) == "pm":
                    visible.add(aid)
        return visible

    if caller_role == "tl":
        caller_parent = parent_map.get(caller_id)
        visible = {caller_id}
        visible |= _get_descendants(caller_id, children_map)
        if caller_parent:
            visible.add(caller_parent)
        for aid in all_agent_ids:
            if parent_map.get(aid) == caller_parent and session_roles.get(aid) == "tl":
                visible.add(aid)
        return visible

    if caller_role in ("worker", "errand"):
        # Parent ONLY (no sibling peers; one-shot)
        visible = {caller_id}
        parent = parent_map.get(caller_id)
        if parent:
            visible.add(parent)
        return visible

    if caller_role == "crewmate":
        visible = {caller_id}
        if crews_db is not None:
            try:
                crew_row = crews_db.execute(
                    "SELECT cm.crew_id, c.parent_id"
                    " FROM crewmates cm JOIN crews c ON cm.crew_id = c.crew_id"
                    " WHERE cm.crewmate_id = ? AND cm.status = 'active'"
                    " AND c.status = 'active' LIMIT 1",
                    (caller_id,),
                ).fetchone()
                if crew_row:
                    crew_id, lead_agent_id = crew_row
                    if lead_agent_id:
                        visible.add(lead_agent_id)
                    mates = crews_db.execute(
                        "SELECT crewmate_id FROM crewmates"
                        " WHERE crew_id = ? AND status = 'active'",
                        (crew_id,),
                    ).fetchall()
                    for (mate_id,) in mates:
                        visible.add(mate_id)
            except Exception:
                _log.warning(
                    "mcp_resources_phase7: crews_db query failed for crewmate %s", caller_id
                )
        return visible

    # Unknown: self only
    return {caller_id}


# ---------------------------------------------------------------------------
# session_state_argus
# ---------------------------------------------------------------------------

async def read_session_state_argus(
    db: "Database",
    caller_agent_id: str,
    *,
    errand_db_path: Path | None = None,
    workforce_db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return session_state_argus rows visible to caller_agent_id.

    Uses parameterized queries only — no string interpolation of caller values.
    Degrades gracefully: status/ctx_usage_percent/last_active_at → None if no
    persistent storage; inbox_unread_count omitted entirely.
    """
    rows = await db.fetch_all(
        """
        SELECT
            s.id        AS session_id,
            s.agent_id,
            s.created_at AS spawned_at,
            s.is_primary,
            s.role      AS session_role,
            cs.tmux_session_name AS name,
            cs.parent_agent_id,
            cs.argus_exemptions
        FROM sessions s
        LEFT JOIN claimed_sessions cs
            ON cs.claimed_by_agent_id = s.agent_id AND cs.status = 'active'
        WHERE s.status = 'active'
        """
    )

    _errand_path = errand_db_path if errand_db_path is not None else _DEFAULT_ERRAND_DB_PATH
    _workforce_path = (
        workforce_db_path if workforce_db_path is not None else _DEFAULT_WORKFORCE_DB_PATH
    )
    errand_db: sqlite3.Connection | None = None
    crews_db: sqlite3.Connection | None = None
    try:
        if _errand_path.exists():
            uri = f"file:{_errand_path}?mode=ro"
            errand_db = sqlite3.connect(uri, uri=True)
    except Exception:
        pass
    try:
        if _workforce_path.exists():
            uri = f"file:{_workforce_path}?mode=ro"
            crews_db = sqlite3.connect(uri, uri=True)
    except Exception:
        pass

    all_sessions: dict[str, dict[str, Any]] = {}
    parent_map: dict[str, str | None] = {}
    children_map: dict[str, list[str]] = {}
    session_roles: dict[str, str] = {}

    for row in rows:
        agent_id = str(row[1])
        is_primary = int(row[3] or 0)
        session_role = row[4]
        parent_agent_id = row[6]
        role = _agent_role(agent_id, is_primary, session_role, errand_db, crews_db)

        all_sessions[agent_id] = {
            "session_id": row[0],
            "agent_id": agent_id,
            "spawned_at": row[2],
            "is_primary": bool(is_primary),
            "name": row[5],
            "parent_agent_id": parent_agent_id,
            "argus_exemptions_raw": row[7],
            "_role": role,
        }
        parent_map[agent_id] = parent_agent_id
        session_roles[agent_id] = role
        if parent_agent_id:
            children_map.setdefault(str(parent_agent_id), []).append(agent_id)

    # Phase 7 argus_state namespace: role='phase7', scope_key=agent_id
    # Holds status / ctx_usage_percent written by future Phase 4/5 listeners.
    phase7_state: dict[str, dict[str, str]] = {}
    if all_sessions:
        placeholders = ",".join("?" * len(all_sessions))
        state_rows = await db.fetch_all(
            f"SELECT scope_key, state_key, state_value"
            f" FROM argus_state WHERE role = 'phase7' AND scope_key IN ({placeholders})",
            tuple(all_sessions.keys()),
        )
        for srow in state_rows:
            scope_key, state_key, state_value = str(srow[0]), str(srow[1]), srow[2]
            phase7_state.setdefault(scope_key, {})[state_key] = state_value

    caller_role = session_roles.get(caller_agent_id, "worker")
    visible = _build_visible_set(
        caller_id=caller_agent_id,
        caller_role=caller_role,
        all_agent_ids=set(all_sessions.keys()),
        parent_map=parent_map,
        children_map=children_map,
        session_roles=session_roles,
        crews_db=crews_db,
    )

    if errand_db:
        errand_db.close()
    if crews_db:
        crews_db.close()

    result: list[dict[str, Any]] = []
    for agent_id in sorted(visible):
        if agent_id not in all_sessions:
            # Visible set may reference parent not in active sessions (departed parent)
            continue
        data = all_sessions[agent_id]
        state = phase7_state.get(agent_id, {})

        exemptions_raw = data.get("argus_exemptions_raw")
        try:
            exemptions = json.loads(exemptions_raw) if exemptions_raw else []
        except (json.JSONDecodeError, TypeError):
            exemptions = []

        result.append({
            "agent_id": agent_id,
            "name": data.get("name") or agent_id,
            "role": data["_role"],
            "status": state.get("status"),
            "last_active_at": state.get("last_active_at"),
            "ctx_usage_percent": (
                float(state["ctx_usage_percent"])
                if "ctx_usage_percent" in state
                else None
            ),
            "parent_agent_id": data.get("parent_agent_id"),
            "spawned_at": data.get("spawned_at"),
            "argus_exemptions": exemptions,
            "is_primary": data.get("is_primary", False),
        })

    return result


# ---------------------------------------------------------------------------
# team_membership_argus
# ---------------------------------------------------------------------------

def _open_workforce_db(path: Path) -> sqlite3.Connection | None:
    if not path.exists():
        return None
    try:
        uri = f"file:{path}?mode=ro"
        return sqlite3.connect(uri, uri=True)
    except Exception:
        _log.debug("mcp_resources_phase7: cannot open crews.db at %s", path)
        return None


def read_team_membership_argus(
    caller_agent_id: str,
    *,
    workforce_db_path: Path | None = None,
) -> dict[str, Any]:
    """Return team_membership_argus response for caller.

    Mode selection:
      1A — caller leads ≥2 crews: rows = [{crew_id, crew_name, members:[{agent_id,name}]}]
      1B — caller leads exactly 1 crew: rows = [{agent_id, name, status}]
      2  — caller is a crewmate (not lead): rows = [{agent_id, name, role_in_crew}]
      null — no crew membership: rows = [], message explaining why

    crews.db absent → returns null-mode empty response.
    Uses parameterized queries only.
    """
    _path = workforce_db_path if workforce_db_path is not None else _DEFAULT_WORKFORCE_DB_PATH
    conn = _open_workforce_db(_path)
    if conn is None:
        return {
            "mode": None,
            "rows": [],
            "message": "workforce db unavailable; crew membership cannot be determined",
        }

    try:
        # Count crews led by caller
        led = conn.execute(
            "SELECT crew_id, name FROM crews"
            " WHERE parent_id = ? AND status = 'active'",
            (caller_agent_id,),
        ).fetchall()
        led_count = len(led)

        if led_count >= 2:
            return _mode_1a(conn, led)
        if led_count == 1:
            return _mode_1b(conn, led[0][0])

        # Check crewmate membership
        crew_row = conn.execute(
            "SELECT cm.crew_id FROM crewmates cm"
            " JOIN crews c ON cm.crew_id = c.crew_id"
            " WHERE cm.crewmate_id = ? AND cm.status = 'active' AND c.status = 'active'"
            " LIMIT 1",
            (caller_agent_id,),
        ).fetchone()
        if crew_row:
            return _mode_2(conn, crew_row[0])

        return {
            "mode": None,
            "rows": [],
            "message": f"no crew membership for {caller_agent_id}",
        }
    finally:
        conn.close()


def _mode_1a(conn: sqlite3.Connection, led_crews: list[Any]) -> dict[str, Any]:
    """Mode 1A: caller leads ≥2 crews — broad view with nested members."""
    rows: list[dict[str, Any]] = []
    for crew_id, crew_name in led_crews:
        members = conn.execute(
            "SELECT crewmate_id, name FROM crewmates"
            " WHERE crew_id = ? AND status = 'active'",
            (crew_id,),
        ).fetchall()
        rows.append({
            "crew_id": crew_id,
            "crew_name": crew_name,
            "members": [{"agent_id": m[0], "name": m[1]} for m in members],
        })
    return {"mode": "1A", "rows": rows}


def _mode_1b(conn: sqlite3.Connection, crew_id: str) -> dict[str, Any]:
    """Mode 1B: caller leads exactly 1 crew — flat crewmate list with status."""
    members = conn.execute(
        "SELECT crewmate_id, name, status FROM crewmates"
        " WHERE crew_id = ? AND status = 'active'",
        (crew_id,),
    ).fetchall()
    return {
        "mode": "1B",
        "rows": [{"agent_id": m[0], "name": m[1], "status": m[2]} for m in members],
    }


def _mode_2(
    conn: sqlite3.Connection,
    crew_id: str,
) -> dict[str, Any]:
    """Mode 2: caller is a crewmate — own crew with lead/member roles."""
    # Get crew lead
    lead_row = conn.execute(
        "SELECT parent_id FROM crews WHERE crew_id = ? AND status = 'active' LIMIT 1",
        (crew_id,),
    ).fetchone()
    lead_id = lead_row[0] if lead_row else None

    # Get all crewmates
    mates = conn.execute(
        "SELECT crewmate_id, name FROM crewmates"
        " WHERE crew_id = ? AND status = 'active'",
        (crew_id,),
    ).fetchall()

    rows: list[dict[str, Any]] = []
    crewmate_ids = {m[0] for m in mates}

    # Include lead if not already in crewmates table
    if lead_id and lead_id not in crewmate_ids:
        rows.append({"agent_id": lead_id, "name": lead_id, "role_in_crew": "lead"})

    for mate_id, mate_name in mates:
        role_in_crew = "lead" if mate_id == lead_id else "member"
        rows.append({"agent_id": mate_id, "name": mate_name, "role_in_crew": role_in_crew})

    return {"mode": "2", "rows": rows}


# ---------------------------------------------------------------------------
# artemis_crew_status (Phase 7 tool — Mode-1B for owned crew)
# ---------------------------------------------------------------------------

def artemis_crew_status(
    crew_name: str,
    caller_agent_id: str,
    *,
    workforce_db_path: Path | None = None,
) -> dict[str, Any]:
    """Return Mode-1B crew status for the named crew.

    Caller must own the crew (parent_id == caller_agent_id AND status='active').
    Raises RejectError(reason='crew_not_owned') if not owned or crew absent.
    """
    _path = workforce_db_path if workforce_db_path is not None else _DEFAULT_WORKFORCE_DB_PATH
    conn = _open_workforce_db(_path)
    if conn is None:
        raise RejectError(
            reason="crew_not_owned",
            human_message=f"Crew {crew_name!r} is not owned by caller",
            correction_hint=(
                "Only the crew lead may call artemis_crew_status; "
                "use team_membership_argus for visible-set view."
            ),
        )
    try:
        row = conn.execute(
            "SELECT crew_id FROM crews"
            " WHERE name = ? AND parent_id = ? AND status = 'active'",
            (crew_name, caller_agent_id),
        ).fetchone()
        if row is None:
            raise RejectError(
                reason="crew_not_owned",
                human_message=f"Crew {crew_name!r} is not owned by caller",
                correction_hint=(
                    "Only the crew lead may call artemis_crew_status; "
                    "use team_membership_argus for visible-set view."
                ),
            )
        return _mode_1b(conn, row[0])
    finally:
        conn.close()
