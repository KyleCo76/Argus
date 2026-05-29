"""Phase 2 Track D: primary bootstrap + designation + primary-aux tests.

Tests:
  D1a bootstrap_token_ttl_expiry        — expired token → bootstrap_token_expired
  D1b bootstrap_token_single_use        — second claim with same token → invalid_bootstrap_token
  D1c primary_already_registered        — second session claim w/o force → RejectError
  D1d force_replace                     — --force replaces existing primary designation
  D1e restart_persistence               — is_primary=1 survives status change to 'crashed'
  D1f respawn_auto_restore              — claim without token restores prior primary
  D1g ceo_gap_window_informational      — no primary → #ceo returns informational dict
  D2a primary_aux_only_by_primary       — set_primary_aux rejected if caller not primary
  D2b primary_aux_designated_by_primary — primary can designate primary-aux
  D2c primary_aux_spawn_pm_denied       — primary_aux_depth_rule: primary-aux denied PM spawn
  D2d primary_aux_comms_primary_ok      — primary-aux can reach primary via #ceo
  D2e primary_aux_comms_descendant_ok   — primary-aux can reach own descendants
  D2f primary_aux_comms_cross_tree      — primary-aux denied cross-tree comms
  D2g sysadmin_non_hermes_wrapped       — SysAdmin (no claimed_sessions) can use #ceo
  REV  revert_prove_primary_aux_denials — primary_aux_depth_rule vs admin_rule delta
  REG  regression                       — rules_phase2 + resolver + event_router + lifespan

IMPORTANT: No real session spawns in this test (tl-argus directive). All tests use
direct DB manipulation only. spawn_crewmate_collision_test.py is NOT included.

Run: .venv/bin/python argus/lifecycle/primary_bootstrap_test.py
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

# ── Reconciliation note ────────────────────────────────────────────────────
# primary_lock = RUNTIME heartbeat mechanism (TTL=30s, liveness).
# primary_bootstrap = PERSISTENT DESIGNATION (sessions.is_primary).
# ORTHOGONAL: this test covers designation only; primary_lock is untouched.


# ---------------------------------------------------------------------------
# Test harness helpers
# ---------------------------------------------------------------------------

async def _setup_db() -> tuple[object, str, str]:
    """Reset DB singleton, create temp dir, open DB (all migrations applied).

    Returns (db, db_path, tmp_dir). Caller must call _teardown_db in finally.
    """
    import artemis.db as _db_mod
    if _db_mod._DB is not None:
        # Close existing aiosqlite connection before resetting
        try:
            await _db_mod._DB._conn.close()
        except Exception:
            pass
    _db_mod._DB = None

    td = tempfile.mkdtemp(prefix="pb-test-")
    db_path = os.path.join(td, "artemis.db")
    from artemis.db import get_db
    db = await get_db(db_path=db_path)
    return db, db_path, td


async def _teardown_db(td: str) -> None:
    """Close aiosqlite connection + reset singleton + remove temp dir."""
    import artemis.db as _db_mod
    if _db_mod._DB is not None:
        try:
            await _db_mod._DB._conn.close()
        except Exception:
            pass
    _db_mod._DB = None
    shutil.rmtree(td, ignore_errors=True)


async def _insert_session(
    db: object,
    agent_id: str,
    status: str = "active",
    is_primary: int = 0,
    role: str | None = None,
) -> None:
    """Insert a minimal sessions row for testing (no real spawn)."""
    await db.execute(  # type: ignore[union-attr]
        "INSERT INTO sessions"
        " (id, agent_id, token_hash, tmpfile_path, launching_user,"
        "  created_at, status, is_primary, role)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            agent_id, agent_id, f"hash-{agent_id}", "/tmp/x", "tester",
            int(time.time()), status, is_primary, role,
        ),
    )


def _run(coro: object) -> None:
    asyncio.run(coro)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# D1a: bootstrap_token_ttl_expiry
# ---------------------------------------------------------------------------

async def _test_bootstrap_token_ttl_expiry() -> None:
    from artemis.errors import RejectError
    from artemis.lifecycle.primary_bootstrap import claim_designation, mint_bootstrap_token

    db, _, td = await _setup_db()
    try:
        await _insert_session(db, "session-a")
        token_hex, _ = await mint_bootstrap_token("test-admin")

        # Backdate expires_at so the token is already expired
        await db.execute(  # type: ignore[union-attr]
            "UPDATE primary_bootstrap_tokens SET expires_at=? WHERE consumed_at IS NULL",
            (int(time.time()) - 1,),
        )

        try:
            await claim_designation("session-a", token_hex=token_hex)
            raise AssertionError("FAIL D1a: should raise bootstrap_token_expired")
        except RejectError as exc:
            assert exc.reason == "bootstrap_token_expired", (
                f"FAIL D1a: expected bootstrap_token_expired, got {exc.reason!r}"
            )
        print("PASS D1a: expired token → bootstrap_token_expired")
    finally:
        await _teardown_db(td)


# ---------------------------------------------------------------------------
# D1b: bootstrap_token_single_use
# ---------------------------------------------------------------------------

async def _test_bootstrap_token_single_use() -> None:
    from artemis.errors import RejectError
    from artemis.lifecycle.primary_bootstrap import claim_designation, mint_bootstrap_token

    db, _, td = await _setup_db()
    try:
        await _insert_session(db, "session-a")
        await _insert_session(db, "session-b")
        await _insert_session(db, "session-c")

        token_hex, _ = await mint_bootstrap_token("admin")

        # Consume the token (session-a claims)
        claimed, reason = await claim_designation("session-a", token_hex=token_hex)
        assert claimed and reason == "designation_claimed", f"FAIL D1b setup: {reason}"

        # Mint a second token, consume it for session-b
        token2, _ = await mint_bootstrap_token("admin", force=True)
        await claim_designation("session-b", token_hex=token2, force=True)

        # Try using the already-consumed token2 for session-c → must fail
        try:
            await claim_designation("session-c", token_hex=token2)
            raise AssertionError("FAIL D1b: should reject consumed token")
        except RejectError as exc:
            assert exc.reason == "invalid_bootstrap_token", (
                f"FAIL D1b: expected invalid_bootstrap_token, got {exc.reason!r}"
            )
        print("PASS D1b: consumed token → invalid_bootstrap_token (single-use enforced)")
    finally:
        await _teardown_db(td)


# ---------------------------------------------------------------------------
# D1c: primary_already_registered
# ---------------------------------------------------------------------------

async def _test_primary_already_registered() -> None:
    from artemis.errors import RejectError
    from artemis.lifecycle.primary_bootstrap import claim_designation, mint_bootstrap_token

    db, _, td = await _setup_db()
    try:
        await _insert_session(db, "session-a")
        await _insert_session(db, "session-b")

        token1, _ = await mint_bootstrap_token("admin")
        await claim_designation("session-a", token_hex=token1)

        token2, _ = await mint_bootstrap_token("admin", force=True)
        try:
            await claim_designation("session-b", token_hex=token2)
            raise AssertionError("FAIL D1c: should reject when primary already live")
        except RejectError as exc:
            assert exc.reason == "primary_already_registered", (
                f"FAIL D1c: expected primary_already_registered, got {exc.reason!r}"
            )
        print("PASS D1c: second claim w/o force → primary_already_registered")
    finally:
        await _teardown_db(td)


# ---------------------------------------------------------------------------
# D1d: force_replace
# ---------------------------------------------------------------------------

async def _test_force_replace() -> None:
    from artemis.lifecycle.primary_bootstrap import (
        claim_designation,
        get_designated_primary,
        mint_bootstrap_token,
    )

    db, _, td = await _setup_db()
    try:
        await _insert_session(db, "session-a")
        await _insert_session(db, "session-b")

        token1, _ = await mint_bootstrap_token("admin")
        await claim_designation("session-a", token_hex=token1)

        primary = await get_designated_primary()
        assert primary is not None and primary["agent_id"] == "session-a", (
            f"FAIL D1d setup: expected session-a primary, got {primary}"
        )

        token2, _ = await mint_bootstrap_token("admin", force=True)
        claimed, reason = await claim_designation("session-b", token_hex=token2, force=True)
        assert claimed and reason == "designation_claimed", f"FAIL D1d: {reason}"

        primary2 = await get_designated_primary()
        assert primary2 is not None and primary2["agent_id"] == "session-b", (
            f"FAIL D1d: expected session-b after force-replace, got {primary2}"
        )

        row = await db.fetch_one(  # type: ignore[union-attr]
            "SELECT is_primary FROM sessions WHERE agent_id='session-a'"
        )
        assert row is not None and int(row[0]) == 0, (
            f"FAIL D1d: session-a should have is_primary=0 after force-replace; got {row}"
        )
        print("PASS D1d: force-replace clears old primary; new primary designated")
    finally:
        await _teardown_db(td)


# ---------------------------------------------------------------------------
# D1e: restart_persistence
# ---------------------------------------------------------------------------

async def _test_restart_persistence() -> None:
    from artemis.lifecycle.primary_bootstrap import claim_designation, mint_bootstrap_token

    db, _, td = await _setup_db()
    try:
        await _insert_session(db, "session-a")
        token, _ = await mint_bootstrap_token("admin")
        await claim_designation("session-a", token_hex=token)

        # Simulate crash: status → 'crashed'; is_primary must survive
        await db.execute(  # type: ignore[union-attr]
            "UPDATE sessions SET status='crashed' WHERE agent_id='session-a'"
        )
        row = await db.fetch_one(  # type: ignore[union-attr]
            "SELECT is_primary, status FROM sessions WHERE agent_id='session-a'"
        )
        assert row is not None
        assert int(row[0]) == 1, (
            f"FAIL D1e: is_primary must survive status='crashed'; got {row[0]}"
        )
        assert str(row[1]) == "crashed"
        print("PASS D1e: is_primary=1 persists through status change (restart simulation)")
    finally:
        await _teardown_db(td)


# ---------------------------------------------------------------------------
# D1f: respawn_auto_restore
# ---------------------------------------------------------------------------

async def _test_respawn_auto_restore() -> None:
    from artemis.lifecycle.primary_bootstrap import claim_designation, mint_bootstrap_token

    db, _, td = await _setup_db()
    try:
        await _insert_session(db, "session-a")
        token, _ = await mint_bootstrap_token("admin")
        await claim_designation("session-a", token_hex=token)

        # Simulate crash then respawn (status goes back to active)
        await db.execute(  # type: ignore[union-attr]
            "UPDATE sessions SET status='crashed' WHERE agent_id='session-a'"
        )
        await db.execute(  # type: ignore[union-attr]
            "UPDATE sessions SET status='active' WHERE agent_id='session-a'"
        )

        # Claim without token — auto-restore for prior primary
        claimed, reason = await claim_designation("session-a", token_hex=None)
        assert claimed and reason == "designation_restored", (
            f"FAIL D1f: expected designation_restored, got claimed={claimed} reason={reason!r}"
        )

        row = await db.fetch_one(  # type: ignore[union-attr]
            "SELECT is_primary FROM sessions WHERE agent_id='session-a'"
        )
        assert row is not None and int(row[0]) == 1, (
            f"FAIL D1f: is_primary should be 1 after auto-restore; got {row}"
        )
        print("PASS D1f: respawn-of-was-primary auto-restores WITHOUT a token")
    finally:
        await _teardown_db(td)


# ---------------------------------------------------------------------------
# D1g: #ceo gap-window informational (sync — no DB singleton needed)
# ---------------------------------------------------------------------------

def _test_ceo_gap_window_informational() -> None:
    """#ceo returns informational dict when no primary registered (Track B intact)."""
    from artemis.plugin.hermes_name_resolver import _init_schema, resolve_address

    hermes_conn = sqlite3.connect(":memory:")
    _init_schema(hermes_conn)

    sc = sqlite3.connect(":memory:")
    sc.executescript("""
        CREATE TABLE sessions (
            agent_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
            is_primary INTEGER NOT NULL DEFAULT 0, role TEXT NULL
        );
        CREATE TABLE claimed_sessions (
            claimed_by_agent_id TEXT NOT NULL, parent_agent_id TEXT,
            status TEXT NOT NULL DEFAULT 'active'
        );
    """)
    sc.execute("INSERT INTO sessions (agent_id, is_primary) VALUES ('pm-a', 0)")
    sc.commit()

    result = resolve_address(hermes_conn, sc, None, "pm-a", "#ceo")
    assert isinstance(result, dict) and "informational" in result, (
        f"FAIL D1g: expected informational dict, got {result!r}"
    )
    assert "primary not registered" in result["informational"], (
        f"FAIL D1g: informational message wrong: {result['informational']!r}"
    )
    print("PASS D1g: #ceo gap-window → informational dict (not silent fail)")


