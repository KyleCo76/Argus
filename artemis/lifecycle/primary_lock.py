"""artemis.lifecycle.primary_lock — primary-lock heartbeat + TTL +
final-liveness double-check.

Per plan §Phase-D line 466 + joint schema-additions memo §2/§3/§4.
Recovery substrate, NOT recovery policy: this module emits primary_lost
and primary_takeover_blocked events; CEO/PM/operator decides whether to
proceed with takeover or investigate the suspended primary.
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import time
from typing import Any

from artemis.db import get_db

_log = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_SEC: int = 10
TTL_SECONDS: int = 30

# ---------------------------------------------------------------------------
# SQL constants
# ---------------------------------------------------------------------------

# Row index map: 0=primary_agent_id, 1=claimed_at, 2=last_heartbeat, 3=pane_tty
_SQL_GET_PRIMARY = (
    "SELECT primary_agent_id, claimed_at, last_heartbeat, pane_tty"
    " FROM primary_lock WHERE id=1"
)
_SQL_HEARTBEAT_POKE = (
    "UPDATE primary_lock SET last_heartbeat=?"
    " WHERE id=1 AND primary_agent_id=?"
)
_SQL_INSERT_PRIMARY = (
    "INSERT INTO primary_lock"
    " (id, primary_agent_id, claimed_at, last_heartbeat, pane_tty)"
    " VALUES (1, ?, ?, ?, ?)"
)
_SQL_REPLACE_PRIMARY = (
    "INSERT OR REPLACE INTO primary_lock"
    " (id, primary_agent_id, claimed_at, last_heartbeat, pane_tty)"
    " VALUES (1, ?, ?, ?, ?)"
)
_SQL_DELETE_PRIMARY = "DELETE FROM primary_lock WHERE id=1"
_SQL_INSERT_AUDIT = (
    "INSERT INTO audit_log"
    " (ts, source, agent_id, plugin_id, event_type, details)"
    " VALUES (?, 'core', ?, NULL, ?, ?)"
)
_SQL_CHANGES = "SELECT changes()"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _final_liveness_check(pane_tty: str | None) -> tuple[bool, str]:
    """Check if a primary's tmux pane has live processes via ps -t.

    Returns (is_alive, reason). NEVER raises — all failure modes return
    (False, reason). Caller interprets (False, "dead") as auto-release
    eligible; all other (False, *) results are fail-closed denials.

    Called via asyncio.to_thread from claim_primary; ps timeout=2s bounds
    the blocking window.
    """
    if pane_tty is None:
        return (False, "pane_tty_missing")
    try:
        result = subprocess.run(
            ["ps", "-t", pane_tty],
            capture_output=True,
            text=True,
            timeout=2,
        )
        # Non-zero exit with non-empty stderr indicates a ps error (invalid
        # TTY, permission denied, etc.) rather than empty process list.
        if result.returncode != 0 and result.stderr.strip():
            return (False, "ps_check_failed")
        # ps -t output: first line is header; additional lines are processes.
        # Non-zero exit with empty stderr = no processes found (ps convention).
        lines = [ln for ln in result.stdout.splitlines() if ln.strip()]
        if len(lines) > 1:
            return (True, "alive")
        return (False, "dead")
    except (subprocess.TimeoutExpired, OSError):
        return (False, "ps_check_failed")


async def _emit_primary_lost(
    agent_id: str,
    last_heartbeat: int,
    auto_release_reason: str,
    by_agent_id: str | None = None,
) -> None:
    """Insert primary_lost audit row. Called from within an active transaction."""
    db = await get_db()
    payload = json.dumps(
        {
            "agent_id": agent_id,
            "auto_release_reason": auto_release_reason,
            "by_agent_id": by_agent_id,
            "last_heartbeat": last_heartbeat,
        },
        sort_keys=True,
    )
    await db.execute(
        _SQL_INSERT_AUDIT,
        (int(time.time()), agent_id, "primary_lost", payload),
    )
    _log.info("primary_lost: agent_id=%r reason=%r", agent_id, auto_release_reason)


async def _emit_primary_takeover_blocked(
    agent_id: str,
    reason: str,
    last_heartbeat: int,
    pane_tty: str | None,
) -> None:
    """Insert primary_takeover_blocked audit row. Called from within an active transaction."""
    db = await get_db()
    payload = json.dumps(
        {
            "agent_id": agent_id,
            "last_heartbeat": last_heartbeat,
            "pane_tty": pane_tty,
            "reason": reason,
        },
        sort_keys=True,
    )
    await db.execute(
        _SQL_INSERT_AUDIT,
        (int(time.time()), agent_id, "primary_takeover_blocked", payload),
    )
    _log.warning(
        "primary_takeover_blocked: agent_id=%r reason=%r", agent_id, reason
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def heartbeat_poke(agent_id: str) -> bool:
    """Update last_heartbeat for the primary if agent_id matches current primary.

    Returns True if the update was applied (rowcount=1), False if no-op
    (agent_id mismatch or no primary row). Idempotent on repeated calls.

    SQL: UPDATE primary_lock SET last_heartbeat=:now WHERE id=1 AND
         primary_agent_id=:agent_id
    """
    db = await get_db()
    now = int(time.time())
    async with db.transaction():
        await db.execute(_SQL_HEARTBEAT_POKE, (now, agent_id))
        row = await db.fetch_one(_SQL_CHANGES)
    return row is not None and int(row[0]) == 1


async def get_primary() -> dict[str, Any] | None:
    """Return current primary record or None if no primary lock exists."""
    db = await get_db()
    row = await db.fetch_one(_SQL_GET_PRIMARY)
    if row is None:
        return None
    now = int(time.time())
    return {
        "agent_id": str(row[0]),
        "claimed_at": int(row[1]),
        "last_heartbeat": int(row[2]),
        "pane_tty": row[3],
        "age_seconds": now - int(row[2]),
    }


async def check_auto_release_eligible() -> dict[str, Any] | None:
    """Read-only: return eligibility record if primary exists and TTL has expired.

    Returns {agent_id, last_heartbeat, pane_tty, age_seconds} when eligible,
    else None. Does NOT perform liveness check or release — observability only.
    """
    db = await get_db()
    row = await db.fetch_one(_SQL_GET_PRIMARY)
    if row is None:
        return None
    now = int(time.time())
    age = now - int(row[2])
    if age < TTL_SECONDS:
        return None
    return {
        "agent_id": str(row[0]),
        "last_heartbeat": int(row[2]),
        "pane_tty": row[3],
        "age_seconds": age,
    }


async def claim_primary(
    agent_id: str,
    pane_tty: str | None,
) -> tuple[bool, str]:
    """Claim primary lock. Returns (claimed, reason).

    - No primary row: INSERT, return (True, "claimed_empty").
    - requesting agent_id == current primary_agent_id: no-op idempotent
      re-claim, return (True, "already_primary").
    - TTL not expired: return (False, "primary_held").
    - TTL expired + final-liveness → alive or probe error: emit
      primary_takeover_blocked, return (False, "suspended_primary_alive").
    - TTL expired + final-liveness → dead: UPDATE to new claimant, emit
      primary_lost, return (True, "auto_released_dead").

    Uses BEGIN IMMEDIATE to serialize the read-then-act window and prevent
    TOCTOU on the singleton row. The liveness check runs inside the
    exclusive window (ps timeout=2s; bounded by design).
    """
    db = await get_db()
    now = int(time.time())

    await db.execute("BEGIN IMMEDIATE")
    try:
        row = await db.fetch_one(_SQL_GET_PRIMARY)

        if row is None:
            await db.execute(_SQL_INSERT_PRIMARY, (agent_id, now, now, pane_tty))
            await db.execute("COMMIT")
            _log.info("claim_primary: %r claimed empty lock", agent_id)
            return (True, "claimed_empty")

        primary_agent_id = str(row[0])
        last_heartbeat = int(row[2])

        if primary_agent_id == agent_id:
            await db.execute("COMMIT")
            _log.debug("claim_primary: %r already primary (idempotent)", agent_id)
            return (True, "already_primary")

        age = now - last_heartbeat
        if age < TTL_SECONDS:
            await db.execute("COMMIT")
            _log.debug(
                "claim_primary: %r denied — %r held (age=%ds < TTL=%ds)",
                agent_id, primary_agent_id, age, TTL_SECONDS,
            )
            return (False, "primary_held")

        # TTL expired: final-liveness double-check before any auto-release.
        # Runs via to_thread to avoid blocking the event loop; BEGIN IMMEDIATE
        # write lock is held throughout (TOCTOU-safe by design).
        existing_pane_tty: str | None = row[3]
        is_alive, liveness_reason = await asyncio.to_thread(
            _final_liveness_check, existing_pane_tty
        )

        # Fail-closed: only (False, "dead") proceeds; all other results deny.
        # See §3.4 table: pane_tty_missing + ps_check_failed both → deny.
        if is_alive or liveness_reason != "dead":
            block_reason = "suspended_primary_alive" if is_alive else liveness_reason
            await _emit_primary_takeover_blocked(
                agent_id=primary_agent_id,
                reason=block_reason,
                last_heartbeat=last_heartbeat,
                pane_tty=existing_pane_tty,
            )
            await db.execute("COMMIT")
            _log.warning(
                "claim_primary: %r blocked — primary %r (%s, age=%ds)",
                agent_id, primary_agent_id, block_reason, age,
            )
            return (False, "suspended_primary_alive")

        # Process confirmed dead: replace primary lock and record the loss.
        await db.execute(_SQL_REPLACE_PRIMARY, (agent_id, now, now, pane_tty))
        await _emit_primary_lost(
            agent_id=primary_agent_id,
            last_heartbeat=last_heartbeat,
            auto_release_reason="ttl_expired",
        )
        await db.execute("COMMIT")
        _log.info(
            "claim_primary: dead primary %r auto-released (age=%ds); %r claimed",
            primary_agent_id, age, agent_id,
        )
        return (True, "auto_released_dead")

    except BaseException:
        try:
            await db.execute("ROLLBACK")
        except Exception:
            pass
        raise


async def force_release_primary(by_agent_id: str) -> tuple[bool, str]:
    """Admin override: release current primary unconditionally, bypassing
    final-liveness. Emits primary_lost(..., auto_release_reason="force_release").

    Returns (True, "force_released") or (False, "no_primary").
    Auth gate is in CLI layer (W3: argus/ctl/force_release_primary.py).
    This function is the unauthenticated underlying operation; caller ensures auth.
    """
    db = await get_db()
    async with db.transaction():
        row = await db.fetch_one(_SQL_GET_PRIMARY)
        if row is None:
            return (False, "no_primary")
        old_agent_id = str(row[0])
        old_last_heartbeat = int(row[2])
        await db.execute(_SQL_DELETE_PRIMARY)
        await _emit_primary_lost(
            agent_id=old_agent_id,
            last_heartbeat=old_last_heartbeat,
            auto_release_reason="force_release",
            by_agent_id=by_agent_id,
        )
        _log.info(
            "force_release_primary: %r force-released by %r", old_agent_id, by_agent_id
        )
        return (True, "force_released")
