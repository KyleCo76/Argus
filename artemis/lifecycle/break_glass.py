"""artemis.lifecycle.break_glass — break-glass token cryptography + rotation.

Per plan §Phase-D line 466 + joint schema-additions memo §2 (break_glass_tokens
table) + §4 (session_reclaimed JSON payload contract for downstream callers).

SECURITY-CRITICAL: this module is the v1.5 auth-recovery substrate.
Compromise of the plaintext token at TOKEN_FILE_PATH = total system
compromise. Mode 0400 + root ownership + never-log discipline are the
defenses; this module enforces all three.

Boundary contract (Sub-TL brief §3.5): verify_break_glass_token returns
bool; raises NEVER. Caller (artemis.lifecycle.yield_reclaim) writes
audit-log denial on False.

Design note — sync verify: verify_break_glass_token is synchronous because
yield_reclaim.reclaim_session calls it without await. Making it async would
cause the coroutine to evaluate as truthy, silently bypassing auth. It opens
a short-lived sqlite3 connection directly; call configure(db_path) at daemon
startup before any verify invocation.
"""

from __future__ import annotations

import ctypes
import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import tempfile
import time
from typing import Any

from artemis.db import get_db

_log = logging.getLogger(__name__)

TOKEN_BYTES: int = 32
TOKEN_FILE_PATH: str = "/etc/artemis/break-glass.token"
TOKEN_FILE_MODE: int = 0o400

# Set by configure() for use in the synchronous verify path.
_db_path: str | None = None


def configure(db_path: str) -> None:
    """Set the SQLite database path for synchronous verify_break_glass_token.

    Must be called at daemon startup before any verify_break_glass_token
    invocation. The async functions use the process-singleton from get_db()
    and do not require this.
    """
    global _db_path
    _db_path = db_path


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _best_effort_zeroize(buf: bytes) -> None:
    """Attempt to overwrite buf via ctypes.memset.

    Python bytes immutability means true zero is impossible — GC and intern
    pools may have already copied buf. This is defense-in-depth only; the
    primary defense is mode 0400 + never-log discipline.
    """
    try:
        size = len(buf)
        addr = ctypes.cast(ctypes.c_char_p(buf), ctypes.c_void_p).value
        if addr is not None:
            ctypes.memset(addr, 0, size)
    except Exception:
        pass


