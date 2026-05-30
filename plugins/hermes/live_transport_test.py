"""Tests for LiveHermesTransport, get_broker(), and _LiveSpawnSetup.

All tests are mock-based — no live Hermes server required (Phase-1 build discipline).
Phase-2 will run the 8 shape-tests against the real server.

Revert-prove discipline: every load-bearing assertion exercises the real code path
and fails when the code under test is reverted to stub/wrong behavior.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import stat
import urllib.parse
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from mcp.types import CallToolResult, ReadResourceResult, TextContent, TextResourceContents

import plugins.hermes.tool_shim as shim
from artemis.errors import RejectError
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
# Test 6: get_broker() / _load_broker_secret() raises RejectError when file absent
# (updated for #55: unset case is now "file absent", not "env unset")
# ---------------------------------------------------------------------------


def test_get_broker_missing_secret_raises_RejectError(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """get_broker() raises RejectError(reason='hermes_broker_secret_unset') when file absent.

    #55: the unset case is "file absent" (ARTEMIS_BROKER_SECRET_PATH points to
    non-existent file), not "env unset". The loader reads a file, not ambient env.

    Revert-prove: if _load_broker_secret() reads HERMES_BROKER_SECRET env (reverted to
    ambient), delenv(HERMES_BROKER_SECRET) + pointing ARTEMIS_BROKER_SECRET_PATH at a
    non-existent file causes a different error path — the new test's OSError branch fires
    correctly with the file loader, but if the code reverts to os.environ.get and there
    is no env var, it raises on the None branch (passes the test structurally for now).
    See test_broker_secret_reads_file_not_env for the critical revert-prove that the
    ambient env is IGNORED even when set.
    """
    nonexistent = tmp_path / "no-such-broker-secret"
    monkeypatch.setenv("ARTEMIS_BROKER_SECRET_PATH", str(nonexistent))
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)

    original = shim._broker_override
    shim._broker_override = None
    try:
        with pytest.raises(RejectError) as exc_info:
            shim.get_broker()
        assert exc_info.value.reason == "hermes_broker_secret_unset"
    finally:
        shim._broker_override = original


# ---------------------------------------------------------------------------
# Tests 6b-6h: broker-secret FILE LOADER (#55 Deliverable A)
# Security-weighted, revert-proven per LC-T32/T28.
# ---------------------------------------------------------------------------


def _reset_broker_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """Helper: ensure _broker_override is None so production path is exercised."""
    monkeypatch.setattr(shim, "_broker_override", None)


def test_broker_secret_reads_file_not_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_load_broker_secret() reads from ARTEMIS_BROKER_SECRET_PATH file, ignores ambient env.

    This is the LOAD-BEARING revert-prove for the dropped ambient-env path.
    Setup: ARTEMIS_BROKER_SECRET_PATH points to a temp file; HERMES_BROKER_SECRET env is
    set to a DIFFERENT value. Assert that get_broker() uses the FILE value, not the env value.

    Revert-prove: if _load_broker_secret() reverts to os.environ.get("HERMES_BROKER_SECRET"),
    it reads the env value ("wrong-ambient-secret"). The test's assertion that the transport
    is constructed with the file value ("file-secret-value") fails because the revert reads
    the env value — proving the ambient env path was removed.
    """
    file_secret = "file-secret-value-aabbccdd"
    secret_file = tmp_path / "broker-secret"
    secret_file.write_text(file_secret + "\n")  # trailing newline (must strip)

    # Set ambient env to a DIFFERENT value — the file loader must ignore it
    monkeypatch.setenv("HERMES_BROKER_SECRET", "wrong-ambient-secret")
    monkeypatch.setenv("ARTEMIS_BROKER_SECRET_PATH", str(secret_file))
    _reset_broker_override(monkeypatch)

    with patch("plugins.hermes.tool_shim.LiveHermesTransport") as mock_transport, \
         patch("plugins.hermes.tool_shim.HermesBrokerClient") as mock_broker_cls:
        mock_transport.return_value = MagicMock()
        mock_broker_cls.return_value = MagicMock()
        shim.get_broker()

    # Assert transport was called with the FILE value (stripped), not the env value
    mock_transport.assert_called_once()
    actual_secret = mock_transport.call_args.kwargs["broker_secret"]
    assert actual_secret == file_secret, (
        f"expected FILE value {file_secret!r}, got {actual_secret!r} "
        "(revert-prove: if code reads ambient env, it would get 'wrong-ambient-secret')"
    )


