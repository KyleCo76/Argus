"""artemis.lifecycle.primary_bootstrap — primary designation via single-use bootstrap token.

Phase 2 Track D. Builds on sessions.is_primary/primary_designated_at (0011) and
primary_bootstrap_tokens (0016).

Reconciliation with primary_lock:
  primary_lock  = runtime heartbeat mechanism (TTL=30s, liveness check).
                  Answers: "Is there an active primary process right now?"
  primary_bootstrap = persistent designation mechanism.
                  Answers: "Which session has the permanent primary role?"
  These are ORTHOGONAL. This module only touches sessions.is_primary and
  primary_bootstrap_tokens. primary_lock is untouched; Phases 4/8 wire them.

Bootstrap token contract:
  - Single-use: consumed_at IS NULL = available, non-NULL = used.
  - 60s TTL: expires_at = created_at + BOOTSTRAP_TOKEN_TTL_SEC.
  - SHA-256 constant-time compare (hmac.compare_digest).
  - Only minted when no live primary exists (or force=True).
  - Token bytes are best-effort zeroized after use.

Respawn-of-was-primary:
  If a session's row already has is_primary=1 (persisted from prior designation),
  claim_designation() without a token auto-restores — no new token required.
"""

from __future__ import annotations

import ctypes
import hashlib
import hmac
import json
import logging
import secrets
import time

from artemis.db import get_db
from artemis.errors import RejectError

_log = logging.getLogger(__name__)

BOOTSTRAP_TOKEN_TTL_SEC: int = 60
BOOTSTRAP_TOKEN_BYTES: int = 32


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _best_effort_zeroize(buf: bytes) -> None:
    """Attempt to zeroize buf via ctypes.memset (defense-in-depth only)."""
    try:
        size = len(buf)
        addr = ctypes.cast(ctypes.c_char_p(buf), ctypes.c_void_p).value
        if addr is not None:
            ctypes.memset(addr, 0, size)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Token minting
# ---------------------------------------------------------------------------


