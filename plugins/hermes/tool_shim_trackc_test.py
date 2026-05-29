"""Phase-8 Track-C plugin-side tests — send_message auto-handoff intercept.

Unit tests: validate_send_payload + write_handoff mocked via unittest.mock.patch.
Integration test: requires real artemis.send_keys.{validator,handoff} (TL-Argus modules).
Revert-prove: oversize unit test is mutation-sensitive on `if not vr.ok:` branch removal.
"""
from __future__ import annotations

import sqlite3
import sys
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import pytest

import plugins.hermes.tool_shim as shim
from plugins.hermes.hermes_client import FakeHermesTransport, HermesBrokerClient
from plugins.hermes.tool_shim import _ResolverConns

_CALLER_ID = "pm-artemis"
_TARGET_ID = "tl-hermes-plugin"

_sk_mod = sys.modules.get("artemis.send_keys.validator")
_HAS_REAL_SEND_KEYS = _sk_mod is not None and not getattr(_sk_mod, "_IS_STUB", False)


# ---------------------------------------------------------------------------
# Local result shapes for mock return values (mirror TL-Argus contract)
# ---------------------------------------------------------------------------


@dataclass
class _VR:
    ok: bool
    reason: str | None
    preview: str


@dataclass
class _HR:
    handoff_file: Path
    pointer_text: str
    original_size_chars: int


# ---------------------------------------------------------------------------
# Test helpers (mirrors tool_shim_test.py setup)
# ---------------------------------------------------------------------------


def _make_conns(
    *, register_target: bool = True, target_is_descendant: bool = True
) -> _ResolverConns:
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE hermes_names (
            name_lower      TEXT NOT NULL,
            canonical_name  TEXT NOT NULL,
            agent_id        TEXT NOT NULL,
            registered_at   REAL NOT NULL,
            deregistered_at REAL,
            PRIMARY KEY (name_lower, registered_at)
        );
        CREATE UNIQUE INDEX hermes_names_active_name_idx
            ON hermes_names (name_lower) WHERE deregistered_at IS NULL;
        CREATE TABLE sessions (
            agent_id    TEXT NOT NULL,
            is_primary  INTEGER DEFAULT 0,
            role        TEXT,
            status      TEXT DEFAULT 'active'
        );
        CREATE TABLE claimed_sessions (
            claimed_by_agent_id TEXT NOT NULL,
            parent_agent_id     TEXT,
            status              TEXT DEFAULT 'active'
        );
        """
    )
    if register_target:
        conn.execute(
            "INSERT INTO hermes_names (name_lower, canonical_name, agent_id, registered_at)"
            " VALUES (?,?,?,?)",
            (_TARGET_ID, _TARGET_ID, _TARGET_ID, 1.0),
        )
    if target_is_descendant:
        conn.execute(
            "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id, status)"
            " VALUES (?,?,?)",
            (_TARGET_ID, _CALLER_ID, "active"),
        )
    conn.commit()
    return _ResolverConns(hermes_conn=conn, sessions_conn=conn, wf_conn=None)


@contextmanager
def _test_ctx(
    broker: HermesBrokerClient,
    conns: _ResolverConns,
    caller_id: str = _CALLER_ID,
) -> Generator[None, None, None]:
    from artemis.daemon.mcp_server import _caller_context_var, _CallerContext

    old_broker = shim._broker_override
    old_conns = shim._resolver_conns_override
    shim._broker_override = broker
    shim._resolver_conns_override = conns
    ctx = _CallerContext(agent_id=caller_id, role="pm", session_id="sess-trackc-test")
    tok = _caller_context_var.set(ctx)
    try:
        yield
    finally:
        _caller_context_var.reset(tok)
        shim._broker_override = old_broker
        shim._resolver_conns_override = old_conns


# ---------------------------------------------------------------------------
# Unit tests (mocked validate_send_payload + write_handoff)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_oversize_payload_triggers_auto_handoff() -> None:
    """301+ char payload → ok=False (send_payload_too_long) → handoff → sender_notice dict."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    oversize_payload = "x" * 301
    fake_path = Path("/home/user/.artemis/handoffs/abc123.txt")
    fake_pointer = (
        "[ARGUS-HANDOFF] file=/home/user/.artemis/handoffs/abc123.txt"
        " size=301 sender=pm-artemis preview=" + "x" * 50
    )

    vr_fail = _VR(ok=False, reason="send_payload_too_long", preview="x" * 200)
    hr = _HR(handoff_file=fake_path, pointer_text=fake_pointer, original_size_chars=301)

    with (
        _test_ctx(broker, conns),
        patch("plugins.hermes.tool_shim.validate_send_payload", return_value=vr_fail)
        as mock_validate,
        patch("plugins.hermes.tool_shim.write_handoff", return_value=hr) as mock_write,
    ):
        result = await shim.send_message(f"#{_TARGET_ID}", oversize_payload)

    mock_validate.assert_called_once_with(oversize_payload)
    mock_write.assert_called_once_with(
        oversize_payload,
        sender_id=str(_CALLER_ID),
        recipient_id=str(_TARGET_ID),
    )
    assert result == {
        "status": "delivered_via_handoff",
        "handoff_file": str(fake_path),
        "original_size_chars": 301,
        "pointer_delivered_to": str(_TARGET_ID),
    }
    # broker received pointer_text, not original payload
    msgs = list(transport._messages.values())
    assert len(msgs) == 1
    assert msgs[0].content == fake_pointer


