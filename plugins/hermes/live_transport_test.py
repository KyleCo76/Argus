"""Tests for LiveHermesTransport, get_broker(), and _LiveSpawnSetup.

All tests are mock-based — no live Hermes server required (Phase-1 build discipline).
Phase-2 will run the 8 shape-tests against the real server.

Revert-prove discipline: every load-bearing assertion exercises the real code path
and fails when the code under test is reverted to stub/wrong behavior.
"""
from __future__ import annotations

import json
import urllib.parse
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from mcp.types import CallToolResult, ReadResourceResult, TextContent, TextResourceContents

import plugins.hermes.tool_shim as shim
from argus.errors import RejectError
from plugins.hermes.hermes_client import LiveHermesTransport
from plugins.hermes.tool_shim import LaunchSpec, _LiveSpawnSetup

# ---------------------------------------------------------------------------
# Mock helpers
# ---------------------------------------------------------------------------


def _make_transport_mocks(
    call_tool_result: CallToolResult | None = None,
    read_resource_result: ReadResourceResult | None = None,
) -> tuple[MagicMock, MagicMock, MagicMock]:
    """Return (mock_shttp_fn, mock_session_cls, mock_session) with wired async CMs."""
    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    mock_session.initialize = AsyncMock()
    if call_tool_result is not None:
        mock_session.call_tool = AsyncMock(return_value=call_tool_result)
    if read_resource_result is not None:
        mock_session.read_resource = AsyncMock(return_value=read_resource_result)

    mock_session_cls = MagicMock(return_value=mock_session)

    fake_streams = (MagicMock(), MagicMock(), MagicMock())
    mock_shttp_ctx = MagicMock()
    mock_shttp_ctx.__aenter__ = AsyncMock(return_value=fake_streams)
    mock_shttp_ctx.__aexit__ = AsyncMock(return_value=False)
    mock_shttp_fn = MagicMock(return_value=mock_shttp_ctx)

    return mock_shttp_fn, mock_session_cls, mock_session


# ---------------------------------------------------------------------------
# Test 1: constructor passes X-Hermes-Broker header to streamablehttp_client
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_transport_constructs_with_header() -> None:
    """streamablehttp_client is called with headers={"X-Hermes-Broker": secret}.

    Revert-prove: removing the headers kwarg from streamablehttp_client call makes
    the assertion on mock_shttp_fn.call_args fail (no 'headers' in kwargs).
    """
    secret = "test-secret-abc"
    result = CallToolResult(
        isError=False,
        content=[],
        structuredContent={
            "msg_id": "m1",
            "send_state": "ack",
            "seq": 1,
            "recipient_uuid": "r-id",
            "ts": 1.0,
        },
    )
    mock_shttp_fn, mock_session_cls, _ = _make_transport_mocks(call_tool_result=result)

    transport = LiveHermesTransport(base_url="http://127.0.0.1:9876/mcp", broker_secret=secret)
    with (
        patch("plugins.hermes.hermes_client.streamablehttp_client", mock_shttp_fn),
        patch("plugins.hermes.hermes_client.ClientSession", mock_session_cls),
    ):
        await transport.transport_send("s-id", "r-id", "hello")

    mock_shttp_fn.assert_called_once()
    _, kwargs = mock_shttp_fn.call_args
    assert kwargs.get("headers") == {"X-Hermes-Broker": secret}


# ---------------------------------------------------------------------------
# Test 2: transport_send returns dict on success
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_transport_send_returns_dict() -> None:
    """transport_send returns the result dict from structuredContent on success.

    Revert-prove: if structuredContent is not used (e.g., tool returns isError=True),
    or if transport_send raised instead of returning, this assertion fails.
    """
    expected = {
        "msg_id": "abc123",
        "send_state": "ack",
        "seq": 7,
        "recipient_uuid": "r-uuid",
        "ts": 1234567890.0,
    }
    result = CallToolResult(isError=False, content=[], structuredContent=expected)
    mock_shttp_fn, mock_session_cls, _ = _make_transport_mocks(call_tool_result=result)

    transport = LiveHermesTransport(base_url="http://127.0.0.1:9876/mcp", broker_secret="s")
    with (
        patch("plugins.hermes.hermes_client.streamablehttp_client", mock_shttp_fn),
        patch("plugins.hermes.hermes_client.ClientSession", mock_session_cls),
    ):
        data = await transport.transport_send("sender-id", "r-uuid", "payload")

    assert data == expected