# ---------------------------------------------------------------------------
# D2a: set_primary_aux rejected when caller is not primary
# ---------------------------------------------------------------------------

async def _test_primary_aux_only_by_primary() -> None:
    from artemis.errors import RejectError
    from artemis.lifecycle.primary_bootstrap import set_primary_aux

    db, _, td = await _setup_db()
    try:
        await _insert_session(db, "session-non-primary", is_primary=0)
        await _insert_session(db, "session-target")

        try:
            await set_primary_aux("session-target", by_agent_id="session-non-primary")
            raise AssertionError("FAIL D2a: non-primary caller should be rejected")
        except RejectError as exc:
            assert exc.reason == "primary_aux_spawn_only_by_primary", (
                f"FAIL D2a: expected primary_aux_spawn_only_by_primary, got {exc.reason!r}"
            )
        print("PASS D2a: set_primary_aux rejected when caller is not primary")
    finally:
        await _teardown_db(td)


# ---------------------------------------------------------------------------
# D2b: primary can designate primary-aux
# ---------------------------------------------------------------------------

async def _test_primary_aux_designated_by_primary() -> None:
    from artemis.lifecycle.primary_bootstrap import (
        claim_designation,
        mint_bootstrap_token,
        set_primary_aux,
    )

    db, _, td = await _setup_db()
    try:
        await _insert_session(db, "session-primary")
        await _insert_session(db, "session-aux")

        token, _ = await mint_bootstrap_token("admin")
        await claim_designation("session-primary", token_hex=token)

        ok, reason = await set_primary_aux("session-aux", by_agent_id="session-primary")
        assert ok and reason == "primary_aux_designated", (
            f"FAIL D2b: expected primary_aux_designated, got {reason!r}"
        )

        row = await db.fetch_one(  # type: ignore[union-attr]
            "SELECT role FROM sessions WHERE agent_id='session-aux'"
        )
        assert row is not None and str(row[0]) == "primary-aux", (
            f"FAIL D2b: expected role='primary-aux'; got {row}"
        )
        print("PASS D2b: primary designates primary-aux; role='primary-aux' set in sessions")
    finally:
        await _teardown_db(td)


