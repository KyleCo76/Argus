"""Claimed-session model for Argus Phase B.

A "claim" is Argus's assertion of governance over a named tmux session. Once
claimed, every pane in that tmux session is observable by State-Observer +
eligible for hook injection by Hook-Injector. Unclaimed sessions are opaque
to Argus.

Three claim sources (per plan §B line 268):
1. Root claim at CEO launch — claim_type='root'; CEO's tmux session +
   descendants. Only one 'root' row expected per Argus runtime.
2. Auto-claim on Argus-spawned sessions — claim_type='auto'; Workforce
   (Phase H, v1.5) triggers this when spawning errand panes. API supports
   it; caller-triggering is Phase H's concern.
3. Manual via artemis-ctl claim-session — claim_type='manual'; operator
   ad-hoc claims.

INVIOLABLE: Vanished sessions are NEVER auto-reclaimed by name.
A session marked `status='vanished'` (by State-Observer on ps -t death
detection) blocks new claims to the same name unless force_vanished_override
is True (CLI exposes --force). This protects against impostor sessions
silently reusing a trusted name.
"""

from __future__ import annotations

import asyncio
import subprocess
from dataclasses import dataclass
from typing import Literal

import aiosqlite

from artemis._interfaces import Database

ClaimType = Literal["root", "auto", "manual"]
ClaimStatus = Literal["active", "released", "vanished"]


@dataclass(frozen=True)
class ClaimRecord:
    """Immutable snapshot of a claim row. Returned by ClaimManager queries."""

    tmux_session_name: str
    claim_type: ClaimType
    claimed_at: int
    released_at: int | None
    claimed_by_agent_id: str
    status: ClaimStatus


class ClaimManagerError(Exception):
    """Base class for claim-manager errors. Specific subclasses below."""


class SessionVanishedError(ClaimManagerError):
    """Raised when claim() targets a session whose previous status='vanished'
    and force_vanished_override=False. Operator must pass --force to override.
    """


class SessionNotFoundError(ClaimManagerError):
    """Raised when claim(verify_tmux_exists=True) finds no such tmux session
    via `tmux has-session -t <name>`."""


class NoActiveClaimError(ClaimManagerError):
    """Raised when release() targets a session with no active claim."""


_SQL_GET_BY_NAME = (
    "SELECT tmux_session_name, claim_type, claimed_at, released_at, "
    "claimed_by_agent_id, status FROM claimed_sessions WHERE tmux_session_name = ?"
)
_SQL_INSERT_CLAIM = (
    "INSERT INTO claimed_sessions "
    "(tmux_session_name, claim_type, claimed_at, released_at, claimed_by_agent_id, status) "
    "VALUES (?, ?, ?, NULL, ?, 'active')"
)
_SQL_UPDATE_REACTIVATE = (
    "UPDATE claimed_sessions SET status = 'active', claim_type = ?, claimed_at = ?, "
    "released_at = NULL, claimed_by_agent_id = ? WHERE tmux_session_name = ?"
)
_SQL_UPDATE_RELEASE = (
    "UPDATE claimed_sessions SET status = 'released', released_at = ? "
    "WHERE tmux_session_name = ?"
)
_SQL_UPDATE_VANISH = (
    "UPDATE claimed_sessions SET status = 'vanished', released_at = ? "
    "WHERE tmux_session_name = ?"
)
_SQL_IS_CLAIMED = (
    "SELECT 1 FROM claimed_sessions WHERE tmux_session_name = ? AND status = 'active'"
)
_SQL_LIST_ACTIVE = (
    "SELECT tmux_session_name, claim_type, claimed_at, released_at, "
    "claimed_by_agent_id, status FROM claimed_sessions WHERE status = 'active'"
)