# ---------------------------------------------------------------------------
# Test 3: transport_send raises RejectError when isError=True
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_transport_send_isError_raises_RejectError() -> None:
    """transport_send raises RejectError(reason='hermes_tool_error') on isError=True.

    Revert-prove: if isError is not checked (or silently returned), no RejectError
    is raised and pytest.raises fails.
    """
    server_err_text = "some_server_reason"
    result = CallToolResult(
        isError=True,
        content=[TextContent(type="text", text=server_err_text)],
    )
    mock_shttp_fn, mock_session_cls, _ = _make_transport_mocks(call_tool_result=result)

    transport = LiveHermesTransport(base_url="http://127.0.0.1:9876/mcp", broker_secret="s")
    with (
        patch("plugins.hermes.hermes_client.streamablehttp_client", mock_shttp_fn),
        patch("plugins.hermes.hermes_client.ClientSession", mock_session_cls),
        pytest.raises(RejectError) as exc_info,
    ):
        await transport.transport_send("sender-id", "r-uuid", "payload")

    err = exc_info.value
    assert err.reason == "hermes_tool_error"
    assert server_err_text in err.human_message


# ---------------------------------------------------------------------------
# Test 4: transport_view_inbox unwraps the {rows, count} wrapper
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_transport_view_inbox_unwraps_wrapper() -> None:
    """transport_view_inbox returns a bare list[dict] unwrapped from the {rows,count} wrapper.

    Revert-prove: if _read_resource returned data["rows"] is replaced with [data] (the
    wrapper as-is, not unwrapped), the assertion on length-2 fails (list would have 1 item).
    """
    row1 = {"msg_id": "m1", "sender_uuid": "s1", "recipient_uuid": "r1",
            "preview": "hi", "seq": 1, "ts": 1.0, "read_state": "unread"}
    row2 = {"msg_id": "m2", "sender_uuid": "s2", "recipient_uuid": "r1",
            "preview": "bye", "seq": 2, "ts": 2.0, "read_state": "unread"}
    wrapper = {"hermes_id": "r1", "state": "unread", "rows": [row1, row2], "count": 2}

    resource_result = ReadResourceResult(
        contents=[TextResourceContents(uri="hermes://inbox/r1", text=json.dumps(wrapper))]  # type: ignore[arg-type]
    )
    mock_shttp_fn, mock_session_cls, _ = _make_transport_mocks(
        read_resource_result=resource_result
    )

    transport = LiveHermesTransport(base_url="http://127.0.0.1:9876/mcp", broker_secret="s")
    with (
        patch("plugins.hermes.hermes_client.streamablehttp_client", mock_shttp_fn),
        patch("plugins.hermes.hermes_client.ClientSession", mock_session_cls),
    ):
        rows = await transport.transport_view_inbox("r1", "unread", 50, None)

    assert isinstance(rows, list)
    assert len(rows) == 2
    assert rows[0]["msg_id"] == "m1"
    assert rows[1]["msg_id"] == "m2"


# ---------------------------------------------------------------------------
# Test 5: blank broker_secret rejected at construction
# ---------------------------------------------------------------------------