def _atomic_write_token_file(token_bytes: bytes) -> None:
    """Atomic plaintext write to TOKEN_FILE_PATH.

    Sequence: mkstemp → fchmod(0o400) before any write → write → fsync →
    close → chmod(0o400) again (belt-and-suspenders) → chown root:root
    (PermissionError graceful) → os.replace → dir fsync.

    File-first ordering is the crash-recovery invariant: if we crash after
    this write but before the DB commit, the old token hash is still active
    and verify still returns True for the old plaintext. If we committed the
    DB first then crashed before the file write, the new hash is active but
    the old plaintext returns False — admin locked out.

    NEVER logs token_bytes. Logs only paths + error categories.
    """
    dir_path = os.path.dirname(TOKEN_FILE_PATH)
    fd: int | None = None
    tmppath: str | None = None
    try:
        fd, tmppath = tempfile.mkstemp(
            dir=dir_path,
            prefix=".break-glass.token.",
            suffix=".tmp",
        )
        os.fchmod(fd, TOKEN_FILE_MODE)  # 0o400 before any byte is written
        os.write(fd, token_bytes)
        os.fsync(fd)
        os.close(fd)
        fd = None
        os.chmod(tmppath, TOKEN_FILE_MODE)  # defense-in-depth post-close
        try:
            os.chown(tmppath, 0, 0)
        except PermissionError:
            _log.warning(
                "break-glass token file ownership not set to root"
                " (not running as root); production deployment requires"
                " root ownership per plan §466"
            )
        os.replace(tmppath, TOKEN_FILE_PATH)
        tmppath = None  # rename succeeded; nothing to unlink
        dir_fd = os.open(dir_path, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except Exception:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmppath is not None:
            try:
                os.unlink(tmppath)
            except OSError:
                pass
        raise


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def create_initial_token(by_agent_id: str) -> int:
    """Bootstrap: mint the FIRST break-glass token.

    Fails with IntegrityError if an active token already exists — caller
    should use rotate_break_glass for replacement.

    Ordering: file write BEFORE DB commit (crash-recovery invariant; see
    _atomic_write_token_file). Token bytes zeroized in finally regardless
    of outcome.

    Returns the new break_glass_tokens.id row.
    """
    token_bytes = secrets.token_bytes(TOKEN_BYTES)
    sha256_hash = hashlib.sha256(token_bytes).hexdigest()
    try:
        db = await get_db()
        now = int(time.time())

        await db.execute("BEGIN IMMEDIATE")
        try:
            # In-transaction guard (TOCTOU-safe): idx_break_glass_active partial unique
            # does not prevent duplicate NULL rows in SQLite — explicit check required.
            existing = await db.fetch_one(
                "SELECT id FROM break_glass_tokens WHERE rotated_out_at IS NULL LIMIT 1"
            )
            if existing is not None:
                raise sqlite3.IntegrityError("active break-glass token already exists")
            _atomic_write_token_file(token_bytes)  # FILE FIRST (crash-recovery invariant)
            await db.execute(
                "INSERT INTO break_glass_tokens"
                " (sha256_hash, created_at, rotated_out_at)"
                " VALUES (?, ?, NULL)",
                (sha256_hash, now),
            )
            row = await db.fetch_one("SELECT last_insert_rowid()")
            row_id = int(row[0])  # type: ignore[index]
            await db.execute("COMMIT")
        except BaseException:
            try:
                await db.execute("ROLLBACK")
            except Exception:
                pass
            raise
    finally:
        _best_effort_zeroize(token_bytes)

    _log.info("create_initial_token: token created (id=%d, by=%r)", row_id, by_agent_id)
    return row_id


async def rotate_break_glass(by_agent_id: str) -> tuple[int, bytes]:
    """Rotate: mint new token; invalidate previous IMMEDIATELY.

    Returns (new_row_id, new_token_bytes). CALLER is responsible for
    printing plaintext to stdout once for admin TTY capture, then
    best-effort zeroizing — do NOT zeroize here.

    Ordering: file write BEFORE DB commit (crash-recovery invariant).
    Both UPDATE-previous and INSERT-new are in one BEGIN IMMEDIATE
    transaction; partial-unique-index idx_break_glass_active enforces
    the singleton-active invariant.
    """
    new_token_bytes = secrets.token_bytes(TOKEN_BYTES)
    new_hash = hashlib.sha256(new_token_bytes).hexdigest()

    _atomic_write_token_file(new_token_bytes)  # FILE FIRST (crash-recovery invariant)

    db = await get_db()
    now = int(time.time())

    await db.execute("BEGIN IMMEDIATE")
    try:
        prev_row = await db.fetch_one(
            "SELECT id FROM break_glass_tokens WHERE rotated_out_at IS NULL LIMIT 1"
        )
        prev_token_id: int | None = int(prev_row[0]) if prev_row is not None else None
        await db.execute(
            "UPDATE break_glass_tokens SET rotated_out_at = ?"
            " WHERE rotated_out_at IS NULL",
            (now,),
        )
        changes_row = await db.fetch_one("SELECT changes()")
        if changes_row is not None and int(changes_row[0]) == 0:
            _log.warning(
                "rotate_break_glass: no prior active token found"
                " — proceeding as initial mint (by=%r)",
                by_agent_id,
            )
        await db.execute(
            "INSERT INTO break_glass_tokens"
            " (sha256_hash, created_at, rotated_out_at)"
            " VALUES (?, ?, NULL)",
            (new_hash, now),
        )
        row = await db.fetch_one("SELECT last_insert_rowid()")
        new_row_id = int(row[0])  # type: ignore[index]
        await db.execute(
            "INSERT INTO audit_log"
            " (ts, source, agent_id, plugin_id, event_type, details)"
            " VALUES (?, 'core', ?, NULL, ?, ?)",
            (
                now,
                by_agent_id,
                "break_glass_rotated",
                json.dumps(
                    {
                        "by_agent_id": by_agent_id,
                        "new_token_id": new_row_id,
                        "prev_token_id": prev_token_id,
                        "rotation_ts": now,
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
        "rotate_break_glass: token rotated (new_id=%d, by=%r)", new_row_id, by_agent_id
    )
    return (new_row_id, new_token_bytes)


def verify_break_glass_token(provided: str | bytes) -> bool:
    """Sync constant-time break-glass token verifier. Raises NEVER.

    Accepts str (interpreted as 64-char hex per W3 brief standardization —
    the admin transports token_bytes.hex() via TTY) or bytes (raw 32-byte
    token for programmatic callers). Constant-time hash comparison via
    hmac.compare_digest. All failure modes (DB error, no active row,
    invalid hex, encoding mismatch) return False.

    The caller (yield_reclaim.reclaim_session) writes audit-log denial on
    False; this function does NOT write audit-log entries.
    """
    if _db_path is None:
        _log.error(
            "verify_break_glass_token: not configured"
            " — call configure(db_path) at daemon startup"
        )
        return False
    try:
        conn = sqlite3.connect(_db_path)
        try:
            row = conn.execute(
                "SELECT sha256_hash FROM break_glass_tokens"
                " WHERE rotated_out_at IS NULL LIMIT 1"
            ).fetchone()
        finally:
            conn.close()
    except Exception:
        return False

    if row is None:
        return False

    stored_hash: str = row[0]

    try:
        if isinstance(provided, str):
            provided_bytes = bytes.fromhex(provided)  # 64-char hex → 32 raw bytes
        else:
            provided_bytes = bytes(provided)
        computed_hash = hashlib.sha256(provided_bytes).hexdigest()
    except Exception:
        return False

    return hmac.compare_digest(stored_hash, computed_hash)


async def get_active_token_id() -> int | None:
    """Return the id of the current active break_glass token, or None.

    Safe public API — no token hash exposure. Use for audit-row writes
    + accountability tracking (joint memo §4).
    """
    db = await get_db()
    row = await db.fetch_one(
        "SELECT id FROM break_glass_tokens"
        " WHERE rotated_out_at IS NULL LIMIT 1"
    )
    return int(row[0]) if row is not None else None


async def _get_active_token_hash() -> dict[str, Any] | None:
    """INTERNAL — Return {id, sha256_hash, created_at} for hash-verification only.

    Callers MUST NOT log the sha256_hash value (sealed invariant).
    Use ONLY for break-glass token verification flow (Phase E arc).
    Module-private (underscore prefix); external consumers should call
    get_active_token_id() instead.
    """
    db = await get_db()
    row = await db.fetch_one(
        "SELECT id, sha256_hash, created_at FROM break_glass_tokens"
        " WHERE rotated_out_at IS NULL LIMIT 1"
    )
    if row is None:
        return None
    return {"id": int(row[0]), "sha256_hash": str(row[1]), "created_at": int(row[2])}