def _tmux_has_session(name: str) -> bool:
    """Return True if `tmux has-session -t <name>` exits 0."""
    result = subprocess.run(
        ["tmux", "has-session", "-t", name],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def _now_epoch() -> int:
    """Wall-clock epoch seconds (used for timestamps stored in INTEGER cols).
    Mockable in CI; production uses time.time()."""
    import time

    return int(time.time())


def _row_to_record(row: aiosqlite.Row) -> ClaimRecord:
    return ClaimRecord(
        tmux_session_name=row[0],
        claim_type=row[1],
        claimed_at=row[2],
        released_at=row[3],
        claimed_by_agent_id=row[4],
        status=row[5],
    )


class ClaimManager:
    """Async wrapper over `claimed_sessions` table. Constructor takes a
    Database (Protocol from artemis._interfaces) — no internal connection
    management; consumers inject the singleton from `artemis.db.get_db()`.

    Idempotency: claim() on an already-active claim is a no-op (returns
    existing record); release() on an already-released claim is a no-op
    (returns existing record).
    """

    def __init__(self, db: Database) -> None:
        self._db = db

    async def claim(
        self,
        tmux_session_name: str,
        *,
        claim_type: ClaimType,
        claimed_by_agent_id: str,
        verify_tmux_exists: bool = True,
        force_vanished_override: bool = False,
    ) -> ClaimRecord:
        """Claim a tmux session.

        Behavior matrix on existing row:
          status='active'   → idempotent no-op; return existing record
          status='released' → re-activate (UPDATE status='active' + new claimed_at)
          status='vanished' → SessionVanishedError unless force_vanished_override

        verify_tmux_exists=True (default) requires the tmux session to exist
        via `tmux has-session -t`. Auto-claim path (Workforce, Phase H) can
        pass False to claim a session it just created.
        """
        if verify_tmux_exists:
            exists = await asyncio.to_thread(_tmux_has_session, tmux_session_name)
            if not exists:
                raise SessionNotFoundError(
                    f"tmux session {tmux_session_name!r} does not exist"
                )

        async with self._db.transaction():
            row = await self._db.fetch_one(_SQL_GET_BY_NAME, (tmux_session_name,))

            if row is not None:
                status: str = row[5]
                if status == "active":
                    return _row_to_record(row)
                if status == "vanished" and not force_vanished_override:
                    raise SessionVanishedError(
                        f"session {tmux_session_name!r} previously vanished; "
                        "pass --force to override"
                    )
                now = _now_epoch()
                await self._db.execute(
                    _SQL_UPDATE_REACTIVATE,
                    (claim_type, now, claimed_by_agent_id, tmux_session_name),
                )
            else:
                now = _now_epoch()
                await self._db.execute(
                    _SQL_INSERT_CLAIM,
                    (tmux_session_name, claim_type, now, claimed_by_agent_id),
                )

            updated = await self._db.fetch_one(_SQL_GET_BY_NAME, (tmux_session_name,))
            if updated is None:
                raise ClaimManagerError("unexpected: row missing after write")
            return _row_to_record(updated)

    async def release(self, tmux_session_name: str) -> ClaimRecord:
        """Release an active claim. Idempotent: re-releasing an already-released
        claim returns the existing record (does NOT raise). Sets
        released_at = now + status='released'.

        Raises NoActiveClaimError if no row exists at all for this name."""
        row = await self._db.fetch_one(_SQL_GET_BY_NAME, (tmux_session_name,))
        if row is None:
            raise NoActiveClaimError(
                f"no claim exists for session {tmux_session_name!r}"
            )
        status: str = row[5]
        if status != "active":
            return _row_to_record(row)
        now = _now_epoch()
        await self._db.execute(_SQL_UPDATE_RELEASE, (now, tmux_session_name))
        updated = await self._db.fetch_one(_SQL_GET_BY_NAME, (tmux_session_name,))
        if updated is None:
            raise ClaimManagerError("unexpected: row missing after release")
        return _row_to_record(updated)

    async def is_claimed(self, tmux_session_name: str) -> bool:
        """True if an active claim exists. Cheap predicate; used by
        Hook-Injector + State-Observer + Drift-Detector to filter sessions."""
        row = await self._db.fetch_one(_SQL_IS_CLAIMED, (tmux_session_name,))
        return row is not None

    async def get_claim(self, tmux_session_name: str) -> ClaimRecord | None:
        """Most recent record for the session, or None if never claimed."""
        row = await self._db.fetch_one(_SQL_GET_BY_NAME, (tmux_session_name,))
        return _row_to_record(row) if row is not None else None

    async def list_active(self) -> list[ClaimRecord]:
        """All currently-active claims. Used by State-Observer's
        daemon-restart reconciliation walk."""
        rows = await self._db.fetch_all(_SQL_LIST_ACTIVE)
        return [_row_to_record(r) for r in rows]

    async def mark_vanished(self, tmux_session_name: str) -> ClaimRecord | None:
        """Called by State-Observer when `ps -t` detects session death.
        UPDATE status='vanished' + released_at=now. Returns updated record,
        or None if no active claim existed (idempotent on already-vanished
        or never-claimed)."""
        row = await self._db.fetch_one(_SQL_GET_BY_NAME, (tmux_session_name,))
        if row is None or row[5] != "active":
            return None
        now = _now_epoch()
        await self._db.execute(_SQL_UPDATE_VANISH, (now, tmux_session_name))
        updated = await self._db.fetch_one(_SQL_GET_BY_NAME, (tmux_session_name,))
        if updated is None:
            raise ClaimManagerError("unexpected: row missing after mark_vanished")
        return _row_to_record(updated)