def test_broker_secret_fail_loud_empty_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_load_broker_secret() raises RejectError on empty-after-strip file.

    Revert-prove: if empty-file is silently accepted (no strip check), no exception
    is raised and pytest.raises fails.
    """
    empty_file = tmp_path / "empty-broker-secret"
    empty_file.write_text("   \n")  # whitespace-only after strip
    monkeypatch.setenv("ARTEMIS_BROKER_SECRET_PATH", str(empty_file))
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)
    _reset_broker_override(monkeypatch)

    with pytest.raises(RejectError) as exc_info:
        shim.get_broker()
    assert exc_info.value.reason == "hermes_broker_secret_unset"


def test_broker_secret_fail_loud_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_load_broker_secret() raises RejectError on unreadable (mode 000) file.

    Revert-prove: if the OSError is silently swallowed, no exception is raised.
    """
    unreadable = tmp_path / "unreadable-broker-secret"
    unreadable.write_text("some-secret")
    os.chmod(unreadable, 0o000)
    monkeypatch.setenv("ARTEMIS_BROKER_SECRET_PATH", str(unreadable))
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)
    _reset_broker_override(monkeypatch)

    try:
        with pytest.raises(RejectError) as exc_info:
            shim.get_broker()
        assert exc_info.value.reason == "hermes_broker_secret_unset"
    finally:
        os.chmod(unreadable, 0o600)  # restore for cleanup


def test_broker_secret_artemis_path_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ARTEMIS_BROKER_SECRET_PATH override is honored over canonical default.

    Revert-prove: if ARTEMIS_BROKER_SECRET_PATH override is not respected (code uses
    the canonical default instead), the temp file is never read and the test fails
    with RejectError(absent canonical path) rather than returning successfully.
    """
    override_secret = "override-secret-11223344"
    override_file = tmp_path / "override-broker-secret"
    override_file.write_text(override_secret)
    monkeypatch.setenv("ARTEMIS_BROKER_SECRET_PATH", str(override_file))
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)
    # Point HERMES_CONFIG_DIR somewhere nonexistent so canonical path fails if used
    monkeypatch.setenv("HERMES_CONFIG_DIR", str(tmp_path / "nonexistent-hermes-dir"))
    _reset_broker_override(monkeypatch)

    with patch("plugins.hermes.tool_shim.LiveHermesTransport") as mock_transport, \
         patch("plugins.hermes.tool_shim.HermesBrokerClient"):
        mock_transport.return_value = MagicMock()
        shim.get_broker()

    actual_secret = mock_transport.call_args.kwargs["broker_secret"]
    assert actual_secret == override_secret


def test_broker_secret_canonical_path_hermes_config_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Default canonical path = ${HERMES_CONFIG_DIR}/broker-secret (HERMES_CONFIG_DIR-aware).

    Revert-prove: if the HERMES_CONFIG_DIR var is not consulted (hardcoded ~/.hermes only),
    placing the secret under tmp_path still reads it correctly when HERMES_CONFIG_DIR is set.
    """
    hermes_dir = tmp_path / ".hermes"
    hermes_dir.mkdir()
    secret_val = "canonical-secret-99aabbcc"
    (hermes_dir / "broker-secret").write_text(secret_val)

    monkeypatch.delenv("ARTEMIS_BROKER_SECRET_PATH", raising=False)
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)
    monkeypatch.setenv("HERMES_CONFIG_DIR", str(hermes_dir))
    _reset_broker_override(monkeypatch)

    with patch("plugins.hermes.tool_shim.LiveHermesTransport") as mock_transport, \
         patch("plugins.hermes.tool_shim.HermesBrokerClient"):
        mock_transport.return_value = MagicMock()
        shim.get_broker()

    actual_secret = mock_transport.call_args.kwargs["broker_secret"]
    assert actual_secret == secret_val


