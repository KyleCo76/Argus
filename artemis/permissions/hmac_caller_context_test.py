"""HMAC CallerContext test (EXECUTED).

Proves sign_caller_context / verify_caller_context / RouterGate HMAC path
and key-mode guard are all live and correct.

Cell 1: sign → verify True; tamper signature → False.
Cell 2: sign with key-A; verify with key-B → False.
Cell 3: RouterGate.check() with empty signature → False; audit_log row
        has event_type='permission_denied' + sub_code='HMAC_VERIFY_FAILED'.
Cell 4: key file at 0o644 → HmacKeyError; chmod 0o400 → bytes len ≥ 32.
Cell 5: canonical field-order regression guard — independently compute
        HMAC and compare to sign_caller_context output.

A5 SEALED: HMAC signature content never printed or asserted on.
          Assert on bool returns, isinstance int/bytes, len shapes only.

Run: .venv/bin/python artemis/permissions/hmac_caller_context_test.py
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from artemis._interfaces import CallerContext
from artemis.db.schema import apply_pending_migrations
from artemis.permissions.caller_context import (
    _FIELD_SEP,
    HmacKeyError,
    load_hmac_key,
    sign_caller_context,
    verify_caller_context,
)
from artemis.permissions.denial import DenialAuditWriter
from artemis.permissions.router_gate import RouterGate


def _make_context(
    *,
    session_id: str = "session-abc123",
    role: str = "pm",
    plugin_id: str = "test-plugin",
    issued_at: float | None = None,
    signature: str = "",
) -> CallerContext:
    return CallerContext(
        caller_session_id=session_id,
        caller_role=role,
        target_plugin_id=plugin_id,
        issued_at=issued_at if issued_at is not None else float(int(time.time())),
        hmac_signature=signature,
    )


def _make_gate(key: bytes, db_path: str) -> RouterGate:
    """Build a minimal RouterGate for isolation testing."""
    writer = DenialAuditWriter(Path(db_path))
    return RouterGate(
        hmac_key=key,
        parent_id_lookup=lambda _sid: None,
        primary_session_id_provider=lambda: None,
        claim_ids_lookup=lambda _sid: frozenset(),
        break_glass_verifier=lambda _ctx: False,
        audit_writer=writer,
    )


def cell_1_roundtrip() -> None:
    """sign → verify True; tamper → False."""
    key = os.urandom(32)
    ctx = _make_context()

    # Sign
    sig = sign_caller_context(ctx, key)
    assert isinstance(sig, str) and len(sig) == 64, (
        f"FAIL Cell 1: signature not 64-char hex, got len={len(sig)}"
    )

    # Verify with correct signature → True
    signed_ctx = _make_context(
        session_id=ctx["caller_session_id"],
        role=ctx["caller_role"],
        plugin_id=ctx["target_plugin_id"],
        issued_at=ctx["issued_at"],
        signature=sig,
    )
    assert verify_caller_context(signed_ctx, key) is True, (
        "FAIL Cell 1: verify should return True for correct signature"
    )

    # Tamper: flip one char in the signature
    tampered_sig = ("0" if sig[0] != "0" else "1") + sig[1:]
    tampered_ctx = _make_context(
        session_id=ctx["caller_session_id"],
        role=ctx["caller_role"],
        plugin_id=ctx["target_plugin_id"],
        issued_at=ctx["issued_at"],
        signature=tampered_sig,
    )
    assert verify_caller_context(tampered_ctx, key) is False, (
        "FAIL Cell 1: verify should return False for tampered signature"
    )

    print("Cell 1 PASS: roundtrip verify True; tampered → False")


def cell_2_wrong_key() -> None:
    """Verify with a different key → False."""
    key_a = os.urandom(32)
    key_b = os.urandom(32)
    ctx = _make_context()
    sig = sign_caller_context(ctx, key_a)
    signed_ctx = _make_context(
        session_id=ctx["caller_session_id"],
        role=ctx["caller_role"],
        plugin_id=ctx["target_plugin_id"],
        issued_at=ctx["issued_at"],
        signature=sig,
    )
    # Verify signed-with-A using key-B → False
    assert verify_caller_context(signed_ctx, key_b) is False, (
        "FAIL Cell 2: verify with wrong key should return False"
    )
    print("Cell 2 PASS: wrong-key verify → False")


def cell_3_router_gate_hmac_deny() -> None:
    """RouterGate.check() with empty signature → False; audit row written."""
    with tempfile.TemporaryDirectory(prefix="hmac-c3-") as td:
        db_path = str(Path(td) / "artemis.db")
        apply_pending_migrations(db_path)

        key = os.urandom(32)
        gate = _make_gate(key, db_path)

        # Unsigned context (empty hmac_signature)
        ctx = _make_context(signature="")
        result = gate.check(ctx, "get_session_state")
        assert result is False, (
            f"FAIL Cell 3: gate.check with empty signature must return False, got {result!r}"
        )

        # Verify audit_log row exists with correct shape
        conn = sqlite3.connect(db_path)
        try:
            rows = conn.execute(
                "SELECT event_type, details FROM audit_log"
                " WHERE event_type='permission_denied'"
            ).fetchall()
        finally:
            conn.close()

        assert len(rows) >= 1, "FAIL Cell 3: no permission_denied audit_log row written"
        event_type, details_json = rows[-1]
        assert event_type == "permission_denied", (
            f"FAIL Cell 3: event_type wrong: {event_type!r}"
        )
        details = json.loads(details_json)
        assert details.get("sub_code") == "HMAC_VERIFY_FAILED", (
            f"FAIL Cell 3: sub_code wrong: {details.get('sub_code')!r}"
        )

    print("Cell 3 PASS: RouterGate returns False; audit row has HMAC_VERIFY_FAILED")


def cell_4_key_mode_guard() -> None:
    """0o644 key file → HmacKeyError; chmod 0o400 → bytes len ≥ 32."""
    with tempfile.TemporaryDirectory(prefix="hmac-c4-") as td:
        key_path = Path(td) / "hmac.key"
        key_bytes = os.urandom(32)
        key_path.write_bytes(key_bytes)
        key_path.chmod(0o644)

        raised = False
        try:
            load_hmac_key(key_path)
        except HmacKeyError:
            raised = True
        assert raised, "FAIL Cell 4: HmacKeyError not raised for 0o644 key file"

        key_path.chmod(0o400)
        loaded = load_hmac_key(key_path)
        assert isinstance(loaded, bytes) and len(loaded) >= 32, (
            f"FAIL Cell 4: loaded key shape wrong: type={type(loaded)}, len={len(loaded)}"
        )

    print("Cell 4 PASS: 0o644 → HmacKeyError; 0o400 → bytes len ≥ 32")


def cell_5_field_order_regression_guard() -> None:
    """Independently compute HMAC with documented field order; compare to sign_caller_context.

    Guards against a refactor silently reordering the signature input.
    Field order (sealed): caller_session_id || caller_role || target_plugin_id || issued_at
    Separator: \\x1f (ASCII Unit Separator).
    issued_at encoding: repr(float) per _signature_input source.
    """
    key = os.urandom(32)
    issued_at = float(int(time.time()))
    ctx = _make_context(
        session_id="canonical-session-001",
        role="tl",
        plugin_id="canonical-plugin",
        issued_at=issued_at,
    )

    # Independent canonical computation — mirrors _signature_input exactly
    canonical_input = _FIELD_SEP.join(
        (
            ctx["caller_session_id"].encode("ascii"),
            ctx["caller_role"].encode("ascii"),
            ctx["target_plugin_id"].encode("ascii"),
            repr(ctx["issued_at"]).encode("ascii"),
        )
    )
    canonical_sig = hmac.new(key, canonical_input, hashlib.sha256).hexdigest()

    # sign_caller_context must produce the identical hex
    produced_sig = sign_caller_context(ctx, key)

    # A5 SEALED: compare only that the two are EQUAL (bool shape); don't print either
    assert hmac.compare_digest(canonical_sig, produced_sig), (
        "FAIL Cell 5: sign_caller_context field order differs from canonical spec"
    )

    print("Cell 5 PASS: sign_caller_context matches canonical field-order spec")


if __name__ == "__main__":
    cell_1_roundtrip()
    cell_2_wrong_key()
    cell_3_router_gate_hmac_deny()
    cell_4_key_mode_guard()
    cell_5_field_order_regression_guard()
    print("All 5 HMAC cells PASS")
    sys.exit(0)