async def mint_bootstrap_token(
    by_agent_id: str,
    force: bool = False,
) -> tuple[str, int]:
    """Mint a single-use primary bootstrap token with 60s TTL.

    Raises RejectError(primary_already_registered) if a live primary exists
    and force=False. Returns (token_hex, expires_at).

    Token bytes are best-effort zeroized before returning token_hex.
    """
    db = await get_db()
    now = int(time.time())
    token_bytes: bytes = b""  # initialized here so finally-block zeroize is always safe

    await db.execute("BEGIN IMMEDIATE")
    try:
        live_row = await db.fetch_one(
            "SELECT agent_id FROM sessions WHERE is_primary=1 AND status='active' LIMIT 1"
        )
        if live_row is not None and not force:
            await db.execute("COMMIT")
            raise RejectError(
                reason="primary_already_registered",
                human_message=f"primary session {str(live_row[0])!r} is already active",
                correction_hint="pass force=True (--force) to mint despite a live primary",
            )

        token_bytes = secrets.token_bytes(BOOTSTRAP_TOKEN_BYTES)
        token_hex = token_bytes.hex()
        sha256_hash = hashlib.sha256(token_bytes).hexdigest()
        expires_at = now + BOOTSTRAP_TOKEN_TTL_SEC

        await db.execute(
            "INSERT INTO primary_bootstrap_tokens"
            " (sha256_hash, created_at, expires_at, consumed_at, consumed_by)"
            " VALUES (?, ?, ?, NULL, NULL)",
            (sha256_hash, now, expires_at),
        )
        await db.execute(
            "INSERT INTO audit_log"
            " (ts, source, agent_id, plugin_id, event_type, details)"
            " VALUES (?, 'core', ?, NULL, 'primary_bootstrap_token_minted', ?)",
            (
                now,
                by_agent_id,
                json.dumps(
                    {
                        "by": by_agent_id,
                        "expires_at": expires_at,
                        "force": force,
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
    finally:
        _best_effort_zeroize(token_bytes)

    _log.info(
        "mint_bootstrap_token: minted (by=%r, expires_at=%d, force=%s)",
        by_agent_id,
        expires_at,
        force,
    )
    return (token_hex, expires_at)


# ---------------------------------------------------------------------------
# Designation claim
# ---------------------------------------------------------------------------


async def claim_designation(
    session_id: str,
    token_hex: str | None = None,
    force: bool = False,
) -> tuple[bool, str]:
    """Claim primary designation for session_id.

    Paths:
    1. token_hex provided + no live primary → designate (happy path).
    2. token_hex provided + live primary + force=True → force-replace + designate.
    3. token_hex provided + live primary + force=False → RejectError(primary_already_registered).
    4. No token + session already has is_primary=1 → auto-restore (respawn-of-was-primary).
    5. No token + no existing designation → RejectError(requires_bootstrap_token).

    Returns (True, reason) on success; raises RejectError on all failure modes.
    """
    db = await get_db()
    now = int(time.time())

    await db.execute("BEGIN IMMEDIATE")
    try:
        # Current live primary (active sessions only)
        live_row = await db.fetch_one(
            "SELECT agent_id FROM sessions WHERE is_primary=1 AND status='active' LIMIT 1"
        )
        current_primary_id: str | None = str(live_row[0]) if live_row is not None else None

        # ── Path 4/5: no token ────────────────────────────────────────────
        if token_hex is None:
            # Check if this session was previously designated (any status — persists through crash)
            own_row = await db.fetch_one(
                "SELECT is_primary FROM sessions WHERE agent_id=? LIMIT 1",
                (session_id,),
            )
            if own_row is not None and int(own_row[0]) == 1:
                # Path 4: auto-restore
                await db.execute(
                    "UPDATE sessions SET primary_designated_at=? WHERE agent_id=?",
                    (now, session_id),
                )
                await db.execute(
                    "INSERT INTO audit_log"
                    " (ts, source, agent_id, plugin_id, event_type, details)"
                    " VALUES (?, 'core', ?, NULL, 'primary_designation_restored', ?)",
                    (
                        now,
                        session_id,
                        json.dumps({"session_id": session_id}, sort_keys=True),
                    ),
                )
                await db.execute("COMMIT")
                _log.info("claim_designation: %r auto-restored (respawn)", session_id)
                return (True, "designation_restored")

            # Path 5: no token AND no existing designation
            await db.execute("COMMIT")
            raise RejectError(
                reason="requires_bootstrap_token",
                human_message=(
                    f"session {session_id!r} is not a prior primary;"
                    " a bootstrap token is required for initial designation"
                ),
                correction_hint="mint a bootstrap token with mint-bootstrap-token",
            )

        # ── Token validation ──────────────────────────────────────────────
        token_row = await db.fetch_one(
            "SELECT id, sha256_hash, expires_at"
            " FROM primary_bootstrap_tokens"
            " WHERE consumed_at IS NULL ORDER BY id DESC LIMIT 1",
        )
        if token_row is None:
            await db.execute("COMMIT")
            raise RejectError(
                reason="invalid_bootstrap_token",
                human_message="no unconsumed bootstrap token found",
                correction_hint="mint a new bootstrap token first",
            )

        token_id = int(token_row[0])
        stored_hash = str(token_row[1])
        expires_at = int(token_row[2])

        # TTL check
        if now > expires_at:
            await db.execute("COMMIT")
            raise RejectError(
                reason="bootstrap_token_expired",
                human_message=(
                    f"bootstrap token expired at {expires_at} (now={now},"
                    f" delta={now - expires_at}s)"
                ),
                correction_hint="mint a new bootstrap token (60s TTL)",
            )

        # Constant-time hash comparison
        try:
            token_bytes = bytes.fromhex(token_hex)
        except ValueError:
            await db.execute("COMMIT")
            raise RejectError(
                reason="invalid_bootstrap_token",
                human_message="token_hex is not valid hexadecimal",
                correction_hint="provide the token hex as printed by mint-bootstrap-token",
            )
        computed_hash = hashlib.sha256(token_bytes).hexdigest()
        _best_effort_zeroize(token_bytes)

        if not hmac.compare_digest(stored_hash, computed_hash):
            await db.execute("COMMIT")
            raise RejectError(
                reason="invalid_bootstrap_token",
                human_message="bootstrap token does not match the stored hash",
                correction_hint="provide the correct token printed by mint-bootstrap-token",
            )

        # ── Live primary check ────────────────────────────────────────────
        if current_primary_id is not None and current_primary_id != session_id:
            if not force:
                await db.execute("COMMIT")
                raise RejectError(
                    reason="primary_already_registered",
                    human_message=(
                        f"primary session {current_primary_id!r} is already active;"
                        " use force=True to replace"
                    ),
                    correction_hint="pass --force-replace to override the existing primary",
                )
            # Force-replace: clear existing primary designation
            await db.execute(
                "UPDATE sessions SET is_primary=0, primary_designated_at=NULL"
                " WHERE agent_id=? AND is_primary=1",
                (current_primary_id,),
            )
            await db.execute(
                "INSERT INTO audit_log"
                " (ts, source, agent_id, plugin_id, event_type, details)"
                " VALUES (?, 'core', ?, NULL, 'primary_designation_force_replaced', ?)",
                (
                    now,
                    current_primary_id,
                    json.dumps(
                        {
                            "replaced_session_id": current_primary_id,
                            "replaced_by": session_id,
                        },
                        sort_keys=True,
                    ),
                ),
            )
            _log.warning(
                "claim_designation: force-replace %r by %r",
                current_primary_id,
                session_id,
            )

        # Consume token (single-use)
        await db.execute(
            "UPDATE primary_bootstrap_tokens"
            " SET consumed_at=?, consumed_by=? WHERE id=?",
            (now, session_id, token_id),
        )

        # Designate session as primary
        await db.execute(
            "UPDATE sessions SET is_primary=1, primary_designated_at=? WHERE agent_id=?",
            (now, session_id),
        )
        await db.execute(
            "INSERT INTO audit_log"
            " (ts, source, agent_id, plugin_id, event_type, details)"
            " VALUES (?, 'core', ?, NULL, 'primary_designation_claimed', ?)",
            (
                now,
                session_id,
                json.dumps(
                    {
                        "session_id": session_id,
                        "token_id": token_id,
                        "force": force,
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
        "claim_designation: %r claimed (force=%s)", session_id, force
    )
    return (True, "designation_claimed")


# ---------------------------------------------------------------------------
# Query + release
# ---------------------------------------------------------------------------


async def get_designated_primary() -> dict | None:
    """Return the current designated primary session or None.

    Returns {agent_id, primary_designated_at, status} for the session with
    is_primary=1. Does NOT filter by status (designation persists through crashes).
    """
    db = await get_db()
    row = await db.fetch_one(
        "SELECT agent_id, primary_designated_at, status"
        " FROM sessions WHERE is_primary=1 LIMIT 1"
    )
    if row is None:
        return None
    return {
        "agent_id": str(row[0]),
        "primary_designated_at": int(row[1]) if row[1] is not None else None,
        "status": str(row[2]),
    }


async def release_designation(by_agent_id: str) -> tuple[bool, str]:
    """Release primary designation unconditionally (operator action).

    Clears is_primary=1 + primary_designated_at for the current primary session.
    Returns (True, "designation_released") or (False, "no_primary").
    """
    db = await get_db()
    now = int(time.time())

    async with db.transaction():
        row = await db.fetch_one(
            "SELECT agent_id FROM sessions WHERE is_primary=1 LIMIT 1"
        )
        if row is None:
            return (False, "no_primary")

        old_id = str(row[0])
        await db.execute(
            "UPDATE sessions SET is_primary=0, primary_designated_at=NULL WHERE agent_id=?",
            (old_id,),
        )
        await db.execute(
            "INSERT INTO audit_log"
            " (ts, source, agent_id, plugin_id, event_type, details)"
            " VALUES (?, 'core', ?, NULL, 'primary_designation_released', ?)",
            (
                now,
                by_agent_id,
                json.dumps(
                    {"released_session_id": old_id, "by": by_agent_id},
                    sort_keys=True,
                ),
            ),
        )

    _log.info("release_designation: %r released by %r", old_id, by_agent_id)
    return (True, "designation_released")


# ---------------------------------------------------------------------------
# Primary-aux designation (D2)
# ---------------------------------------------------------------------------


async def set_primary_aux(
    session_id: str,
    by_agent_id: str,
) -> tuple[bool, str]:
    """Designate session_id as primary-aux. Only the primary may call this.

    Sets sessions.role = 'primary-aux'. The primary-aux may spawn its own
    workers/crews/crewmates but NOT PMs/TLs/sub-TLs (enforced by
    primary_aux_depth_rule in rules.py). Comms scoping (primary + own
    descendants only) enforced in hermes_name_resolver.resolve_address().

    Raises RejectError(primary_aux_spawn_only_by_primary) if caller is not primary.
    Returns (True, "primary_aux_designated").
    """
    db = await get_db()
    now = int(time.time())

    # Verify caller is the designated primary
    primary_row = await db.fetch_one(
        "SELECT is_primary FROM sessions"
        " WHERE agent_id=? AND is_primary=1 AND status='active' LIMIT 1",
        (by_agent_id,),
    )
    if primary_row is None:
        raise RejectError(
            reason="primary_aux_spawn_only_by_primary",
            human_message="only the designated primary may create a primary-aux session",
            correction_hint="caller must be the session with is_primary=1",
        )

    await db.execute(
        "UPDATE sessions SET role='primary-aux' WHERE agent_id=?",
        (session_id,),
    )
    await db.execute(
        "INSERT INTO audit_log"
        " (ts, source, agent_id, plugin_id, event_type, details)"
        " VALUES (?, 'core', ?, NULL, 'primary_aux_designated', ?)",
        (
            now,
            by_agent_id,
            json.dumps(
                {"session_id": session_id, "by": by_agent_id},
                sort_keys=True,
            ),
        ),
    )

    _log.info("set_primary_aux: %r designated primary-aux by %r", session_id, by_agent_id)
    return (True, "primary_aux_designated")