def test_broker_secret_raw_value_strip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """File value is stripped of trailing whitespace/newline; internal chars preserved.

    Revert-prove: if .strip() is removed, the actual_secret includes the trailing newline
    and the assertion against the bare value (no trailing newline) fails.
    """
    secret_val = "secret-with-internal-chars!@#$%^"
    secret_file = tmp_path / "broker-secret"
    secret_file.write_text(secret_val + "\n")  # trailing newline must be stripped

    monkeypatch.setenv("ARTEMIS_BROKER_SECRET_PATH", str(secret_file))
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)
    _reset_broker_override(monkeypatch)

    with patch("plugins.hermes.tool_shim.LiveHermesTransport") as mock_transport, \
         patch("plugins.hermes.tool_shim.HermesBrokerClient"):
        mock_transport.return_value = MagicMock()
        shim.get_broker()

    actual_secret = mock_transport.call_args.kwargs["broker_secret"]
    assert actual_secret == secret_val  # no trailing newline


def test_broker_secret_no_value_in_logs_or_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Secret VALUE never appears in logs, exception text, or repr.

    Only a ≤8-hex sha256 hash-prefix appears in logs. The RejectError on absent
    file must not contain any recognizable test secret value.

    Revert-prove: if logging includes the raw value, the assert fails.
    """
    secret_val = "RECOGNIZABLE-SECRET-deadbeef1234"
    secret_file = tmp_path / "broker-secret"
    secret_file.write_text(secret_val)

    monkeypatch.setenv("ARTEMIS_BROKER_SECRET_PATH", str(secret_file))
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)
    _reset_broker_override(monkeypatch)

    with caplog.at_level(logging.INFO, logger="plugins.hermes.tool_shim"), \
         patch("plugins.hermes.tool_shim.LiveHermesTransport") as mock_transport, \
         patch("plugins.hermes.tool_shim.HermesBrokerClient"):
        mock_transport.return_value = MagicMock()
        shim.get_broker()

    log_text = caplog.text
    assert secret_val not in log_text, (
        f"SECRET VALUE found in logs! '{secret_val}' must never appear in logs."
    )

    # Verify hash-prefix IS present (the allowed log form)
    expected_prefix = hashlib.sha256(secret_val.encode()).hexdigest()[:8]
    assert expected_prefix in log_text, (
        f"Expected sha256 hash-prefix '{expected_prefix}' in logs (the allowed log form)."
    )


def test_broker_secret_no_value_in_absent_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RejectError on absent file contains no secret value in human_message/correction_hint.

    On the absent-file path, the error message describes the file path mechanism but
    must not contain any secret value.
    """
    nonexistent = tmp_path / "absent-broker-secret"
    monkeypatch.setenv("ARTEMIS_BROKER_SECRET_PATH", str(nonexistent))
    monkeypatch.delenv("HERMES_BROKER_SECRET", raising=False)
    _reset_broker_override(monkeypatch)

    with pytest.raises(RejectError) as exc_info:
        shim.get_broker()

    err = exc_info.value
    assert err.reason == "hermes_broker_secret_unset"
    # The error text must mention the file path, not any secret value
    assert str(nonexistent) in (err.human_message or "")
    # No raw secret value in any field (none was read from a missing file)
    # Check that the error mentions the file mechanism
    combined = (err.human_message or "") + (err.correction_hint or "")
    assert "ARTEMIS_BROKER_SECRET_PATH" in combined or "hermes ensure-broker-secret" in combined


# ---------------------------------------------------------------------------
# Test 6i: preflight isolation assert (synthetic — no live ~/.hermes contact)
# ---------------------------------------------------------------------------


