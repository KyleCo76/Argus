"""Hierarchy resolver for Fast-Path ACL ancestor walks.

Backed by claimed_sessions.parent_agent_id (Phase E migration
0005_parent_agent_id.sql; indexed via idx_claimed_sessions_parent).
"""
from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

_log = logging.getLogger(__name__)

_MAX_DEPTH = 10  # matches ancestor_walk.MAX_DEPTH; cycle-safety bound


class HierarchyResolver:
    """Sync ancestor-walk resolver backed by claimed_sessions.parent_agent_id.

    Role determined via agent_id prefix (Option A per §4: no role column in
    claimed_sessions at Phase E). Each instance accepts an optional db_path
    for testability; production path resolved via _resolve_argus_db_path().
    """

    def __init__(self, db_path: Path | None = None) -> None:
        self._db_path = db_path or _resolve_argus_db_path()

    def is_descendant(self, agent_id: str, ancestor_id: str) -> bool:
        """Return True iff agent_id is in the subtree rooted at ancestor_id.

        Walks claimed_sessions.parent_agent_id chain ascending from agent_id.
        Bounded by _MAX_DEPTH; cycle-safe via seen-set. Returns False on any
        DB error or missing DB (graceful degradation → deny).
        """
        if not self._db_path.exists():
            return False
        try:
            with sqlite3.connect(str(self._db_path)) as conn:
                current = agent_id
                seen: set[str] = {agent_id}
                for _ in range(_MAX_DEPTH):
                    row = conn.execute(
                        "SELECT parent_agent_id FROM claimed_sessions"
                        " WHERE claimed_by_agent_id = ? AND status = 'active'"
                        " LIMIT 1",
                        (current,),
                    ).fetchone()
                    if row is None or row[0] is None:
                        return False
                    parent = row[0]
                    if parent == ancestor_id:
                        return True
                    if parent in seen:
                        _log.warning(
                            "hierarchy_resolver: cycle at %s walking ancestors of %s",
                            parent,
                            agent_id,
                        )
                        return False
                    seen.add(parent)
                    current = parent
                _log.warning(
                    "hierarchy_resolver: reached _MAX_DEPTH=%d without root for %s",
                    _MAX_DEPTH,
                    agent_id,
                )
                return False
        except Exception:
            return False

    def is_sibling_pm(self, a: str, b: str) -> bool:
        """Return True iff both a and b are PMs and neither is ancestor of the other.

        Role determined via agent_id prefix (Option A; no role column in
        claimed_sessions). Symmetric; irreflexive.
        """
        if a == b:
            return False
        if not (a.startswith("pm-") and b.startswith("pm-")):
            return False
        # Neither must be ancestor of the other (symmetric check)
        return not self.is_descendant(b, a) and not self.is_descendant(a, b)


def _resolve_argus_db_path() -> Path:
    """Mirror server._resolve_db_path() without creating directories."""
    if env_dir := os.environ.get("ARTEMIS_DATA_DIR"):
        return Path(env_dir) / "artemis.db"
    if xdg := os.environ.get("XDG_DATA_HOME"):
        return Path(xdg) / "artemis" / "artemis.db"
    return Path.home() / ".local" / "share" / "artemis" / "artemis.db"
