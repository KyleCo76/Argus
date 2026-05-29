"""Bare-Python smoke tests for artemis.daemon.launch_spec_consumer.

Strategy 1 dual-prong: no pytest; bare asyncio.run only.

Run:
    cd /home/claude/Projects/kyle-projects/argus
    .venv/bin/python -m artemis.daemon.launch_spec_consumer_test
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from artemis.daemon.launch_spec_consumer import LaunchSpecConsumer

logging.basicConfig(
    level=logging.DEBUG,
    format="%(levelname)s %(name)s %(message)s",
)


# ============================================================================
# Mock infrastructure
# ============================================================================


class _MockTextContent:
    def __init__(self, text: str) -> None:
        self.text = text
        self.type = "text"


class _MockReadResourceResult:
    def __init__(self, text: str) -> None:
        self.contents = [_MockTextContent(text)]


class _MockSession:
    def __init__(self, return_json: str | None = None, raise_exc: bool = False) -> None:
        self._return_json = return_json
        self._raise_exc = raise_exc
        self.read_resource_count = 0

    async def read_resource(self, uri: Any) -> _MockReadResourceResult:
        self.read_resource_count += 1
        if self._raise_exc:
            raise RuntimeError("Session error")
        if self._return_json is None:
            raise RuntimeError("No return JSON configured")
        return _MockReadResourceResult(self._return_json)


class _MockAggregator:
    def __init__(self, session: _MockSession | None = None) -> None:
        self._sessions: dict[str, Any] = {}
        if session is not None:
            self._sessions["hermes"] = session


class _MockAdminClient:
    def __init__(
        self,
        return_val: dict[str, Any] | None = None,
        raise_exc: bool = False,
    ) -> None:
        self._return_val = return_val
        self._raise_exc = raise_exc

    async def dry_run_launch(
        self,
        agent_id: str,
        role: str,
        parent_id: str = "ceo-1",
        workdir: str | None = None,
    ) -> dict[str, Any]:
        if self._raise_exc:
            raise RuntimeError("Socket error")
        assert self._return_val is not None
        return self._return_val


class _LogCapture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(self.format(record))


def _build_valid_spec_json(**overrides: Any) -> str:
    """Build a JSON string for a valid LaunchSpec."""
    spec: dict[str, Any] = {
        "schema_version": "v1",
        "deprecation_date": None,
        "successor_version": None,
        "identity": None,
        "filesystem": {"workdir": "{workdir}"},
        "tmux": {"session": "claude", "window_template": "{agent_id}"},
        "preconditions": [],
        "token_mint": {
            "command_template": "orchestrator-ctl spawn {agent_id} {role}{parent_arg}",
            "parent_arg_template": " --parent-id {parent_id}",
            "token_jsonpath": "$.token",
            "expiry_seconds": 60,
        },
        "mcp_config": {
            "path_template": "{workdir}/.mcp.json",
            "content_template": {"mcpServers": {}},
        },
        "hooks_config": {
            "path_template": "{workdir}/.claude/settings.local.json",
            "content_template": {"hooks": {}},
            "python_binary_path": "/usr/bin/python3",
        },
        "claude_launch": {
            "base_command": "claude",
            "channel_flag": "--dangerously-load-development-channels",
            "channel_arg": "server:hermes",
            "session_mode": "resume",
            "initial_prompt_inline": False,
        },
        "verification": {
            "wait_seconds_post_launch": 15,
            "check_command": "orchestrator-ctl agent-list",
            "expected_status": "ACTIVE",
        },
    }
    spec.update(overrides)
    return json.dumps(spec)


# ============================================================================
# Cells
# ============================================================================


async def _cell1() -> None:
    """Fetch + parse clean hermes://launch-spec/v1."""
    print("=== Cell 1: fetch + parse clean ===")
    session = _MockSession(return_json=_build_valid_spec_json())
    aggregator = _MockAggregator(session=session)
    admin = _MockAdminClient()
    consumer = LaunchSpecConsumer(aggregator, admin)  # type: ignore[arg-type]

    spec = await consumer.get_launch_spec("v1")

    assert spec is not None, "Expected non-None LaunchSpec"
    assert spec.schema_version == "v1", f"Expected schema_version='v1', got {spec.schema_version!r}"
    assert spec.identity is None, "Expected identity=None (template)"
    print("  PASS: spec returned, schema_version='v1', identity=None")