@pytest.mark.asyncio
async def test_crlf_payload_triggers_auto_handoff() -> None:
    """CR/LF payload → ok=False (send_payload_has_carriage_returns) → auto-handoff path."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    crlf_payload = "line1\r\nline2"
    fake_path = Path("/home/user/.artemis/handoffs/def456.txt")
    fake_pointer = (
        r"[ARGUS-HANDOFF] file=/home/user/.artemis/handoffs/def456.txt"
        r" size=12 sender=pm-artemis preview=line1\r\nline2"
    )

    vr_fail = _VR(ok=False, reason="send_payload_has_carriage_returns", preview=r"line1\r\nline2")
    hr = _HR(handoff_file=fake_path, pointer_text=fake_pointer, original_size_chars=12)

    with (
        _test_ctx(broker, conns),
        patch("plugins.hermes.tool_shim.validate_send_payload", return_value=vr_fail),
        patch("plugins.hermes.tool_shim.write_handoff", return_value=hr) as mock_write,
    ):
        result = await shim.send_message(f"#{_TARGET_ID}", crlf_payload)

    mock_write.assert_called_once_with(
        crlf_payload, sender_id=str(_CALLER_ID), recipient_id=str(_TARGET_ID)
    )
    assert result["status"] == "delivered_via_handoff"
    assert result["handoff_file"] == str(fake_path)
    assert result["original_size_chars"] == 12
    assert result["pointer_delivered_to"] == str(_TARGET_ID)
    msgs = list(transport._messages.values())
    assert len(msgs) == 1
    assert msgs[0].content == fake_pointer


@pytest.mark.asyncio
async def test_clean_payload_skips_handoff() -> None:
    """≤300-char clean payload → ok=True → existing broker.send, no handoff, no sender_notice."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    clean_payload = "hello world"
    vr_ok = _VR(ok=True, reason=None, preview="hello world")

    with (
        _test_ctx(broker, conns),
        patch("plugins.hermes.tool_shim.validate_send_payload", return_value=vr_ok)
        as mock_validate,
        patch("plugins.hermes.tool_shim.write_handoff") as mock_write,
    ):
        result = await shim.send_message(f"#{_TARGET_ID}", clean_payload)

    mock_validate.assert_called_once_with(clean_payload)
    mock_write.assert_not_called()
    # Original broker result shape (has msg_id), NOT sender_notice dict
    assert "msg_id" in result
    assert result.get("status") != "delivered_via_handoff"
    msgs = list(transport._messages.values())
    assert len(msgs) == 1
    assert msgs[0].content == clean_payload