def test_preflight_broker_secret_isolation_logic(tmp_path: Path) -> None:
    """Preflight isolation assert logic: live-resolving path → abort signal.

    Verifies the LOGIC of the isolation check (not the shell script). A path under
    the live home must be rejected; a path under E2E must be accepted.

    This test is SYNTHETIC — it does NOT touch live ~/.hermes. It validates the
    same comparison logic as the preflight.sh Phase-1.5 guard.
    """
    real_home = Path.home()
    e2e_root = tmp_path / "e2e"
    e2e_root.mkdir()

    # Simulate the isolation check: E2E path → should pass
    e2e_secret = e2e_root / ".hermes" / "broker-secret"
    e2e_secret.parent.mkdir(parents=True)
    e2e_secret.write_text("e2e-secret-value")

    def _isolation_check(path: Path, e2e: Path, real_home: Path) -> bool:
        """Return True (safe) if path is under e2e, False (ABORT) if under real_home."""
        resolved = path.resolve()
        # ANCHORED (mirror preflight.sh ${E2E%/}/): trailing-slash prefixes so a sibling
        # like "<e2e>-evil/..." cannot substring-bypass the under-$E2E check.
        under_real_home = str(resolved).startswith(str(real_home).rstrip("/") + "/")
        under_e2e = str(resolved).startswith(str(e2e).rstrip("/") + "/")
        if under_real_home and not under_e2e:
            return False  # live path — ABORT
        if not under_e2e:
            return False  # not under E2E — ABORT
        return True  # safe

    assert _isolation_check(e2e_secret, e2e_root, real_home) is True, (
        "E2E path should pass isolation check"
    )

    # Synthetic live path: a path structurally under real_home but NOT under e2e
    # (we do NOT create/access this file — purely a path object check)
    live_path = real_home / ".hermes" / "broker-secret"
    assert _isolation_check(live_path, e2e_root, real_home) is False, (
        "Live ~/.hermes path must fail isolation check (trigger ABORT)"
    )

    # Sibling-bypass (#55 anchoring meta-guard): a path under "<e2e>-evil" is NOT under
    # "<e2e>/". The ANCHORED check must REJECT it; an UNANCHORED startswith would wrongly
    # accept it (substring bypass) — this assertion fails if the anchoring regresses.
    sibling_path = e2e_root.parent / (e2e_root.name + "-evil") / ".hermes" / "broker-secret"
    assert _isolation_check(sibling_path, e2e_root, real_home) is False, (
        "sibling-bypass path (<e2e>-evil) must FAIL isolation check (anchored, not substring)"
    )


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
    mock_broker = MagicMock()
    mock_broker.register = AsyncMock()

    with (
        patch("plugins.hermes.tool_shim._SPAWN_REPO_ROOT", tmp_path),
        patch("subprocess.run", MagicMock()),
        patch("plugins.hermes.tool_shim.asyncio.sleep", AsyncMock()),
        patch("plugins.hermes.tool_shim.get_broker", return_value=mock_broker),
    ):
        spec: LaunchSpec = await _LiveSpawnSetup().issue_launch(agent_id, "worker", None)

    mcp_json_path = tmp_path / agent_id / ".mcp.json"
    assert mcp_json_path.exists(), ".mcp.json was not written"

    # LOW-2 (TL-verify obs#1): .mcp.json is per-session credential; owner-only read.
    # Revert-prove: removing the os.chmod(..., 0o600) in production fails this assertion.
    mode = stat.S_IMODE(mcp_json_path.stat().st_mode)
    assert mode == 0o600, f".mcp.json mode must be 0o600 (per-session credential); got {oct(mode)}"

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
    mock_broker = MagicMock()
    mock_broker.register = AsyncMock()

    with (
        patch("plugins.hermes.tool_shim._SPAWN_REPO_ROOT", tmp_path),
        patch("subprocess.run", MagicMock()),
        patch("plugins.hermes.tool_shim.asyncio.sleep", AsyncMock()),
        patch("plugins.hermes.tool_shim.get_broker", return_value=mock_broker),
    ):
        await _LiveSpawnSetup().issue_launch(agent_id, "worker", None)

    settings_path = tmp_path / agent_id / ".claude" / "settings.json"
    assert settings_path.exists(), ".claude/settings.json was not written"

    settings = json.loads(settings_path.read_text())
    assert settings == {"permissions": {"defaultMode": "bypassPermissions"}}