# ---------------------------------------------------------------------------
# D2c: primary_aux_depth_rule — primary-aux denied PM/TL spawn (rules.py, sync)
# ---------------------------------------------------------------------------

def _test_primary_aux_spawn_pm_denied() -> None:
    """primary_aux_depth_rule: primary-aux denied spawning PM/TL sessions."""
    from artemis._interfaces import CallerContext
    from artemis.permissions.rules import (
        OP_RULE_REGISTRY,
        ResolvedRequest,
        admin_rule,
        primary_aux_depth_rule,
    )

    def _ctx(role: str) -> CallerContext:
        return {
            "caller_session_id": "aux-session",
            "caller_role": role,
            "target_plugin_id": "core",
            "issued_at": float(int(time.time())),
            "hmac_signature": "",
        }

    for op in ("spawn_pm_session", "spawn_tl_session"):
        pred, sub_code, rule_class = OP_RULE_REGISTRY[op]
        req_aux = ResolvedRequest(
            caller_context=_ctx("primary-aux"),
            target_agent_id="new-session",
            relationship="ancestor",  # type: ignore[arg-type]
            is_primary=False,
            is_direct_parent=False,
            break_glass_token_present=False,
        )
        assert pred(req_aux) is False, (
            f"FAIL D2c: {op} must deny primary-aux caller"
        )
        assert sub_code == "PRIMARY_AUX_DEPTH_DENIED"
        assert rule_class == "admin"

    # primary (non-aux) CAN spawn PM
    req_primary = ResolvedRequest(
        caller_context=_ctx("pm"),
        target_agent_id="new-pm",
        relationship="ancestor",  # type: ignore[arg-type]
        is_primary=True,
        is_direct_parent=False,
        break_glass_token_present=False,
    )
    assert primary_aux_depth_rule(req_primary) is True, (
        "FAIL D2c: primary (non-aux role) should be ALLOWED to spawn PM"
    )

    # REVERT-PROVE: admin_rule ALLOWS is_primary=True for primary-aux caller;
    # primary_aux_depth_rule DENIES all primary-aux callers regardless of is_primary.
    req_aux_hypothetical = ResolvedRequest(
        caller_context=_ctx("primary-aux"),
        target_agent_id="new-pm",
        relationship="ancestor",  # type: ignore[arg-type]
        is_primary=True,
        is_direct_parent=False,
        break_glass_token_present=False,
    )
    assert admin_rule(req_aux_hypothetical) is True, (
        "REVERT-PROVE D2c: admin_rule must ALLOW is_primary=True"
    )
    assert primary_aux_depth_rule(req_aux_hypothetical) is False, (
        "REVERT-PROVE D2c: primary_aux_depth_rule must DENY primary-aux even with is_primary=True"
    )
    print("PASS D2c: primary-aux denied PM/TL spawn; REVERT-PROVE confirmed")


