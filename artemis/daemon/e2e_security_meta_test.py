"""TEETH meta-tests for e2e_security_test.py (mutation-prove the assertions).

Each meta-test mutates the system-under-test (or the evidence) so that the
corresponding e2e_security_test.py assertion WOULD fail — proving the
assertion is not vacuous (has teeth).

  T1 (zero-key): a valid seeded key drives the ctl subprocess to exit != 4,
     proving the exit==4 assertion in test_zero_key_rejected_* is not a
     constant-true (the gate does not reject everything).
  T2 (zero-key tautology): an EMPTY aletheia.db (no rows) makes EVEN a real
     key fail auth (exit 4) — demonstrating WHY the seeded-row guard matters
     (without it, the zero-key rejection would be vacuous-empty-DB, not
     by-value). This is the inverse that the seeded-row guard defends against.
  T3 (HMAC allow): swapping the gate's key to a DIFFERENT key makes the
     correctly-signed-under-key-A CC get DENIED — proving the allow path
     depends on real key agreement, not always-allow.
  T4 (HMAC deny): an _OpenRouterGate (always-True stub) wired into the
     aggregator lets the empty-sig CC THROUGH (call_tool reached, NO denial
     row) — proving the empty-sig DENY in the real-gate test is caused by the
     REAL RouterGate, not by the dispatch path denying unconditionally.
  T5 (audit query): _query_hmac_denials returns [] when no denial occurred and
     non-empty after a real deny — proving the audit-row assertions read real
     rows, not a constant.
"""
from __future__ import annotations

import os
import secrets
import sqlite3
import tempfile
import time
from pathlib import Path

import pytest

from artemis._interfaces import CallerContext
from artemis.daemon.e2e_security_test import (
    _PLUGIN_ID,
    _make_context,
    _query_hmac_denials,
    _run_claim_session_subprocess,
    _StubClientSession,
    _write_temp_hmac_key,
)
from artemis.db.schema import apply_pending_migrations
from artemis.permissions.caller_context import load_hmac_key, sign_caller_context
from artemis.permissions.denial import DenialAuditWriter
from artemis.permissions.router_gate import RouterGate
from artemis.plugin.aggregator import (
    _PERMISSION_DENIED_CODE,
    PluginAggregatorImpl,
    _OpenRouterGate,
)

_EXIT_AUTH_DENIED = 4


def _seed_db_with_row(db_path: Path) -> str:
    key_value = secrets.token_hex(32)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE keys"
        " (key_value TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)"
    )
    conn.execute(
        "INSERT INTO keys (key_value, revoked) VALUES (?, 0)", (key_value,)
    )
    conn.commit()
    conn.close()
    return key_value


def _empty_db(db_path: Path) -> None:
    """An aletheia-shaped DB with the keys table but ZERO rows."""
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE keys"
        " (key_value TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)"
    )
    conn.commit()
    conn.close()


# === T1 — zero-key reject assertion has teeth (valid key exits != 4) =========


def test_T1_valid_key_drives_non_auth_exit() -> None:
    with tempfile.TemporaryDirectory(prefix="meta-T1-") as td:
        root = Path(td)
        aletheia_db = root / "aletheia.db"
        real_key = _seed_db_with_row(aletheia_db)
        keyfile = root / "valid.key"
        keyfile.write_text(real_key)
        data_dir = root / "data"
        data_dir.mkdir()
        proc = _run_claim_session_subprocess(
            keyfile=keyfile, aletheia_db=aletheia_db, data_dir=data_dir
        )
        # MUTATION-PROOF: a valid key does NOT produce EXIT_AUTH_DENIED.
        assert proc.returncode != _EXIT_AUTH_DENIED, (
            "TEETH T1 FAIL: even a valid key was AUTH_DENIED — the exit==4 "
            "assertion would be vacuously true"
        )


# === T2 — tautology guard matters (empty DB rejects EVEN a real key) =========


def test_T2_empty_db_rejects_even_real_key() -> None:
    """Demonstrates the failure mode the seeded-row guard prevents.

    With an EMPTY keys table, a syntactically-real key still fails auth (exit 4)
    because no row matches. This is exactly the vacuous-empty-DB rejection that
    would make a zero-key test meaningless WITHOUT the seeded-row tautology
    guard. The guard (seed a real row) ensures zero-key rejection is by-value.
    """
    with tempfile.TemporaryDirectory(prefix="meta-T2-") as td:
        root = Path(td)
        aletheia_db = root / "aletheia.db"
        _empty_db(aletheia_db)  # NO rows
        real_key = secrets.token_hex(32)
        keyfile = root / "real.key"
        keyfile.write_text(real_key)
        data_dir = root / "data"
        data_dir.mkdir()
        proc = _run_claim_session_subprocess(
            keyfile=keyfile, aletheia_db=aletheia_db, data_dir=data_dir
        )
        assert proc.returncode == _EXIT_AUTH_DENIED, (
            "TEETH T2 FAIL: empty-DB did NOT reject a real-shaped key — the "
            "tautology-guard premise is wrong"
        )


# === T3 — HMAC allow assertion has teeth (wrong gate key -> deny) ============