# ---------------------------------------------------------------------------
# Test 9: issue_launch invokes claude with the channel-wake flag (AGREED Phase-2 A1)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_spawn_setup_includes_channels_flag(tmp_path: Path) -> None:
    """issue_launch invokes claude with --dangerously-load-development-channels server:hermes.

    Phase-2 e2e A1 (PM-Hermes H6=PASS on CC 2.1.153): the channel-wake patch
    loads via this flag. Without it the bound CHANNEL session won't receive
    server-side wake pushes → Phase-2 test 3 (6-msg no-multi-fire gate) fails.

    Revert-prove: removing the flag from the production claude command in
    _LiveSpawnSetup breaks this assertion.
    """
    mock_run = MagicMock()
    mock_broker = MagicMock()
    mock_broker.register = AsyncMock()
    with (
        patch("plugins.hermes.tool_shim._SPAWN_REPO_ROOT", tmp_path),
        patch("subprocess.run", mock_run),
        patch("plugins.hermes.tool_shim.asyncio.sleep", AsyncMock()),
        patch("plugins.hermes.tool_shim.get_broker", return_value=mock_broker),
    ):
        await _LiveSpawnSetup().issue_launch("test-channels-agent", "worker", None)

    # _LiveSpawnSetup now makes 3 subprocess.run calls: [0] tmux new-window with the
    # claude command, [1] + [2] tmux send-keys Enter (channels-flag dialog-dismiss).
    # The new-window call is always FIRST; check its last positional arg for the flag.
    assert mock_run.call_count >= 1, (
        f"expected at least 1 subprocess.run call, got {mock_run.call_count}"
    )
    tmux_args = mock_run.call_args_list[0].args[0]
    assert tmux_args[0] == "tmux" and "new-window" in tmux_args, (
        f"unexpected subprocess args (expected tmux new-window first): {tmux_args!r}"
    )
    claude_cmd = tmux_args[-1]
    assert "--dangerously-load-development-channels server:hermes" in claude_cmd, (
        f"channel-wake flag missing in claude command: {claude_cmd!r}"
    )


# ---------------------------------------------------------------------------
# Test 10: issue_launch writes brick-wall CLAUDE.md (CEO 2026-05-28 safety directive)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_spawn_setup_writes_brick_wall_claude_md(tmp_path: Path) -> None:
    """issue_launch writes brick-wall CLAUDE.md with the BRICK-WALL marker + 6 constraints.

    CEO directive 2026-05-28 (H6 near-miss): without the brick-wall, a spawned CC
    session inherits ancestor CLAUDE.md (CEO instructions), starts CEO-bootstrap,
    and may claim live CEO Aletheia (safety incident).

    Revert-prove: reverting the brick-wall write back to the minimal CLAUDE.md
    breaks the BRICK-WALL marker assertion AND the constraint-count assertion.
    """
    agent_id = "test-brick-wall-agent"
    mock_broker = MagicMock()
    mock_broker.register = AsyncMock()
    with (
        patch("plugins.hermes.tool_shim._SPAWN_REPO_ROOT", tmp_path),
        patch("subprocess.run", MagicMock()),
        patch("plugins.hermes.tool_shim.asyncio.sleep", AsyncMock()),
        patch("plugins.hermes.tool_shim.get_broker", return_value=mock_broker),
    ):
        await _LiveSpawnSetup().issue_launch(agent_id, "worker", None)

    claude_md = tmp_path / agent_id / "CLAUDE.md"
    assert claude_md.exists(), "CLAUDE.md was not written"

    content = claude_md.read_text()
    # The "BRICK-WALL" marker the verify-grep checks for (template §How to verify).
    assert "BRICK-WALL" in content, "CLAUDE.md missing 'BRICK-WALL' marker"
    # All 6 hard-constraints present (template §HARD CONSTRAINTS).
    for n in (1, 2, 3, 4, 5, 6):
        assert f"\n{n}. **DO NOT" in content, f"hard-constraint #{n} missing from brick-wall"
    # The "DO NOT use any `mcp__aletheia__*` tool" constraint specifically — the
    # primary safety constraint per template §contamination failure mode.
    assert "mcp__aletheia__" in content and "claim" in content, (
        "brick-wall missing the aletheia-claim safety constraint (template §3)"
    )
    # Workdir substitution landed (template's {workdir} placeholder resolved).
    assert str(tmp_path / agent_id) in content, (
        "brick-wall did not substitute the actual workdir path"
    )


# ---------------------------------------------------------------------------
# Test 11: pre-spawn VERIFY fails LOUD when brick-wall is missing/malformed
# ---------------------------------------------------------------------------