# ---------------------------------------------------------------------------
# D2d: primary-aux can reach primary via #ceo (sync)
# ---------------------------------------------------------------------------

def _test_primary_aux_comms_primary_ok() -> None:
    from artemis.plugin.hermes_name_resolver import _init_schema, resolve_address

    hermes_conn = sqlite3.connect(":memory:")
    _init_schema(hermes_conn)

    sc = sqlite3.connect(":memory:")
    sc.executescript("""
        CREATE TABLE sessions (
            agent_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
            is_primary INTEGER NOT NULL DEFAULT 0, role TEXT NULL
        );
        CREATE TABLE claimed_sessions (
            claimed_by_agent_id TEXT NOT NULL, parent_agent_id TEXT,
            status TEXT NOT NULL DEFAULT 'active'
        );
    """)
    sc.executemany(
        "INSERT INTO sessions (agent_id, is_primary, role) VALUES (?, ?, ?)",
        [("primary-session", 1, None), ("aux-session", 0, "primary-aux")],
    )
    sc.execute(
        "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id)"
        " VALUES ('aux-session', 'primary-session')"
    )
    sc.commit()

    result = resolve_address(hermes_conn, sc, None, "aux-session", "#ceo")
    assert result == "primary-session", (
        f"FAIL D2d: expected 'primary-session', got {result!r}"
    )
    print("PASS D2d: primary-aux can reach primary via #ceo")


