"""Session yield + reclaim ("Take the Wheel") auth-split primitives.

yield_session(from_agent_id, to_agent_id, *, caller_context, audit_writer):
    Primary-auth path. Voluntary handoff — the CURRENT primary yields
    authority to another agent. Auth check: resolves caller_context
    ["caller_session_id"] → sessions.agent_id; compares against
    primary_lock.primary_agent_id. On match: atomically UPDATEs primary_lock
    + INSERTs session_yielded audit_log row in a single BEGIN IMMEDIATE
    transaction.

reclaim_session(by_agent_id, *, break_glass_token, verify_token, audit_writer):
    Break-glass-auth path. Forced recovery — an operator forcibly takes
    primary from a crashed/suspended primary. Delegates auth to
    Sub-TL-Primary-Lock's verify_break_glass_token (injected as verify_token).
    On verify success: atomically INSERT OR REPLACE primary_lock +
    INSERT session_reclaimed audit_log row in a single BEGIN IMMEDIATE
    transaction. break_glass_token_id (SQL row id) is recorded; token
    plaintext NEVER appears in any payload or log.

AUTH SPLIT STRUCTURALLY ENFORCED (CR-D item 11):
  - yield_session  → primary-auth ONLY (cannot use break-glass to yield)
  - reclaim_session → break-glass-auth ONLY (cannot use primary-auth to reclaim)

AUDIT ATOMICITY INVARIANT:
  primary_lock UPDATE/INSERT and audit_log INSERT are in the SAME BEGIN IMMEDIATE
  transaction. If the audit INSERT fails → ROLLBACK; primary_lock untouched.
  audit_writer parameter is accepted for interface symmetry with close/interrupt
  but the write is performed directly on the db connection inside the transaction
  to guarantee this invariant regardless of audit_writer backend.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Protocol

from argus._interfaces import CallerContext
from argus.db import get_db
from argus.lifecycle.close import AuditLogWriter

_log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Break-glass verifier callable Protocol
# ---------------------------------------------------------------------------


class BreakGlassVerifier(Protocol):
    """Callable Protocol matching break_glass.verify_break_glass_token.

    Sub-TL-Primary-Lock W2 delivers the concrete function; injected here
    to avoid a module-level import before break_glass.py is staged.
    Contract: (provided: str) -> bool; raises NEVER.
    """

    def __call__(self, provided: str) -> bool: ...


# ---------------------------------------------------------------------------
# Auth exceptions (auth split structurally enforced — no crossover)
# ---------------------------------------------------------------------------


class PrimaryAuthRequired(Exception):
    """Raised by yield_session when caller is not the current primary.

    yield_session uses primary-auth ONLY; never falls through to break-glass.
    """


class BreakGlassAuthRequired(Exception):
    """Raised by reclaim_session when break-glass token verification fails.

    reclaim_session uses break-glass-auth ONLY; never falls through to primary-auth.
    """


# ---------------------------------------------------------------------------
# Public result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class YieldResult:
    from_agent_id: str
    to_agent_id: str
    yield_ts: int


@dataclass(frozen=True)
class ReclaimResult:
    from_agent_id: str | None  # None if primary_lock was empty
    by_agent_id: str
    reclaim_ts: int
    break_glass_token_id: int  # which break_glass_tokens.id was verified


# ---------------------------------------------------------------------------
# SQL constants
# ---------------------------------------------------------------------------


_SQL_GET_SESSION_AGENT = "SELECT agent_id FROM sessions WHERE id = ? LIMIT 1"
_SQL_GET_PRIMARY_LOCK = "SELECT primary_agent_id FROM primary_lock WHERE id = 1"
_SQL_UPDATE_PRIMARY_LOCK = (
    "UPDATE primary_lock"
    " SET primary_agent_id = ?, claimed_at = ?, last_heartbeat = ?"
    " WHERE id = 1"
)
_SQL_INSERT_OR_REPLACE_LOCK = (
    "INSERT OR REPLACE INTO primary_lock"
    " (id, primary_agent_id, claimed_at, last_heartbeat)"
    " VALUES (1, ?, ?, ?)"
)
_SQL_GET_ACTIVE_TOKEN_ID = (
    "SELECT id FROM break_glass_tokens WHERE rotated_out_at IS NULL LIMIT 1"
)
_SQL_INSERT_AUDIT = (
    "INSERT INTO audit_log"
    " (ts, source, agent_id, plugin_id, event_type, details)"
    " VALUES (?, 'core', ?, NULL, ?, ?)"
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def yield_session(
    from_agent_id: str,
    to_agent_id: str,
    *,
    caller_context: CallerContext,
    audit_writer: AuditLogWriter,  # accepted for interface symmetry; write done inline
) -> YieldResult:
    """Primary-auth voluntary yield handoff.

    Resolves caller_context["caller_session_id"] → sessions.agent_id and
    compares against primary_lock.primary_agent_id inside a BEGIN IMMEDIATE
    transaction. On auth success: UPDATEs primary_lock + INSERTs
    session_yielded audit entry atomically.

    Raises PrimaryAuthRequired if caller is not the current primary, or if
    the caller session is unknown. Auth split is HARD: no break-glass
    fallback path exists in this function.
    """
    db = await get_db()

    # Resolve caller session → agent_id (read-only; safe outside transaction).
    session_row = await db.fetch_one(
        _SQL_GET_SESSION_AGENT, (caller_context["caller_session_id"],)
    )
    if session_row is None:
        raise PrimaryAuthRequired(
            f"yield_session: caller session"
            f" {caller_context['caller_session_id']!r} not found in registry"
        )
    caller_agent_id = str(session_row[0])

    yield_ts = int(time.time())

    # BEGIN IMMEDIATE: serializes writes; prevents concurrent yield/reclaim.
    await db.execute("BEGIN IMMEDIATE")
    try:
        lock_row = await db.fetch_one(_SQL_GET_PRIMARY_LOCK)
        if lock_row is None:
            raise PrimaryAuthRequired(
                "yield_session: primary_lock has no singleton row"
            )
        primary_agent_id = str(lock_row[0])

        if caller_agent_id != primary_agent_id:
            raise PrimaryAuthRequired(
                f"yield_session: caller {caller_agent_id!r} is not the current"
                f" primary {primary_agent_id!r}"
            )

        now = int(time.time())
        await db.execute(_SQL_UPDATE_PRIMARY_LOCK, (to_agent_id, now, now))
        await db.execute(
            _SQL_INSERT_AUDIT,
            (
                int(time.time() * 1000),
                from_agent_id,
                "session_yielded",
                json.dumps(
                    {
                        "agent_id": from_agent_id,
                        "to_agent_id": to_agent_id,
                        "yield_ts": yield_ts,
                    },
                    sort_keys=True,
                ),
            ),
        )
        await db.execute("COMMIT")
    except BaseException:
        try:
            await db.execute("ROLLBACK")
        except Exception:
            pass
        raise

    _log.info(
        "yield_session: primary transferred %r → %r at %d",
        from_agent_id,
        to_agent_id,
        yield_ts,
    )
    return YieldResult(
        from_agent_id=from_agent_id,
        to_agent_id=to_agent_id,
        yield_ts=yield_ts,
    )


async def reclaim_session(
    by_agent_id: str,
    *,
    break_glass_token: str,
    verify_token: BreakGlassVerifier,
    audit_writer: AuditLogWriter,  # accepted for interface symmetry; write done inline
) -> ReclaimResult:
    """Break-glass-auth forced reclaim ("Take the Wheel").

    Delegates auth to verify_token (Sub-TL-Primary-Lock's
    verify_break_glass_token injected by the caller). On True: atomically
    replaces primary_lock + INSERTs session_reclaimed audit entry.

    SECURITY INVARIANT: break_glass_token plaintext NEVER appears in audit
    log, any log message, or any return value. Only break_glass_token_id
    (the SQL row id of the verified token) is recorded.

    Raises BreakGlassAuthRequired on False verify result (no retry; constant-
    time comparison is verify_token's responsibility). Auth split is HARD:
    no primary-auth fallback path exists in this function.
    """
    if not verify_token(break_glass_token):
        raise BreakGlassAuthRequired(
            "reclaim_session: break-glass token verification failed"
        )

    db = await get_db()
    reclaim_ts = int(time.time())

    await db.execute("BEGIN IMMEDIATE")
    try:
        lock_row = await db.fetch_one(_SQL_GET_PRIMARY_LOCK)
        from_agent_id: str | None = str(lock_row[0]) if lock_row is not None else None

        token_row = await db.fetch_one(_SQL_GET_ACTIVE_TOKEN_ID)
        if token_row is None:
            raise RuntimeError(
                "reclaim_session: no active row in break_glass_tokens"
                " (partial-unique-index idx_break_glass_active should guarantee one)"
            )
        token_id: int = int(token_row[0])

        now = int(time.time())
        await db.execute(_SQL_INSERT_OR_REPLACE_LOCK, (by_agent_id, now, now))
        await db.execute(
            _SQL_INSERT_AUDIT,
            (
                int(time.time() * 1000),
                by_agent_id,
                "session_reclaimed",
                json.dumps(
                    {
                        "agent_id": from_agent_id,
                        "by_agent_id": by_agent_id,
                        "break_glass_token_id": token_id,
                        "reclaim_ts": reclaim_ts,
                    },
                    sort_keys=True,
                ),
            ),
        )
        await db.execute("COMMIT")
    except BaseException:
        try:
            await db.execute("ROLLBACK")
        except Exception:
            pass
        raise

    _log.info(
        "reclaim_session: primary reclaimed by %r (was %r, token_id=%d) at %d",
        by_agent_id,
        from_agent_id,
        token_id,
        reclaim_ts,
    )
    return ReclaimResult(
        from_agent_id=from_agent_id,
        by_agent_id=by_agent_id,
        reclaim_ts=reclaim_ts,
        break_glass_token_id=token_id,
    )
