"""Argus-side friendly-name → agent_id translation (V3 Phase 2 T1 §2).

Name-keyed addressing is Argus-only; Hermes routing stays canonical agent_id.
Schema lives in artemis.db. resolve_address() implements the full §2 addressing
model layered on top of the flat register/deregister/resolve primitives.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from typing import Annotated

from pydantic import StringConstraints

from artemis.errors import RejectError
from artemis.permissions.ancestor_walk import walk_ancestors

_log = logging.getLogger(__name__)

# §2.5 T5 canonical AgentId regex — cross-PR ID-shape contract.
# Other wave-1 workers IMPORT from here; do NOT re-declare elsewhere.
AgentId = Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9-]{0,62}[a-z0-9]$', strict=True)]

# Names that cannot be registered (reserved as addressing aliases).
_RESERVED_NAMES: frozenset[str] = frozenset({"self", "parent", "team-lead", "ceo"})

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
    """Bind name → agent_id. Returns error dict if name is reserved or already active."""
    name_lower = name.lower()
    if name_lower in _RESERVED_NAMES:
        return {
            "error": "reserved_name",
            "detail": f"'{name}' is a reserved alias and cannot be registered",
        }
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


# ---------------------------------------------------------------------------
# T1 §2 resolution model — session helpers (all sync, sqlite3-backed)
# ---------------------------------------------------------------------------


def _get_parent(sessions_conn: sqlite3.Connection, caller_id: str) -> str | None:
    row = sessions_conn.execute(
        "SELECT parent_agent_id FROM claimed_sessions"
        " WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1",
        (caller_id,),
    ).fetchone()
    return row[0] if row and row[0] else None


def _get_siblings(
    sessions_conn: sqlite3.Connection, caller_id: str, parent_id: str
) -> set[str]:
    rows = sessions_conn.execute(
        "SELECT claimed_by_agent_id FROM claimed_sessions"
        " WHERE parent_agent_id = ? AND status = 'active' AND claimed_by_agent_id != ?",
        (parent_id, caller_id),
    ).fetchall()
    return {r[0] for r in rows}


def _is_primary(sessions_conn: sqlite3.Connection, caller_id: str) -> bool:
    row = sessions_conn.execute(
        "SELECT 1 FROM sessions"
        " WHERE agent_id = ? AND is_primary = 1 AND status = 'active' LIMIT 1",
        (caller_id,),
    ).fetchone()
    return row is not None


def _get_primary_id(sessions_conn: sqlite3.Connection) -> str | None:
    row = sessions_conn.execute(
        "SELECT agent_id FROM sessions WHERE is_primary = 1 AND status = 'active' LIMIT 1",
    ).fetchone()
    return row[0] if row else None


def _walk_descendants(
    sessions_conn: sqlite3.Connection,
    caller_id: str,
    max_depth: int = 10,
) -> set[str]:
    """Return set of all active descendant agent_ids within max_depth hops."""
    result: set[str] = set()
    frontier = [caller_id]
    visited: set[str] = {caller_id}
    for _ in range(max_depth):
        if not frontier:
            break
        placeholders = ",".join("?" * len(frontier))
        rows = sessions_conn.execute(
            f"SELECT claimed_by_agent_id FROM claimed_sessions"
            f" WHERE parent_agent_id IN ({placeholders}) AND status = 'active'",
            frontier,
        ).fetchall()
        next_frontier: list[str] = []
        for row in rows:
            child = row[0]
            if child not in visited:
                visited.add(child)
                result.add(child)
                next_frontier.append(child)
        frontier = next_frontier
    return result


def _get_ancestors(sessions_conn: sqlite3.Connection, caller_id: str) -> set[str]:
    def _lookup(agent_id: str) -> str | None:
        row = sessions_conn.execute(
            "SELECT parent_agent_id FROM claimed_sessions"
            " WHERE claimed_by_agent_id = ? AND status = 'active' LIMIT 1",
            (agent_id,),
        ).fetchone()
        return row[0] if row and row[0] else None

    return set(walk_ancestors(_lookup, caller_id))


def _is_primary_aux(sessions_conn: sqlite3.Connection, caller_id: str) -> bool:
    """Return True if caller_id has role='primary-aux' (includes non-Hermes-wrapped sessions)."""
    row = sessions_conn.execute(
        "SELECT 1 FROM sessions"
        " WHERE agent_id = ? AND role = 'primary-aux' AND status = 'active' LIMIT 1",
        (caller_id,),
    ).fetchone()
    return row is not None


# ---------------------------------------------------------------------------
# T1 §2 core resolution
# ---------------------------------------------------------------------------


def resolve_address(
    hermes_conn: sqlite3.Connection,
    sessions_conn: sqlite3.Connection,
    wf_conn: sqlite3.Connection | None,
    caller_id: str,
    address: str,
) -> str | dict:
    """Resolve a #-prefixed address to a canonical agent_id.

    Returns:
        str — the resolved agent_id.
        dict — informational response for #ceo gap-window
                ({"informational": "primary not registered, relaunch in progress"}).

    Raises:
        RejectError — for all rejection conditions with the exact reason codes
                      specified in T1 §2.
    """
    if not address.startswith("#"):
        raise RejectError(
            reason="invalid_address_format",
            human_message="address must start with #",
            correction_hint="use #name or #team/member format",
        )

    addr = address[1:]

    # #self always allowed — no scope gate needed.
    if addr == "self":
        return caller_id

    # Resolve all other addresses; may raise RejectError.
    resolved = _resolve_non_self(hermes_conn, sessions_conn, wf_conn, caller_id, addr)

    # Informational dict (#ceo gap-window): skip scope gate.
    if isinstance(resolved, dict):
        return resolved

    # Primary-aux comms scoping gate (Track D D2).
    # primary-aux may communicate ONLY with the primary and own descendants.
    # Non-Hermes-wrapped sessions (e.g. SysAdmin) follow the same rule.
    if _is_primary_aux(sessions_conn, caller_id):
        primary_id = _get_primary_id(sessions_conn)
        if resolved != primary_id:
            descendants = _walk_descendants(sessions_conn, caller_id)
            if resolved not in descendants:
                raise RejectError(
                    reason="primary_aux_comms_denied",
                    human_message=(
                        "primary-aux may communicate only with the primary"
                        " and own descendants"
                    ),
                    correction_hint=(
                        "use #ceo to reach the primary, or address own descendants"
                    ),
                )

    return resolved


def _resolve_non_self(
    hermes_conn: sqlite3.Connection,
    sessions_conn: sqlite3.Connection,
    wf_conn: sqlite3.Connection | None,
    caller_id: str,
    addr: str,
) -> str | dict:
    """Resolution logic for all non-self addresses. Called by resolve_address."""
    # ── Reserved aliases ──────────────────────────────────────────────────
    if addr == "parent":
        parent = _get_parent(sessions_conn, caller_id)
        if parent is None:
            raise RejectError(
                reason="no_parent",
                human_message="caller has no registered parent session",
                correction_hint="only non-root sessions have a #parent",
            )
        return parent

    if addr == "team-lead":
        if wf_conn is None:
            raise RejectError(
                reason="not_a_crewmate",
                human_message="#team-lead unavailable: workforce DB not connected",
                correction_hint="ensure the workforce plugin is running",
            )
        # lazy import: avoids circular-load risk (workforce_name_accessor → hermes_name_resolver)
        from artemis.plugin.workforce_name_accessor import get_caller_crew

        caller_crew = get_caller_crew(wf_conn, caller_id)
        if caller_crew is None:
            raise RejectError(
                reason="not_a_crewmate",
                human_message="#team-lead unavailable: caller is not a crewmate",
                correction_hint="use #parent or a direct name instead",
            )
        _, crew_parent_id = caller_crew
        return crew_parent_id

    if addr == "ceo":
        is_caller_primary = _is_primary(sessions_conn, caller_id)
        if not is_caller_primary and wf_conn is not None:
            from artemis.plugin.workforce_name_accessor import get_caller_crew

            if get_caller_crew(wf_conn, caller_id) is not None:
                raise RejectError(
                    reason="crewmate_outside_own_team",
                    human_message="#ceo is not available to crewmate callers",
                    correction_hint="use #team-lead or #parent instead",
                )
        primary_id = _get_primary_id(sessions_conn)
        if primary_id is None:
            return {"informational": "primary not registered, relaunch in progress"}
        return primary_id

    # ── #team/member form ────────────────────────────────────────────────
    if "/" in addr:
        team_name, member_name = addr.split("/", 1)
        return _resolve_team_member(
            sessions_conn, wf_conn, caller_id, team_name, member_name
        )

    # ── Bare #name form ──────────────────────────────────────────────────
    return _resolve_bare_name(hermes_conn, sessions_conn, wf_conn, caller_id, addr)


def _resolve_bare_name(
    hermes_conn: sqlite3.Connection,
    sessions_conn: sqlite3.Connection,
    wf_conn: sqlite3.Connection | None,
    caller_id: str,
    name: str,
) -> str:
    from artemis.plugin.workforce_name_accessor import (
        find_caller_crewmates_by_name,
        find_crewmate_in_crew,
        get_caller_crew,
    )

    is_caller_primary = _is_primary(sessions_conn, caller_id)

    # Crewmate-caller restriction: bare #name resolves ONLY within own crew.
    caller_crew = get_caller_crew(wf_conn, caller_id) if wf_conn else None
    if caller_crew is not None and not is_caller_primary:
        crew_id, _ = caller_crew
        crewmate_id = find_crewmate_in_crew(wf_conn, crew_id, name)  # type: ignore[arg-type]
        if crewmate_id:
            return crewmate_id
        raise RejectError(
            reason="name_not_found",
            human_message=f"name '{name}' not found in caller's crew",
            correction_hint="use #team/member or an explicit target",
        )

    # Non-crewmate (or primary) cascade:

    # Step 1 — sibling sessions (same parent_agent_id)
    resolved_id = resolve_name(hermes_conn, name)
    if resolved_id is not None:
        caller_parent = _get_parent(sessions_conn, caller_id)
        if caller_parent is not None:
            if resolved_id in _get_siblings(sessions_conn, caller_id, caller_parent):
                return resolved_id

    # Step 2 — descendant tree (depth-bounded)
    if resolved_id is not None:
        if resolved_id in _walk_descendants(sessions_conn, caller_id):
            return resolved_id

    # Step 3 — caller's own crewmates (workforce)
    if wf_conn is not None:
        candidates = find_caller_crewmates_by_name(wf_conn, caller_id, name)
        if len(candidates) > 1:
            raise RejectError(
                reason="bare_name_ambiguous",
                human_message=f"name '{name}' matches multiple crewmates: {candidates}",
                correction_hint="use #team/member to specify which crew member",
            )
        if len(candidates) == 1:
            return candidates[0]

    # Step 4 — not found
    raise RejectError(
        reason="name_not_found",
        human_message=f"name '{name}' not found among siblings, descendants, or own crewmates",
        correction_hint="use #team/member or an explicit target",
    )


def _resolve_team_member(
    sessions_conn: sqlite3.Connection,
    wf_conn: sqlite3.Connection | None,
    caller_id: str,
    team_name: str,
    member_name: str,
) -> str:
    from artemis.plugin.workforce_name_accessor import (
        find_crew_by_name,
        find_crewmate_in_crew,
        get_caller_crew,
    )

    is_caller_primary = _is_primary(sessions_conn, caller_id)

    # Crewmate-caller restriction: #team/member rejected outright.
    if not is_caller_primary and wf_conn is not None:
        if get_caller_crew(wf_conn, caller_id) is not None:
            raise RejectError(
                reason="crewmate_outside_own_team",
                human_message="crewmate callers cannot use #team/member addressing",
                correction_hint="use #team-lead or #parent to reach outside your crew",
            )

    if wf_conn is None:
        raise RejectError(
            reason="name_not_found",
            human_message=f"crew '{team_name}' not found (workforce DB not connected)",
            correction_hint="ensure the workforce plugin is running",
        )

    crew = find_crew_by_name(wf_conn, team_name)
    if crew is None:
        raise RejectError(
            reason="name_not_found",
            human_message=f"crew '{team_name}' not found",
            correction_hint="check the crew name or use an existing crew",
        )

    crew_id, crew_parent_id = crew

    if not is_caller_primary:
        # Allowed if crew is caller-owned or descendant-owned.
        if crew_parent_id != caller_id:
            descendants = _walk_descendants(sessions_conn, caller_id)
            if crew_parent_id not in descendants:
                ancestors = _get_ancestors(sessions_conn, caller_id)
                if crew_parent_id in ancestors:
                    raise RejectError(
                        reason="ancestor_crew_unreachable",
                        human_message=(
                            f"crew '{team_name}' is owned by an ancestor session"
                        ),
                        correction_hint="use a crew owned by yourself or your descendants",
                    )
                raise RejectError(
                    reason="peer_crew_unreachable",
                    human_message=(
                        f"crew '{team_name}' is owned by a peer or unrelated session"
                    ),
                    correction_hint="use a crew owned by yourself or your descendants",
                )

    member_id = find_crewmate_in_crew(wf_conn, crew_id, member_name)
    if member_id is None:
        raise RejectError(
            reason="name_not_found",
            human_message=f"member '{member_name}' not found in crew '{team_name}'",
            correction_hint="check the member name or list crew members",
        )

    return member_id
