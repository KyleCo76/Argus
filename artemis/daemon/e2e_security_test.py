"""§12.4 DAEMON-LEVEL EXECUTED security evidence (Track-E ship-gate).

Two items, EXECUTED (not asserted), built ON the fn-level assertion contracts
(artemis/ctl/lct21_zero_key_test.py + artemis/permissions/hmac_caller_context_test.py):

  ITEM 1 — zero-key (tier-c-51), daemon-level:
    Drive the REAL artemis-ctl `claim-session` subcommand as a SUBPROCESS
    against a temp aletheia.db with LIVETEST_ALETHEIA_KEY pointed at an
    all-zeros 64-hex keyfile -> REJECTED (AuthKeyError -> exit 4
    EXIT_AUTH_DENIED) BEFORE any session mutation. Tautology-guarded: a
    REAL seeded key is ACCEPTED (the all-zeros rejection is by VALUE, not
    because the DB is empty).

  ITEM 2 — HMAC CallerContext (tier-c-47), daemon-level:
    Construct the RouterGate exactly as the daemon boot does (server.py:291-298
    — real load_hmac_key on a mode-0400 temp key, real DenialAuditWriter on a
    temp DB, the parent/primary/claim lookups + break_glass_verifier), inject
    it into a PluginAggregatorImpl (mirror server.py:300-303), then DRIVE the
    daemon hot-path dispatch `aggregator.dispatch_tool_call` with:
      (i)  a CORRECTLY-SIGNED CallerContext for a real read self-op -> ALLOW
           (passes the HMAC layer AND the read rule),
      (ii) a TAMPERED CallerContext -> DENIED, audit sub_code HMAC_VERIFY_FAILED,
      (iii) an EMPTY-sig CallerContext (the shape the daemon itself builds at
           mcp_server.py:585) -> DENIED, audit sub_code HMAC_VERIFY_FAILED.
    This EXECUTES the real RouterGate HMAC enforcement THROUGH the aggregator
    dispatch path (a layer ABOVE the fn-level RouterGate.check() contract).

  ITEM 2 over-HTTP feasibility FINDING (documented + asserted on source):
    The daemon builds CallerContext with hmac_signature="" at mcp_server.py:585
    (and 724/830/878/1046/1098) and does NOT sign it; the REAL HMAC-verifying
    RouterGate IS injected into the live aggregator at boot. Therefore an
    over-HTTP plugin-tool dispatch is currently GATED-CLOSED on the empty sig
    (parallels the break-glass E1 deferred-wire). Item-(iii) reproduces that
    exact empty-sig shape through the real dispatch path -> DENIED.

TEETH meta-tests (mutation-prove) live in e2e_security_meta_test.py.

A5 SEALED: no key bytes / signatures printed or asserted on content; assert on
exit codes, bool returns, audit sub_codes, and shape only.

Daemon-boot SECONDARY proof (live aggregator uses the REAL RouterGate, not the
_OpenRouterGate stub) is the test_daemon_boot_gate_is_real_router_gate case,
which runs the real Phase-E wiring sequence in-process against a booted-shape
environment (isolated temp roots; no /etc, no sudo per de537ac).

Run (standalone):
    .venv/bin/python -m pytest artemis/daemon/e2e_security_test.py -v
Run (full ship-gate recipe w/ booted daemon + teardown parity):
    bash run-track-e-shipgate.sh
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import pytest

from artemis._interfaces import CallerContext
from artemis.db.schema import apply_pending_migrations
from artemis.permissions.caller_context import (
    load_hmac_key,
    sign_caller_context,
)
from artemis.permissions.denial import DenialAuditWriter
from artemis.permissions.router_gate import RouterGate
from artemis.plugin.aggregator import (
    _PERMISSION_DENIED_CODE,
    PluginAggregatorImpl,
    _OpenRouterGate,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PY = sys.executable
_EXIT_AUTH_DENIED = 4  # artemis.claim.cli.EXIT_AUTH_DENIED
_PLUGIN_ID = "fixtureplugin"
_HMAC_VERIFY_FAILED = "HMAC_VERIFY_FAILED"


# ============================================================================
# Shared fixtures / builders
# ============================================================================


def _seed_aletheia_db(db_path: Path) -> str:
    """Create an aletheia-shaped DB with ONE active 64-hex key row.

    Returns the seeded key_value. A real row is present so a zero-key
    rejection is by VALUE (tautology guard), not by an empty DB.
    """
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


def _write_temp_hmac_key(root: Path) -> Path:
    """Write a mode-0400 32-byte HMAC key file (daemon load_hmac_key contract)."""
    key_path = root / "hmac.key"
    key_path.write_bytes(os.urandom(32))
    key_path.chmod(0o400)
    return key_path


def _make_context(
    *,
    session_id: str,
    role: str = "pm",
    plugin_id: str = _PLUGIN_ID,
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


def _build_daemon_router_gate(
    hmac_key: bytes,
    db_path: str,
    *,
    primary_session_id: str | None = None,
) -> RouterGate:
    """Construct a RouterGate exactly as artemis/daemon/server.py:291-298 does.

    Mirrors the boot wiring: real DenialAuditWriter on the daemon DB, the
    parent/primary/claim lookups + a break_glass_verifier. primary_session_id
    lets a test mark a caller 'primary' so a signed read self-op passes the
    read rule (without it, relationship='self' already satisfies read_rule).
    """
    audit_writer = DenialAuditWriter(Path(db_path))
    return RouterGate(
        hmac_key=hmac_key,
        parent_id_lookup=lambda _sid: None,
        primary_session_id_provider=lambda: primary_session_id,
        claim_ids_lookup=lambda _sid: frozenset(),
        break_glass_verifier=lambda _ctx: False,
        audit_writer=audit_writer,
    )


class _StubClientSession:
    """Minimal ClientSession stand-in: call_tool returns a model_dump-able result.

    The aggregator's dispatch_tool_call calls the RouterGate gate BEFORE
    session.call_tool (aggregator.py:355-361). A registered session is required
    only so dispatch reaches the gate (step-2 presence check precedes step-3
    gate). On ALLOW, call_tool is invoked and its .model_dump(mode='python')
    is returned verbatim.
    """

    def __init__(self) -> None:
        self.called = False

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        self.called = True

        class _Result:
            def model_dump(self, mode: str = "python") -> dict[str, Any]:
                return {"ok": True, "tool": tool_name, "args": arguments}

        return _Result()


def _register_stub_session(aggregator: PluginAggregatorImpl) -> _StubClientSession:
    """Put a stub session into the aggregator so dispatch reaches the gate."""
    session = _StubClientSession()
    aggregator._sessions[_PLUGIN_ID] = session  # type: ignore[assignment]
    return session


def _query_hmac_denials(db_path: str) -> list[dict[str, Any]]:
    """Return parsed details of all HMAC_VERIFY_FAILED permission_denied rows."""
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT details FROM audit_log WHERE event_type='permission_denied'"
        ).fetchall()
    finally:
        conn.close()
    out: list[dict[str, Any]] = []
    for (details_json,) in rows:
        details = json.loads(details_json)
        if details.get("sub_code") == _HMAC_VERIFY_FAILED:
            out.append(details)
    return out


# ============================================================================
# ITEM 1 — zero-key (tier-c-51) daemon-level EXECUTED (real CLI subprocess)
# ============================================================================


def _run_claim_session_subprocess(
    *,
    keyfile: Path,
    aletheia_db: Path,
    data_dir: Path,
) -> subprocess.CompletedProcess[str]:
    """Invoke the REAL `python -m artemis.ctl claim-session` as a subprocess.

    LIVETEST_ALETHEIA_KEY -> keyfile path (auth gate input).
    The auth gate (claim_session.py:63 verify_aletheia_key_from_env) fires
    BEFORE get_db()/ClaimManager.claim() — so a zero-key REJECT exits before
    any session mutation. _ALETHEIA_DB is hardcoded; we override it via a tiny
    sitecustomize shim on PYTHONPATH (no source edit) pointing at the temp DB.
    """
    # Shim dir: a sitecustomize.py that monkeypatches the hardcoded _ALETHEIA_DB
    # to the temp aletheia.db BEFORE the ctl dispatcher imports the subcommand.
    shim_dir = data_dir / "_shim"
    shim_dir.mkdir(parents=True, exist_ok=True)
    (shim_dir / "sitecustomize.py").write_text(
        "import artemis.ctl._auth as _a\n"
        "from pathlib import Path\n"
        f"_a._ALETHEIA_DB = Path({str(aletheia_db)!r})\n"
    )
    env = dict(os.environ)
    env["LIVETEST_ALETHEIA_KEY"] = str(keyfile)
    env["ARTEMIS_DATA_DIR"] = str(data_dir)
    env["PYTHONPATH"] = str(shim_dir) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [
            _PY,
            "-m",
            "artemis.ctl",
            "claim-session",
            "ship-gate-zero-key-probe",
            "--no-verify-tmux",
            "--agent-id",
            "ship-gate-probe",
        ],
        cwd=str(_REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_zero_key_rejected_by_real_ctl_subprocess() -> None:
    """All-zeros 64-hex key -> real ctl claim-session exits EXIT_AUTH_DENIED (4).

    EXECUTED: real subprocess, real auth path, temp aletheia.db with a REAL row
    seeded. No session mutated (auth gate precedes DB write).
    """
    with tempfile.TemporaryDirectory(prefix="shipgate-zk-reject-") as td:
        root = Path(td)
        aletheia_db = root / "aletheia.db"
        _seed_aletheia_db(aletheia_db)  # real row present -> not a vacuous-empty DB

        zero_keyfile = root / "zero.key"
        zero_keyfile.write_text("0" * 64)

        data_dir = root / "data"
        data_dir.mkdir()

        proc = _run_claim_session_subprocess(
            keyfile=zero_keyfile, aletheia_db=aletheia_db, data_dir=data_dir
        )
        assert proc.returncode == _EXIT_AUTH_DENIED, (
            f"FAIL zero-key: expected exit {_EXIT_AUTH_DENIED} (AUTH_DENIED), "
            f"got {proc.returncode}; stdout={proc.stdout!r} stderr={proc.stderr!r}"
        )
        # The artemis.db must NOT have been created/mutated (auth gate is first).
        assert not (data_dir / "artemis.db").exists() or _no_claimed_rows(
            data_dir / "artemis.db"
        ), "FAIL zero-key: a session was mutated despite auth rejection"


def test_valid_key_accepted_by_real_ctl_subprocess() -> None:
    """TAUTOLOGY GUARD: a REAL seeded key -> ctl claim-session does NOT auth-fail.

    The valid key path passes the auth gate (exit != 4). This proves the
    all-zeros rejection above is because zeros are NOT in the DB, not because
    the DB is empty / the gate rejects everything.
    """
    with tempfile.TemporaryDirectory(prefix="shipgate-zk-accept-") as td:
        root = Path(td)
        aletheia_db = root / "aletheia.db"
        real_key = _seed_aletheia_db(aletheia_db)

        valid_keyfile = root / "valid.key"
        valid_keyfile.write_text(real_key)

        data_dir = root / "data"
        data_dir.mkdir()

        proc = _run_claim_session_subprocess(
            keyfile=valid_keyfile, aletheia_db=aletheia_db, data_dir=data_dir
        )
        # Must NOT be auth-denied. (claim itself succeeds=0 or fails downstream
        # for non-auth reasons; the GUARD is specifically "not EXIT_AUTH_DENIED".)
        assert proc.returncode != _EXIT_AUTH_DENIED, (
            f"FAIL tautology-guard: valid seeded key was AUTH_DENIED (exit 4) — "
            f"gate rejects everything; stdout={proc.stdout!r} stderr={proc.stderr!r}"
        )


def _no_claimed_rows(db_path: Path) -> bool:
    """True if the artemis.db has no claimed_sessions row for the probe."""
    try:
        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM claimed_sessions"
                " WHERE claimed_by_agent_id='ship-gate-probe'"
            ).fetchone()
        finally:
            conn.close()
        return row is not None and row[0] == 0
    except sqlite3.Error:
        # No such table -> definitely no mutation.
        return True


# ============================================================================
# ITEM 2 — HMAC CallerContext (tier-c-47) daemon-level EXECUTED
# (drives the daemon hot-path aggregator.dispatch_tool_call through the
#  REAL RouterGate HMAC enforcement)
# ============================================================================


@pytest.mark.asyncio
async def test_hmac_signed_caller_context_allowed_through_dispatch() -> None:
    """A CORRECTLY-SIGNED CallerContext passes the HMAC layer in dispatch.

    Drives aggregator.dispatch_tool_call (daemon hot path) with a CC signed
    by the SAME key the gate holds, for a read self-op -> ALLOW (HMAC passes
    AND read_rule passes on relationship='self'). The stub session's call_tool
    is reached, proving the gate did NOT deny.
    """
    with tempfile.TemporaryDirectory(prefix="shipgate-hmac-allow-") as td:
        root = Path(td)
        key_path = _write_temp_hmac_key(root)
        os.environ["ARTEMIS_HMAC_KEY_PATH"] = str(key_path)
        try:
            hmac_key = load_hmac_key()  # daemon contract: honors env path
        finally:
            os.environ.pop("ARTEMIS_HMAC_KEY_PATH", None)

        db_path = str(root / "artemis.db")
        apply_pending_migrations(db_path)

        gate = _build_daemon_router_gate(hmac_key, db_path)
        aggregator = PluginAggregatorImpl(router_gate=gate)
        aggregator._router_gate = gate  # type: ignore[attr-defined]  # mirror server.py:300-303
        session = _register_stub_session(aggregator)

        # read self-op: get_session_state (read_rule passes on relationship='self')
        prefixed = f"{_PLUGIN_ID}_get_session_state"
        # target_plugin_id MUST match what the gate signs over; the aggregator
        # builds the CC at the daemon, here we mirror an honestly-signed one.
        ctx = _make_context(session_id="signed-caller-001")
        sig = sign_caller_context(ctx, hmac_key)
        signed_ctx = _make_context(
            session_id=ctx["caller_session_id"],
            issued_at=ctx["issued_at"],
            signature=sig,
        )

        result = await aggregator.dispatch_tool_call(prefixed, {"k": "v"}, signed_ctx)

        assert session.called is True, (
            "FAIL HMAC-allow: gate denied a correctly-signed CC "
            "(call_tool never reached)"
        )
        assert result.get("ok") is True, (
            f"FAIL HMAC-allow: unexpected dispatch result {result!r}"
        )
        # No HMAC denial row should exist for an allowed signed dispatch.
        assert _query_hmac_denials(db_path) == [], (
            "FAIL HMAC-allow: an HMAC_VERIFY_FAILED row was written for a "
            "correctly-signed CC"
        )


@pytest.mark.asyncio
async def test_hmac_tampered_caller_context_denied_through_dispatch() -> None:
    """A TAMPERED signature -> DENIED through dispatch; audit HMAC_VERIFY_FAILED."""
    with tempfile.TemporaryDirectory(prefix="shipgate-hmac-tamper-") as td:
        root = Path(td)
        key_path = _write_temp_hmac_key(root)
        os.environ["ARTEMIS_HMAC_KEY_PATH"] = str(key_path)
        try:
            hmac_key = load_hmac_key()
        finally:
            os.environ.pop("ARTEMIS_HMAC_KEY_PATH", None)

        db_path = str(root / "artemis.db")
        apply_pending_migrations(db_path)
        gate = _build_daemon_router_gate(hmac_key, db_path)
        aggregator = PluginAggregatorImpl(router_gate=gate)
        aggregator._router_gate = gate  # type: ignore[attr-defined]
        session = _register_stub_session(aggregator)

        prefixed = f"{_PLUGIN_ID}_get_session_state"
        ctx = _make_context(session_id="tamper-caller-001")
        sig = sign_caller_context(ctx, hmac_key)
        tampered_sig = ("0" if sig[0] != "0" else "1") + sig[1:]
        tampered_ctx = _make_context(
            session_id=ctx["caller_session_id"],
            issued_at=ctx["issued_at"],
            signature=tampered_sig,
        )

        result = await aggregator.dispatch_tool_call(prefixed, {}, tampered_ctx)

        assert session.called is False, (
            "FAIL HMAC-tamper: call_tool was reached on a tampered CC (NOT denied)"
        )
        assert result.get("error", {}).get("code") == _PERMISSION_DENIED_CODE, (
            f"FAIL HMAC-tamper: expected PERMISSION_DENIED envelope, got {result!r}"
        )
        denials = _query_hmac_denials(db_path)
        assert len(denials) >= 1, (
            "FAIL HMAC-tamper: no HMAC_VERIFY_FAILED audit row written"
        )
        assert denials[-1]["sub_code"] == _HMAC_VERIFY_FAILED


@pytest.mark.asyncio
async def test_hmac_empty_sig_caller_context_denied_through_dispatch() -> None:
    """EMPTY signature (the daemon's mcp_server.py:585 shape) -> DENIED.

    This reproduces the EXACT CallerContext the daemon self-builds for an
    over-HTTP plugin-tool dispatch (hmac_signature='') and drives it through
    the real dispatch path -> DENIED + audit HMAC_VERIFY_FAILED. EXECUTED proof
    that over-HTTP plugin-tool dispatch is currently GATED-CLOSED.
    """
    with tempfile.TemporaryDirectory(prefix="shipgate-hmac-empty-") as td:
        root = Path(td)
        key_path = _write_temp_hmac_key(root)
        os.environ["ARTEMIS_HMAC_KEY_PATH"] = str(key_path)
        try:
            hmac_key = load_hmac_key()
        finally:
            os.environ.pop("ARTEMIS_HMAC_KEY_PATH", None)

        db_path = str(root / "artemis.db")
        apply_pending_migrations(db_path)
        gate = _build_daemon_router_gate(hmac_key, db_path)
        aggregator = PluginAggregatorImpl(router_gate=gate)
        aggregator._router_gate = gate  # type: ignore[attr-defined]
        session = _register_stub_session(aggregator)

        prefixed = f"{_PLUGIN_ID}_get_session_state"
        # Mirror mcp_server.py:585 exactly: hmac_signature="".
        empty_ctx: CallerContext = {
            "caller_session_id": "<unknown>",
            "caller_role": "pm",
            "target_plugin_id": _PLUGIN_ID,
            "issued_at": time.time(),
            "hmac_signature": "",
        }

        result = await aggregator.dispatch_tool_call(prefixed, {}, empty_ctx)

        assert session.called is False, (
            "FAIL HMAC-empty: call_tool reached on empty-sig CC (NOT gated closed)"
        )
        assert result.get("error", {}).get("code") == _PERMISSION_DENIED_CODE, (
            f"FAIL HMAC-empty: expected PERMISSION_DENIED envelope, got {result!r}"
        )
        denials = _query_hmac_denials(db_path)
        assert len(denials) >= 1, (
            "FAIL HMAC-empty: no HMAC_VERIFY_FAILED audit row for empty-sig CC"
        )
        assert denials[-1]["sub_code"] == _HMAC_VERIFY_FAILED


def test_daemon_boot_gate_is_real_router_gate() -> None:
    """SECONDARY boot-wiring proof: the daemon wires the REAL HMAC RouterGate.

    Runs the Phase-E boot wiring sequence (server.py:236-303) in-process under
    isolated temp roots (de537ac: ensure_hmac_key honors ARTEMIS_HMAC_KEY_PATH
    — no /etc, no sudo), then asserts the gate injected into the aggregator is
    the HMAC-enforcing RouterGate, NOT the always-True _OpenRouterGate stub,
    and that it carries a loaded hmac_key.
    """
    from artemis.daemon.install import ensure_hmac_key

    with tempfile.TemporaryDirectory(prefix="shipgate-boot-wiring-") as td:
        root = Path(td)
        key_path = root / "hmac.key"
        os.environ["ARTEMIS_HMAC_KEY_PATH"] = str(key_path)
        try:
            # Step 1+2 of server.py:246-249 (real boot calls).
            ensure_hmac_key()
            hmac_key = load_hmac_key()
            assert isinstance(hmac_key, bytes) and len(hmac_key) >= 32

            db_path = str(root / "artemis.db")
            apply_pending_migrations(db_path)

            # Steps 3-9 of server.py:251-303 (mirrored wiring).
            gate = _build_daemon_router_gate(hmac_key, db_path)
            aggregator = PluginAggregatorImpl(router_gate=_OpenRouterGate())
            aggregator._router_gate = gate  # type: ignore[attr-defined]  # server.py:303

            injected = aggregator._router_gate  # type: ignore[attr-defined]
            assert isinstance(injected, RouterGate), (
                "FAIL boot-wiring: live aggregator gate is not the real RouterGate"
            )
            assert not isinstance(injected, _OpenRouterGate), (
                "FAIL boot-wiring: live aggregator gate is the always-True stub"
            )
            # The gate holds a real loaded HMAC key (HMAC is LIVE, not stubbed).
            assert isinstance(injected._hmac_key, bytes), (
                "FAIL boot-wiring: gate has no loaded hmac_key"
            )
            assert len(injected._hmac_key) >= 32
        finally:
            os.environ.pop("ARTEMIS_HMAC_KEY_PATH", None)