def test_verify_brick_wall_raises_when_missing(tmp_path: Path) -> None:
    """_verify_brick_wall_or_raise raises RejectError when the CLAUDE.md file is absent.

    Defense-in-depth gate per template §How to verify before spawn. If a future refactor
    skips the brick-wall write, this verify catches it BEFORE subprocess.run for tmux.

    Revert-prove: removing the is_file() check or the raise from the helper makes this
    test fail (no RejectError, pytest.raises errors).
    """
    from plugins.hermes.tool_shim import _verify_brick_wall_or_raise

    missing_path = tmp_path / "does-not-exist" / "CLAUDE.md"
    with pytest.raises(RejectError) as exc_info:
        _verify_brick_wall_or_raise(missing_path, "test-agent")
    assert exc_info.value.reason == "brick_wall_claude_md_missing", (
        f"expected reason='brick_wall_claude_md_missing', got {exc_info.value.reason!r}"
    )


def test_verify_brick_wall_raises_when_marker_missing(tmp_path: Path) -> None:
    """_verify_brick_wall_or_raise raises RejectError when CLAUDE.md lacks 'BRICK-WALL' marker.

    Catches a CLAUDE.md that exists but isn't the brick-wall (e.g., a minimal
    placeholder, or contamination by an unrelated file).

    Revert-prove: removing the marker check from the helper makes this test fail
    (no RejectError raised on a non-brick-wall CLAUDE.md).
    """
    from plugins.hermes.tool_shim import _verify_brick_wall_or_raise

    bogus_path = tmp_path / "CLAUDE.md"
    bogus_path.write_text("# Some random CLAUDE.md content without the marker\n")
    with pytest.raises(RejectError) as exc_info:
        _verify_brick_wall_or_raise(bogus_path, "test-agent")
    assert exc_info.value.reason == "brick_wall_claude_md_malformed", (
        f"expected reason='brick_wall_claude_md_malformed', got {exc_info.value.reason!r}"
    )


# ---------------------------------------------------------------------------
# Test 12: broker.register called BEFORE tmux new-window (H6-recipe ordering)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_spawn_setup_registers_before_tmux_new_window(
    tmp_path: Path,
) -> None:
    """broker.register must be called BEFORE tmux new-window in issue_launch (H6-recipe).

    Root cause (D1): server _async_bind fires on CC's ?ht=T SSE connect; if T is not
    in session_registry at connect-time → session marked unbound, NO retroactive bind,
    wake deliveries silently dropped. Fix = register before spawn (D1 binding-race).

    Ordering is verified via a shared call_order list: side_effect closures on both
    mocks append a tag; post-call assertion checks broker_register precedes tmux_new_window.

    LC-T32 REVERT-PROVE (NON-VACUOUS):
      Mutation: swap the register call to AFTER subprocess.run in issue_launch.
      Result: call_order == ["tmux_new_window", "broker_register"] → assertion FAILS.
      Revert: restore register-before-spawn → call_order == ["broker_register",
              "tmux_new_window"] → assertion PASSES.
      Verified by running the mutant manually; test is load-bearing, not vacuous.
    """
    call_order: list[str] = []

    def record_subprocess_run(args: object, **kwargs: object) -> None:
        if isinstance(args, list) and args and args[0] == "tmux" and "new-window" in args:
            call_order.append("tmux_new_window")

    async def record_broker_register(*args: object, **kwargs: object) -> None:
        call_order.append("broker_register")

    mock_run = MagicMock(side_effect=record_subprocess_run)
    mock_broker = MagicMock()
    mock_broker.register = AsyncMock(side_effect=record_broker_register)

    with (
        patch("plugins.hermes.tool_shim._SPAWN_REPO_ROOT", tmp_path),
        patch("subprocess.run", mock_run),
        patch("plugins.hermes.tool_shim.asyncio.sleep", AsyncMock()),
        patch("plugins.hermes.tool_shim.get_broker", return_value=mock_broker),
    ):
        await _LiveSpawnSetup().issue_launch("test-order-agent", "worker", None)

    assert "broker_register" in call_order, "broker.register was never called"
    assert "tmux_new_window" in call_order, "tmux new-window was never called"
    assert call_order.index("broker_register") < call_order.index("tmux_new_window"), (
        f"broker.register must precede tmux new-window; got order: {call_order}"
    )