# ---------------------------------------------------------------------------
# D2e: primary-aux can reach own descendants (sync)
# ---------------------------------------------------------------------------

def _test_primary_aux_comms_descendant_ok() -> None:
    from artemis.plugin.hermes_name_resolver import _init_schema, register_name, resolve_address

    hermes_conn = sqlite3.connect(":memory:")
    _init_schema(hermes_conn)
    register_name(hermes_conn, "worker-1", "worker-session")

    sc = sqlite3.connect(":memory:")
    sc.executescript("""
        CREATE TABLE sessions (
            agent_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
            is_primary INTEGER NOT NULL DEFAULT 0, role TEXT NULL
        );
        CREATE TABLE claimed_sessions (
            claimed_by_agent_id TEXT NOT NULL, parent_agent_id TEXT,
            status TEXT NOT NULL DEFAULT 'active'
        );
    """)
    sc.executemany(
        "INSERT INTO sessions (agent_id, is_primary, role) VALUES (?, ?, ?)",
        [
            ("primary-session", 1, None),
            ("aux-session", 0, "primary-aux"),
            ("worker-session", 0, None),
        ],
    )
    sc.executemany(
        "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id) VALUES (?, ?)",
        [("aux-session", "primary-session"), ("worker-session", "aux-session")],
    )
    sc.commit()

    result = resolve_address(hermes_conn, sc, None, "aux-session", "#worker-1")
    assert result == "worker-session", (
        f"FAIL D2e: expected 'worker-session', got {result!r}"
    )
    print("PASS D2e: primary-aux can reach own descendant")