async def _cell2() -> None:
    """Cache hit returns same object without re-fetch."""
    print("=== Cell 2: cache hit ===")
    session = _MockSession(return_json=_build_valid_spec_json())
    aggregator = _MockAggregator(session=session)
    consumer = LaunchSpecConsumer(aggregator, _MockAdminClient())  # type: ignore[arg-type]

    spec1 = await consumer.get_launch_spec("v1")
    spec2 = await consumer.get_launch_spec("v1")

    assert spec1 is not None and spec2 is not None, "Both fetches must succeed"
    assert spec1 is spec2, "Cache hit must return the same object"
    assert session.read_resource_count == 1, (
        f"read_resource should be called once; got {session.read_resource_count}"
    )
    print(f"  PASS: cache hit confirmed; read_resource_count={session.read_resource_count}")


async def _cell3() -> None:
    """Cache invalidation via _invalidate_cache triggers re-fetch."""
    print("=== Cell 3: cache invalidation ===")
    session = _MockSession(return_json=_build_valid_spec_json())
    aggregator = _MockAggregator(session=session)
    consumer = LaunchSpecConsumer(aggregator, _MockAdminClient())  # type: ignore[arg-type]

    await consumer.get_launch_spec("v1")
    assert session.read_resource_count == 1

    consumer._invalidate_cache()
    await consumer.get_launch_spec("v1")

    assert session.read_resource_count == 2, (
        f"After invalidation, read_resource should be called again; "
        f"got {session.read_resource_count}"
    )
    print(f"  PASS: cache invalidated; read_resource_count={session.read_resource_count}")


async def _cell4() -> None:
    """extra='forbid' enforcement: extra top-level field returns None."""
    print("=== Cell 4: extra='forbid' enforcement ===")
    bad_json = _build_valid_spec_json(hello_world=True)
    session = _MockSession(return_json=bad_json)
    aggregator = _MockAggregator(session=session)

    capture = _LogCapture()
    logging.getLogger("artemis.daemon.launch_spec_consumer").addHandler(capture)
    try:
        consumer = LaunchSpecConsumer(aggregator, _MockAdminClient())  # type: ignore[arg-type]
        result = await consumer.get_launch_spec("v1")
    finally:
        logging.getLogger("artemis.daemon.launch_spec_consumer").removeHandler(capture)

    assert result is None, "Extra field must cause parse failure → None"
    assert any("parse failed" in r for r in capture.records), (
        "Expected 'parse failed' in log"
    )
    print("  PASS: extra field rejected gracefully, None returned, error logged")


async def _cell5() -> None:
    """Parse-fail token-no-log scrub: token value must not appear in logs."""
    print("=== Cell 5: parse-fail token-no-log scrub ===")
    # Add ORCHESTRATOR_REG_TOKEN as an extra field on mcp_config (triggers extra="forbid")
    base = json.loads(_build_valid_spec_json())
    base["mcp_config"]["ORCHESTRATOR_REG_TOKEN"] = "secret-token-bytes-xyz"
    bad_json = json.dumps(base)

    session = _MockSession(return_json=bad_json)
    aggregator = _MockAggregator(session=session)

    capture = _LogCapture()
    capture.setFormatter(logging.Formatter("%(message)s"))
    logging.getLogger("artemis.daemon.launch_spec_consumer").addHandler(capture)
    try:
        consumer = LaunchSpecConsumer(aggregator, _MockAdminClient())  # type: ignore[arg-type]
        result = await consumer.get_launch_spec("v1")
    finally:
        logging.getLogger("artemis.daemon.launch_spec_consumer").removeHandler(capture)

    assert result is None, "Token-bearing bad JSON must return None"
    combined_log = " ".join(capture.records)
    assert "secret-token-bytes-xyz" not in combined_log, (
        "Token value must NOT appear in logs (A5 scrub failure)"
    )
    assert "<REDACTED>" in combined_log, "Expected '<REDACTED>' in scrubbed log"
    print("  PASS: token value scrubbed; <REDACTED> in log; token value absent from log")