def test_live_transport_broker_secret_blank_rejects_at_construction() -> None:
    """LiveHermesTransport(base_url=..., broker_secret='') raises RejectError at construction.

    Revert-prove: removing the blank-secret check makes construction succeed and
    pytest.raises fails (no exception raised).
    """
    with pytest.raises(RejectError) as exc_info:
        LiveHermesTransport(base_url="http://127.0.0.1:9876/mcp", broker_secret="")
    err = exc_info.value
    assert err.reason == "hermes_broker_secret_blank"

    # Whitespace-only is also rejected (fail-OPEN guard mirrors BrokerCredential)
    with pytest.raises(RejectError) as exc_info2:
        LiveHermesTransport(base_url="http://127.0.0.1:9876/mcp", broker_secret="   ")
    assert exc_info2.value.reason == "hermes_broker_secret_blank"


# ---------------------------------------------------------------------------
# Test 6: get_broker() raises RejectError when HERMES_BROKER_SECRET is absent
# ---------------------------------------------------------------------------


def test_get_broker_missing_secret_raises_RejectError(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_broker() raises RejectError(reason='hermes_broker_secret_unset') with no secret.

    Revert-prove: if get_broker() silently defaulted to '' for the secret, no
    RejectError is raised and pytest.raises fails.
    """
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)
    # Reset override to exercise the production path
    original = shim._broker_override
    shim._broker_override = None
    try:
        with pytest.raises(RejectError) as exc_info:
            shim.get_broker()
        assert exc_info.value.reason == "hermes_broker_secret_unset"
    finally:
        shim._broker_override = original


# ---------------------------------------------------------------------------
# Test 7: single-token invariant — ?ht=T == LaunchSpec.correlation_token
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_spawn_setup_single_token_invariant(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The ?ht= param in .mcp.json equals LaunchSpec.correlation_token (AGREED ask-3).

    This is THE load-bearing test for the silent-no-wake guard: one token T is BOTH
    written into .mcp.json as ?ht=T AND returned as LaunchSpec.correlation_token.
    broker.register(..., T) then resolves identity by the same token.

    Revert-prove: if _LiveSpawnSetup generates two tokens (one for correlation_token,
    a different one for ?ht=), this assertion fails.
    """
    agent_id = "test-spawn-agent"

    with (
        patch("plugins.hermes.tool_shim._SPAWN_REPO_ROOT", tmp_path),
        patch("subprocess.run", MagicMock()),
    ):
        spec: LaunchSpec = await _LiveSpawnSetup().issue_launch(agent_id, "worker", None)

    mcp_json_path = tmp_path / agent_id / ".mcp.json"
    assert mcp_json_path.exists(), ".mcp.json was not written"

    mcp_cfg = json.loads(mcp_json_path.read_text())
    url_with_ht = mcp_cfg["mcpServers"]["hermes"]["url"]

    parsed = urllib.parse.urlparse(url_with_ht)
    qs = urllib.parse.parse_qs(parsed.query)
    ht_value = qs["ht"][0]

    assert ht_value == spec.correlation_token, (
        f"single-token invariant violated: ?ht={ht_value!r} != "
        f"correlation_token={spec.correlation_token!r}"
    )


# ---------------------------------------------------------------------------
# Test 8: issue_launch writes pre-trust settings.json
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_spawn_setup_writes_pre_trust_settings(
    tmp_path: Path,
) -> None:
    """issue_launch writes .claude/settings.json with bypassPermissions (pre-trust pattern).

    Revert-prove: if the settings.json write is removed or the content changes,
    the json.loads assertion fails.
    """
    agent_id = "test-pretrust-agent"

    with (
        patch("plugins.hermes.tool_shim._SPAWN_REPO_ROOT", tmp_path),
        patch("subprocess.run", MagicMock()),
    ):
        await _LiveSpawnSetup().issue_launch(agent_id, "worker", None)

    settings_path = tmp_path / agent_id / ".claude" / "settings.json"
    assert settings_path.exists(), ".claude/settings.json was not written"

    settings = json.loads(settings_path.read_text())
    assert settings == {"permissions": {"defaultMode": "bypassPermissions"}}