# ---------------------------------------------------------------------------
# D2f: primary-aux denied cross-tree comms (sync)
# ---------------------------------------------------------------------------

def _test_primary_aux_comms_cross_tree() -> None:
    from artemis.errors import RejectError
    from artemis.plugin.hermes_name_resolver import _init_schema, register_name, resolve_address

    hermes_conn = sqlite3.connect(":memory:")
    _init_schema(hermes_conn)
    register_name(hermes_conn, "peer-pm", "peer-pm-session")

    sc = sqlite3.connect(":memory:")
    sc.executescript("""
        CREATE TABLE sessions (
            agent_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
            is_primary INTEGER NOT NULL DEFAULT 0, role TEXT NULL
        );
        CREATE TABLE claimed_sessions (
            claimed_by_agent_id TEXT NOT NULL, parent_agent_id TEXT,
            status TEXT NOT NULL DEFAULT 'active'
        );
    """)
    sc.executemany(
        "INSERT INTO sessions (agent_id, is_primary, role) VALUES (?, ?, ?)",
        [
            ("primary-session", 1, None),
            ("aux-session", 0, "primary-aux"),
            ("peer-pm-session", 0, None),
        ],
    )
    sc.executemany(
        "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id) VALUES (?, ?)",
        [("aux-session", "primary-session"), ("peer-pm-session", "primary-session")],
    )
    sc.commit()

    try:
        resolve_address(hermes_conn, sc, None, "aux-session", "#peer-pm")
        raise AssertionError("FAIL D2f: should raise primary_aux_comms_denied")
    except RejectError as exc:
        assert exc.reason == "primary_aux_comms_denied", (
            f"FAIL D2f: expected primary_aux_comms_denied, got {exc.reason!r}"
        )
    print("PASS D2f: primary-aux denied cross-tree comms (sibling PM)")


# ---------------------------------------------------------------------------
# D2g: SysAdmin non-Hermes-wrapped (sync)
# ---------------------------------------------------------------------------