@pytest.mark.asyncio
async def test_T3_wrong_gate_key_denies_signed_context() -> None:
    with tempfile.TemporaryDirectory(prefix="meta-T3-") as td:
        root = Path(td)
        kp = _write_temp_hmac_key(root)
        os.environ["ARTEMIS_HMAC_KEY_PATH"] = str(kp)
        try:
            sign_key = load_hmac_key()
        finally:
            os.environ.pop("ARTEMIS_HMAC_KEY_PATH", None)

        db_path = str(root / "artemis.db")
        apply_pending_migrations(db_path)

        # Gate holds a DIFFERENT key than the one used to sign.
        gate_key = os.urandom(32)
        gate = RouterGate(
            hmac_key=gate_key,
            parent_id_lookup=lambda _s: None,
            primary_session_id_provider=lambda: None,
            claim_ids_lookup=lambda _s: frozenset(),
            break_glass_verifier=lambda _c: False,
            audit_writer=DenialAuditWriter(Path(db_path)),
        )
        aggregator = PluginAggregatorImpl(router_gate=gate)
        aggregator._router_gate = gate  # type: ignore[attr-defined]
        session = _StubClientSession()
        aggregator._sessions[_PLUGIN_ID] = session  # type: ignore[assignment]

        ctx = _make_context(session_id="meta-T3")
        sig = sign_caller_context(ctx, sign_key)  # signed with WRONG key
        signed_ctx = _make_context(
            session_id=ctx["caller_session_id"],
            issued_at=ctx["issued_at"],
            signature=sig,
        )
        result = await aggregator.dispatch_tool_call(
            f"{_PLUGIN_ID}_get_session_state", {}, signed_ctx
        )
        # MUTATION-PROOF: key mismatch -> denial (allow assertion is not constant-allow).
        assert session.called is False
        assert result.get("error", {}).get("code") == _PERMISSION_DENIED_CODE, (
            "TEETH T3 FAIL: a CC signed with the WRONG key was ALLOWED — the "
            "HMAC-allow path does not actually verify the key"
        )


# === T4 — HMAC deny assertion has teeth (stub gate lets empty-sig through) ===


@pytest.mark.asyncio
async def test_T4_open_router_gate_passes_empty_sig() -> None:
    with tempfile.TemporaryDirectory(prefix="meta-T4-") as td:
        root = Path(td)
        db_path = str(root / "artemis.db")
        apply_pending_migrations(db_path)

        # _OpenRouterGate = always-True stub. With it wired, empty-sig CC PASSES.
        aggregator = PluginAggregatorImpl(router_gate=_OpenRouterGate())
        session = _StubClientSession()
        aggregator._sessions[_PLUGIN_ID] = session  # type: ignore[assignment]

        empty_ctx: CallerContext = {
            "caller_session_id": "<unknown>",
            "caller_role": "pm",
            "target_plugin_id": _PLUGIN_ID,
            "issued_at": time.time(),
            "hmac_signature": "",
        }
        result = await aggregator.dispatch_tool_call(
            f"{_PLUGIN_ID}_get_session_state", {}, empty_ctx
        )
        # MUTATION-PROOF: with the stub gate, the empty-sig CC is NOT denied.
        # -> proves the empty-sig DENY in the real-gate test is caused by the
        #    REAL RouterGate's HMAC enforcement, not by the dispatch path.
        assert session.called is True, (
            "TEETH T4 FAIL: even the always-True _OpenRouterGate denied the "
            "empty-sig CC — the real-gate deny test would be vacuous"
        )
        assert result.get("ok") is True
        assert _query_hmac_denials(db_path) == [], (
            "TEETH T4 FAIL: an HMAC denial row was written with the open stub gate"
        )


# === T5 — audit query has teeth (empty before deny; non-empty after) ========


@pytest.mark.asyncio
async def test_T5_query_hmac_denials_reflects_real_rows() -> None:
    with tempfile.TemporaryDirectory(prefix="meta-T5-") as td:
        root = Path(td)
        kp = _write_temp_hmac_key(root)
        os.environ["ARTEMIS_HMAC_KEY_PATH"] = str(kp)
        try:
            key = load_hmac_key()
        finally:
            os.environ.pop("ARTEMIS_HMAC_KEY_PATH", None)
        db_path = str(root / "artemis.db")
        apply_pending_migrations(db_path)

        # Before any deny: query returns [].
        assert _query_hmac_denials(db_path) == [], (
            "TEETH T5 FAIL: _query_hmac_denials non-empty on a fresh DB"
        )

        gate = RouterGate(
            hmac_key=key,
            parent_id_lookup=lambda _s: None,
            primary_session_id_provider=lambda: None,
            claim_ids_lookup=lambda _s: frozenset(),
            break_glass_verifier=lambda _c: False,
            audit_writer=DenialAuditWriter(Path(db_path)),
        )
        aggregator = PluginAggregatorImpl(router_gate=gate)
        aggregator._router_gate = gate  # type: ignore[attr-defined]
        aggregator._sessions[_PLUGIN_ID] = _StubClientSession()  # type: ignore[assignment]
        empty_ctx: CallerContext = {
            "caller_session_id": "<unknown>",
            "caller_role": "pm",
            "target_plugin_id": _PLUGIN_ID,
            "issued_at": time.time(),
            "hmac_signature": "",
        }
        await aggregator.dispatch_tool_call(
            f"{_PLUGIN_ID}_get_session_state", {}, empty_ctx
        )
        # After a real deny: query returns the row.
        denials = _query_hmac_denials(db_path)
        assert len(denials) == 1 and denials[0]["sub_code"] == "HMAC_VERIFY_FAILED", (
            "TEETH T5 FAIL: _query_hmac_denials did not reflect the real deny row"
        )