async def _cell6() -> None:
    """spec_version mismatch warns but does NOT raise; returns non-None spec."""
    print("=== Cell 6: spec_version mismatch warn-not-raise ===")
    v2_json = _build_valid_spec_json(schema_version="v2")
    session = _MockSession(return_json=v2_json)
    aggregator = _MockAggregator(session=session)

    capture = _LogCapture()
    capture.setFormatter(logging.Formatter("%(message)s"))
    logging.getLogger("artemis.daemon.launch_spec_consumer").addHandler(capture)
    try:
        consumer = LaunchSpecConsumer(aggregator, _MockAdminClient())  # type: ignore[arg-type]
        result = await consumer.get_launch_spec("v1")
    finally:
        logging.getLogger("artemis.daemon.launch_spec_consumer").removeHandler(capture)

    assert result is not None, (
        "Version mismatch must NOT cause None return (liberal-by-default A7)"
    )
    assert result.schema_version == "v2", f"Got schema_version={result.schema_version!r}"
    combined_log = " ".join(capture.records)
    assert "version mismatch" in combined_log, (
        "Expected 'version mismatch' warning in log"
    )
    print("  PASS: v2 spec accepted; version mismatch warning logged; non-None returned")


async def _cell7() -> None:
    """dry_run_launch_admin_rpc pre-restart 'No handler matched' → PASS (returns dict)."""
    print("=== Cell 7: dry_run_launch 'No handler matched' PASS ===")
    no_handler_resp: dict[str, Any] = {"status": "error", "detail": "No handler matched"}
    admin = _MockAdminClient(return_val=no_handler_resp)
    consumer = LaunchSpecConsumer(_MockAggregator(), admin)  # type: ignore[arg-type]

    result = await consumer.dry_run_launch_admin_rpc("ii8-test-agent", "WORKER", "ceo-1", "/tmp/x")

    assert result is not None, "Pre-restart error dict must NOT be None"
    assert result["status"] == "error", f"Expected status='error', got {result['status']!r}"
    assert result["detail"] == "No handler matched", (
        f"Expected 'No handler matched', got {result['detail']!r}"
    )
    print("  PASS: 'No handler matched' returned as dict, not None")


async def _cell8() -> None:
    """dry_run_launch_admin_rpc success path returns ok dict with structural keys."""
    print("=== Cell 8: dry_run_launch success path ===")
    ok_resp: dict[str, Any] = {
        "status": "ok",
        "preconditions": [{"name": "workdir_exists", "ok": True, "reason": "/tmp exists"}],
        "all_passed": True,
        "planned_launch_shape": {"agent_id": "ii8-test-agent", "role": "WORKER"},
    }
    admin = _MockAdminClient(return_val=ok_resp)
    consumer = LaunchSpecConsumer(_MockAggregator(), admin)  # type: ignore[arg-type]

    result = await consumer.dry_run_launch_admin_rpc("ii8-test-agent", "WORKER")

    assert result is not None, "Success response must not be None"
    assert result["status"] == "ok", f"Expected status='ok', got {result['status']!r}"
    assert "preconditions" in result, "Expected 'preconditions' key"
    assert "all_passed" in result, "Expected 'all_passed' key"
    assert "planned_launch_shape" in result, "Expected 'planned_launch_shape' key"
    print(
        "  PASS: ok response returned; keys={status, preconditions,"
        " all_passed, planned_launch_shape} present"
    )


# ============================================================================
# Runner
# ============================================================================


async def _run_all_cells() -> None:
    await _cell1()
    await _cell2()
    await _cell3()
    await _cell4()
    await _cell5()
    await _cell6()
    await _cell7()
    await _cell8()
    print("=== launch_spec_consumer smoke: 8/8 PASS ===")


if __name__ == "__main__":
    asyncio.run(_run_all_cells())