def _test_sysadmin_non_hermes_wrapped() -> None:
    """SysAdmin: primary-aux with no claimed_sessions entry. Must reach primary via #ceo."""
    from artemis.plugin.hermes_name_resolver import _init_schema, resolve_address

    hermes_conn = sqlite3.connect(":memory:")
    _init_schema(hermes_conn)

    sc = sqlite3.connect(":memory:")
    sc.executescript("""
        CREATE TABLE sessions (
            agent_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
            is_primary INTEGER NOT NULL DEFAULT 0, role TEXT NULL
        );
        CREATE TABLE claimed_sessions (
            claimed_by_agent_id TEXT NOT NULL, parent_agent_id TEXT,
            status TEXT NOT NULL DEFAULT 'active'
        );
    """)
    sc.executemany(
        "INSERT INTO sessions (agent_id, is_primary, role) VALUES (?, ?, ?)",
        [("primary-session", 1, None), ("sysadmin-session", 0, "primary-aux")],
    )
    # sysadmin-session intentionally absent from claimed_sessions (non-Hermes-wrapped)
    sc.commit()

    result = resolve_address(hermes_conn, sc, None, "sysadmin-session", "#ceo")
    assert result == "primary-session", (
        f"FAIL D2g: SysAdmin #ceo should resolve to primary; got {result!r}"
    )
    print("PASS D2g: SysAdmin (non-Hermes-wrapped primary-aux) can reach primary via #ceo")


# ---------------------------------------------------------------------------
# Regression: subprocess-based to avoid event-loop and import complexity
# ---------------------------------------------------------------------------

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_PYTHON = os.path.join(_REPO, ".venv/bin/python")


def _run_script(rel_path: str, label: str) -> None:
    """Run a test script as subprocess, assert RC=0."""
    abs_path = os.path.join(_REPO, rel_path)
    result = subprocess.run(
        [_PYTHON, abs_path],
        cwd=_REPO,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        print(f"FAIL REG {label}:\nstdout={result.stdout}\nstderr={result.stderr}")
        raise SystemExit(1)
    print(f"PASS REG: {label}")


def _test_regression() -> None:
    _run_script("artemis/permissions/rules_phase2_test.py", "rules_phase2_test (28 ops)")
    _run_script(
        "artemis/plugin/hermes_name_resolver_t1s2_test.py",
        "hermes_name_resolver_t1s2_test (25 tests)",
    )
    _run_script(
        "artemis/plugin/hermes_name_resolver_test.py",
        "hermes_name_resolver_test",
    )
    _run_script("artemis/plugin/event_router_test.py", "event_router_test (20 tests)")
    # server_lifespan_test: run if it exists and has no external deps
    lifespan_path = os.path.join(_REPO, "artemis/daemon/server_lifespan_test.py")
    if os.path.exists(lifespan_path):
        _run_script("artemis/daemon/server_lifespan_test.py", "server_lifespan_test")
    # NOTE: spawn_crewmate_collision_test.py intentionally excluded (tl-argus directive:
    # spawns real CC sessions; OOM risk on fleet; being fixed by a separate worker).


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def _run_all() -> None:
    # D1: primary bootstrap + designation (async)
    _run(_test_bootstrap_token_ttl_expiry())
    _run(_test_bootstrap_token_single_use())
    _run(_test_primary_already_registered())
    _run(_test_force_replace())
    _run(_test_restart_persistence())
    _run(_test_respawn_auto_restore())

    # D1g: #ceo gap-window (sync)
    _test_ceo_gap_window_informational()

    # D2: primary-aux (mix of async + sync)
    _run(_test_primary_aux_only_by_primary())
    _run(_test_primary_aux_designated_by_primary())
    _test_primary_aux_spawn_pm_denied()
    _test_primary_aux_comms_primary_ok()
    _test_primary_aux_comms_descendant_ok()
    _test_primary_aux_comms_cross_tree()
    _test_sysadmin_non_hermes_wrapped()

    # Regression
    _test_regression()

    print("\nPASS: all primary_bootstrap_test tests")


if __name__ == "__main__":
    _run_all()
    sys.exit(0)