# ---------------------------------------------------------------------------
# Revert-prove: mutation removes `if not vr.ok:` branch → this test must fail
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_oversize_revert_prove_non_vacuous() -> None:
    """REVERT-PROVE: this test MUST fail if the `if not vr.ok:` handoff branch is removed.

    Mutation: remove the handoff branch so broker.send always receives raw payload.
    Under mutation: result lacks sender_notice keys; broker receives oversize payload.
    """
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    oversize_payload = "x" * 301
    fake_path = Path("/home/user/.artemis/handoffs/rp123.txt")
    fake_pointer = (
        "[ARGUS-HANDOFF] file=/home/user/.artemis/handoffs/rp123.txt"
        " size=301 sender=pm-artemis preview=" + "x" * 50
    )

    vr_fail = _VR(ok=False, reason="send_payload_too_long", preview="x" * 200)
    hr = _HR(handoff_file=fake_path, pointer_text=fake_pointer, original_size_chars=301)

    with (
        _test_ctx(broker, conns),
        patch("plugins.hermes.tool_shim.validate_send_payload", return_value=vr_fail),
        patch("plugins.hermes.tool_shim.write_handoff", return_value=hr),
    ):
        result = await shim.send_message(f"#{_TARGET_ID}", oversize_payload)

    # Under mutation (no handoff branch): result is msg_id dict, not sender_notice
    assert result.get("status") == "delivered_via_handoff", (
        f"REVERT-PROVE TRIGGERED: oversize payload bypassed handoff. Got: {result}"
    )
    # Under mutation: broker receives raw oversize payload, not pointer_text
    msgs = list(transport._messages.values())
    assert len(msgs) == 1
    assert msgs[0].content == fake_pointer, (
        f"REVERT-PROVE TRIGGERED: broker got raw payload instead of pointer_text. "
        f"Got content len={len(msgs[0].content)!r}, expected pointer."
    )


# ---------------------------------------------------------------------------
# Integration test (requires real TL-Argus artemis.send_keys.{validator,handoff})
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.skipif(not _HAS_REAL_SEND_KEYS, reason="requires TL-Argus argus.send_keys package")
async def test_integration_auto_handoff_e2e() -> None:
    """End-to-end: real validate_send_payload + write_handoff; oversize → file + pointer."""
    transport = FakeHermesTransport()
    broker = HermesBrokerClient(transport)
    conns = _make_conns()

    oversize_payload = "A" * 350

    with _test_ctx(broker, conns):
        result = await shim.send_message(f"#{_TARGET_ID}", oversize_payload)

    assert result.get("status") == "delivered_via_handoff"
    assert isinstance(result.get("handoff_file"), str)
    assert result["original_size_chars"] == 350
    assert isinstance(result.get("pointer_delivered_to"), str)

    handoff_path = Path(result["handoff_file"])
    assert handoff_path.exists(), f"Handoff file not written: {handoff_path}"
    content = handoff_path.read_text()
    # FILE stores the verbatim payload (per write_handoff: handoff_file.write_text(payload));
    # the [ARGUS-HANDOFF] marker appears only in the DELIVERED message (asserted below at line 312).
    assert content == oversize_payload, (
        f"Handoff file must store verbatim payload; got {len(content)} chars, "
        f"first 50: {content[:50]!r}"
    )

    # Broker received the pointer (≤300 chars, not the original 350-char payload)
    msgs = list(transport._messages.values())
    assert len(msgs) == 1
    delivered = msgs[0].content
    assert len(delivered) <= 300, f"Pointer exceeds 300 chars: {len(delivered)}"
    assert "[ARGUS-HANDOFF]" in delivered
