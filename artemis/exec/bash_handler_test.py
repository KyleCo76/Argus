"""Script-mode tests for artemis.exec.bash_handler.

Run with:
    .venv/bin/python -m pytest argus/exec/bash_handler_test.py -v
OR:
    .venv/bin/python argus/exec/bash_handler_test.py

Tests use mocks for exec_queue, exec_output, DB, and signals.
No real processes are spawned; no real sessions are killed (LC-T34 teardown parity).
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

# ── Test helpers ──────────────────────────────────────────────────────────────

_PASS = 0
_FAIL = 0
_tests: list[tuple[str, bool, str]] = []


def _run(name: str, coro: Any) -> None:
    ok = False
    msg = ""
    try:
        asyncio.get_event_loop().run_until_complete(coro)
        ok = True
    except AssertionError as exc:
        msg = str(exc)
    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
    global _PASS, _FAIL
    if ok:
        _PASS += 1
        print(f"  PASS  {name}")
    else:
        _FAIL += 1
        print(f"  FAIL  {name}: {msg}")
    _tests.append((name, ok, msg))


# ── Fix sys.path: repo root first, but stdlib must not be shadowed by exec/queue.py ──

_repo_root = str(Path(__file__).parents[2])
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)
# Remove any entry that would shadow stdlib 'queue' with argus/exec/queue.py
# (can happen when CWD is inside the argus package)
_stdlib_noise = [p for p in sys.path if p and Path(p).name in ("exec", "argus")]
for _p in _stdlib_noise:
    if _p != _repo_root and _p in sys.path:
        sys.path.remove(_p)

import artemis.exec.bash_handler as bh  # noqa: E402

# ── Fixtures ──────────────────────────────────────────────────────────────────

def _make_pending(cmd_id: str, exit_code: int = 0, stdout: str = "hello") -> Any:
    """Fake PendingCommand whose future resolves immediately."""
    loop = asyncio.get_event_loop()
    future = loop.create_future()
    from artemis.exec.queue import CommandResult
    result = CommandResult(
        cmd_id=cmd_id,
        stdout=stdout,
        exit_code=exit_code,
        pwd="/tmp",
        env_hash="a" * 64,
        truncated=False,
        total_lines=1,
    )
    future.set_result(result)

    pending = MagicMock()
    pending.cmd_id = cmd_id
    pending.future = future
    return pending


def _setup_db_mock() -> MagicMock:
    db = MagicMock()
    db.execute = AsyncMock(return_value=None)
    db.fetch_one = AsyncMock(return_value=None)
    return db


# ── T1: inline output (≤1000 chars, no newline) ───────────────────────────────

async def _t1_inline() -> None:
    """Short output with no newline returns inline, was_trimmed=False.
    Single base broadcast carries exit_code + was_trimmed; no flat .succeeded/.failed."""
    cmd_id = "abc123"
    raw_output = "hello world"  # short, no newline

    emit_mock = AsyncMock()
    with (
        patch("artemis.exec.bash_handler.exec_queue.enqueue",
              new_callable=AsyncMock,
              return_value=_make_pending(cmd_id, stdout=raw_output)),
        patch("artemis.exec.bash_handler.exec_output.mcp_full_output_resource",
              return_value=raw_output),
        patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
              return_value=_setup_db_mock()),
        patch("artemis.exec.bash_handler._emit", emit_mock),
    ):
        result = await bh.handle_artemis_bash(
            session_id="sess-1", command="echo hello world"
        )

    assert result["was_trimmed"] is False, f"Expected was_trimmed=False, got {result}"
    assert result["output"] == raw_output, f"Output mismatch: {result['output']!r}"
    assert "original_size_chars" not in result
    # Emit: exactly one base broadcast with outcome in payload; no flat terminals
    base_calls = [c for c in emit_mock.call_args_list if c[0][0] == "artemis.bash"]
    assert len(base_calls) == 1, (
        f"Expected 1 base broadcast, got {len(base_calls)}: {emit_mock.call_args_list}"
    )
    payload = base_calls[0][0][1]
    assert "exit_code" in payload, f"exit_code missing from payload: {payload}"
    assert "was_trimmed" in payload, f"was_trimmed missing from payload: {payload}"
    flat = [c[0][0] for c in emit_mock.call_args_list
            if c[0][0] in ("artemis.bash.succeeded", "artemis.bash.failed")]
    assert not flat, f"Unexpected flat emits: {flat}"


_run("T1 inline output (≤1000 chars, no newline)", _t1_inline())


# ── T2: handoff for multiline output ─────────────────────────────────────────

async def _t2_handoff_multiline() -> None:
    """Multiline output writes handoff and returns pointer, was_trimmed=True."""
    cmd_id = "def456"
    raw_output = "line1\nline2\nline3"

    with tempfile.TemporaryDirectory() as tmpdir:
        bh._HANDOFF_DIR = Path(tmpdir) / "bash-handoffs"

        with (
            patch("artemis.exec.bash_handler.exec_queue.enqueue",
                  new_callable=AsyncMock,
                  return_value=_make_pending(cmd_id, stdout=raw_output)),
            patch("artemis.exec.bash_handler.exec_output.mcp_full_output_resource",
                  return_value=raw_output),
            patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
                  return_value=_setup_db_mock()),
            patch("artemis.exec.bash_handler._emit", new_callable=AsyncMock),
        ):
            result = await bh.handle_artemis_bash(
                session_id="sess-2", command="cat somefile"
            )

    assert result["was_trimmed"] is True
    assert "[ARTEMIS-BASH-HANDOFF]" in result["output"]
    assert "original_size_chars" in result
    assert result["original_size_chars"] == len(raw_output)


_run("T2 handoff for multiline output", _t2_handoff_multiline())


# ── T3: no_trim returns raw inline ───────────────────────────────────────────

async def _t3_no_trim() -> None:
    """no_trim=True returns raw output regardless of size."""
    cmd_id = "ghi789"
    raw_output = "line1\n" * 1000  # would normally trigger handoff

    with (
        patch("artemis.exec.bash_handler.exec_queue.enqueue",
              new_callable=AsyncMock,
              return_value=_make_pending(cmd_id, stdout=raw_output)),
        patch("artemis.exec.bash_handler.exec_output.mcp_full_output_resource",
              return_value=raw_output),
        patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
              return_value=_setup_db_mock()),
        patch("artemis.exec.bash_handler._emit", new_callable=AsyncMock),
    ):
        result = await bh.handle_artemis_bash(
            session_id="sess-3", command="cat bigfile", no_trim=True
        )

    assert result["was_trimmed"] is False
    assert result["output"] == raw_output
    assert "original_size_chars" not in result


_run("T3 no_trim returns raw inline", _t3_no_trim())


# ── T4: filter runs before size check ────────────────────────────────────────

async def _t4_filter_pre_size_check() -> None:
    """Filter reduces large output to small; result is inline, not handoff."""
    cmd_id = "jkl000"
    raw_output = "npm warn\nnpm notice\n" * 200  # large multiline
    filtered_output = "ok"  # filter condenses to tiny

    def _mock_filter(_raw: str) -> str:
        return filtered_output

    bh._filter_registry["test-filter"] = _mock_filter

    try:
        with (
            patch("artemis.exec.bash_handler.exec_queue.enqueue",
                  new_callable=AsyncMock,
                  return_value=_make_pending(cmd_id, stdout=raw_output)),
            patch("artemis.exec.bash_handler.exec_output.mcp_full_output_resource",
                  return_value=raw_output),
            patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
                  return_value=_setup_db_mock()),
            patch("artemis.exec.bash_handler._emit", new_callable=AsyncMock),
        ):
            result = await bh.handle_artemis_bash(
                session_id="sess-4", command="npm install", filter_name="test-filter"
            )

        # filtered_output="ok" has no newline and ≤1000 chars → inline
        assert result["was_trimmed"] is False
        assert result["output"] == filtered_output
    finally:
        bh._filter_registry.pop("test-filter", None)


_run("T4 filter runs before size check", _t4_filter_pre_size_check())


# ── T5: handoff pointer contains recall hint ──────────────────────────────────

async def _t5_handoff_pointer_format() -> None:
    """Handoff pointer contains path, size, exit_code, and recall hint.
    Non-zero exit_code rides in the base broadcast payload, NOT a .failed event."""
    cmd_id = "mno111"
    raw_output = "a" * 5000  # large enough to trigger handoff (no newlines but >1000)

    emit_mock = AsyncMock()
    with tempfile.TemporaryDirectory() as tmpdir:
        bh._HANDOFF_DIR = Path(tmpdir) / "bash-handoffs"

        with (
            patch("artemis.exec.bash_handler.exec_queue.enqueue",
                  new_callable=AsyncMock,
                  return_value=_make_pending(cmd_id, exit_code=1, stdout=raw_output)),
            patch("artemis.exec.bash_handler.exec_output.mcp_full_output_resource",
                  return_value=raw_output),
            patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
                  return_value=_setup_db_mock()),
            patch("artemis.exec.bash_handler._emit", emit_mock),
        ):
            result = await bh.handle_artemis_bash(
                session_id="sess-5", command="cat bigfile"
            )

    pointer = result["output"]
    assert "[ARTEMIS-BASH-HANDOFF]" in pointer
    assert "path:" in pointer
    assert "size:" in pointer
    assert "exit_code:" in pointer
    assert "Read tool" in pointer
    # Non-zero exit_code rides in base payload, NOT a .failed event
    base_calls = [c for c in emit_mock.call_args_list if c[0][0] == "artemis.bash"]
    assert len(base_calls) == 1, f"Expected 1 base broadcast, got {len(base_calls)}"
    payload = base_calls[0][0][1]
    assert payload.get("exit_code") == 1, f"Expected exit_code=1 in payload: {payload}"
    assert payload.get("was_trimmed") is True, f"Expected was_trimmed=True in payload: {payload}"
    assert not any(c[0][0] == "artemis.bash.failed" for c in emit_mock.call_args_list), \
        "artemis.bash.failed must NOT be emitted for non-zero exit_code"


_run("T5 handoff pointer format", _t5_handoff_pointer_format())


# ── T6: heavy command at-cap returns queued immediately ──────────────────────

async def _t6_heavy_at_cap() -> None:
    """Heavy command at cap returns {queued:True, queue_id, position} without blocking."""
    original_running = bh._heavy_running
    original_lock = bh._heavy_lock
    bh._heavy_lock = asyncio.Lock()
    bh._heavy_running = 2  # force at-cap (matches default cap=2)

    try:
        with (
            patch("artemis.exec.bash_handler.get_config",
                  return_value={"heavy_concurrent_cap": 2}),
            patch("artemis.exec.bash_handler.exec_queue.enqueue",
                  new_callable=AsyncMock,
                  return_value=_make_pending("heavy-fallback")),
            patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
                  return_value=_setup_db_mock()),
            patch("artemis.exec.bash_handler._emit", new_callable=AsyncMock),
            patch("artemis.exec.bash_handler._write_queue_row", new_callable=AsyncMock),
            patch("artemis.exec.bash_handler._schedule_queue_ping", new_callable=AsyncMock),
            patch("artemis.exec.bash_handler._update_queue_status", new_callable=AsyncMock),
        ):
            result = await bh.handle_artemis_bash(
                session_id="sess-6", command="cargo build"
            )

        assert result.get("queued") is True, f"Expected queued=True, got: {result}"
        assert "queue_id" in result
        assert "position" in result
    finally:
        bh._heavy_running = original_running
        bh._heavy_lock = original_lock
        # Cancel any lingering background tasks
        for t in asyncio.all_tasks():
            if t.get_name().startswith("artemis-heavy-"):
                t.cancel()
        await asyncio.sleep(0)


_run("T6 heavy at-cap returns queued immediately", _t6_heavy_at_cap())


# ── T7: cancel queued heavy command ──────────────────────────────────────────

async def _t7_cancel_queued() -> None:
    """artemis_cancel_bash cancels a queued command."""
    queue_id = "qid-cancel-test"
    event = asyncio.Event()
    entry = bh._HeavyEntry(
        queue_id=queue_id,
        session_id="sess-7",
        command="cargo build",
        timeout_ms=120_000,
        filter_name=None,
        no_trim=False,
        enqueued_at=time.time(),
        status="queued",
    )
    bh._heavy_registry[queue_id] = entry
    bh._heavy_lock = asyncio.Lock()
    bh._heavy_fifo.append((queue_id, event))

    try:
        with patch("artemis.exec.bash_handler._update_queue_status", new_callable=AsyncMock):
            result = await bh.handle_artemis_cancel_bash(queue_id)

        assert result["ok"] is True
        assert result["status"] == "cancelled"
        assert entry.status == "cancelled"
        assert not any(qid == queue_id for qid, _ in bh._heavy_fifo)
    finally:
        bh._heavy_registry.pop(queue_id, None)


_run("T7 cancel queued command", _t7_cancel_queued())


# ── T8: query status ──────────────────────────────────────────────────────────

async def _t8_query_status() -> None:
    """artemis_query_bash returns current status for known queue_id."""
    queue_id = "qid-query-test"
    entry = bh._HeavyEntry(
        queue_id=queue_id,
        session_id="sess-8",
        command="npm install",
        timeout_ms=120_000,
        filter_name=None,
        no_trim=False,
        enqueued_at=1234567890.0,
        status="running",
        started_at=1234567891.0,
    )
    bh._heavy_registry[queue_id] = entry

    try:
        result = await bh.handle_artemis_query_bash(queue_id)
        assert result["queue_id"] == queue_id
        assert result["status"] == "running"
        assert result["session_id"] == "sess-8"
    finally:
        bh._heavy_registry.pop(queue_id, None)


_run("T8 query returns status", _t8_query_status())


# ── T9: bash_calls row written per call ───────────────────────────────────────

async def _t9_bash_calls_row() -> None:
    """Every artemis_bash call writes a bash_calls row."""
    cmd_id = "row-test-id"
    raw_output = "done"

    db_mock = _setup_db_mock()
    with (
        patch("artemis.exec.bash_handler.exec_queue.enqueue",
              new_callable=AsyncMock,
              return_value=_make_pending(cmd_id, stdout=raw_output)),
        patch("artemis.exec.bash_handler.exec_output.mcp_full_output_resource",
              return_value=raw_output),
        patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
              return_value=db_mock),
        patch("artemis.exec.bash_handler._emit", new_callable=AsyncMock),
    ):
        await bh.handle_artemis_bash(session_id="sess-9", command="echo done")

    assert db_mock.execute.called, "DB execute not called (bash_calls row not written)"
    # Check that one of the execute calls is for bash_calls INSERT
    calls = db_mock.execute.call_args_list
    sql_calls = [str(c[0][0]) for c in calls]
    assert any("bash_calls" in sql for sql in sql_calls), \
        f"No bash_calls INSERT found in calls: {sql_calls}"


_run("T9 bash_calls row written", _t9_bash_calls_row())


# ── T10: bare-Bash-deny merges permissions.deny ───────────────────────────────

def _t10_bare_deny() -> None:
    """apply_bare_bash_deny adds Bash to permissions.deny without clobbering other keys."""
    with tempfile.TemporaryDirectory() as tmpdir:
        settings_path = Path(tmpdir) / "settings.json"
        # Existing settings with a statusLine key (phase-5 owned)
        existing = {
            "statusLine": {"command": "artemis-status"},
            "permissions": {"deny": []},
        }
        settings_path.write_text(json.dumps(existing), encoding="utf-8")

        with patch.object(bh, "_get_session_settings_path", return_value=settings_path):
            result = bh.apply_bare_bash_deny("sess-10")

        assert result["ok"] is True
        written = json.loads(settings_path.read_text())
        assert "Bash" in written["permissions"]["deny"]
        # Other keys must survive
        assert written["statusLine"] == {"command": "artemis-status"}


print()
print("--- bare-Bash-deny ---")
try:
    _t10_bare_deny()
    _PASS += 1
    print("  PASS  T10 bare-Bash-deny merges without clobber")
    _tests.append(("T10 bare-Bash-deny merges without clobber", True, ""))
except AssertionError as exc:
    _FAIL += 1
    print(f"  FAIL  T10 bare-Bash-deny merges without clobber: {exc}")
    _tests.append(("T10 bare-Bash-deny merges without clobber", False, str(exc)))


# ── T11: bare-Bash-deny idempotent ───────────────────────────────────────────

def _t11_deny_idempotent() -> None:
    """Applying bare-Bash-deny twice does not duplicate Bash in deny list."""
    with tempfile.TemporaryDirectory() as tmpdir:
        settings_path = Path(tmpdir) / "settings.json"
        settings_path.write_text(json.dumps({}), encoding="utf-8")

        with patch.object(bh, "_get_session_settings_path", return_value=settings_path):
            bh.apply_bare_bash_deny("sess-11")
            bh.apply_bare_bash_deny("sess-11")

        written = json.loads(settings_path.read_text())
        deny = written["permissions"]["deny"]
        assert deny.count("Bash") == 1, f"Expected 1 Bash in deny, got {deny}"


try:
    _t11_deny_idempotent()
    _PASS += 1
    print("  PASS  T11 bare-Bash-deny idempotent")
    _tests.append(("T11 bare-Bash-deny idempotent", True, ""))
except AssertionError as exc:
    _FAIL += 1
    print(f"  FAIL  T11 bare-Bash-deny idempotent: {exc}")
    _tests.append(("T11 bare-Bash-deny idempotent", False, str(exc)))


# ── T12: filter auto-discovery ────────────────────────────────────────────────

def _t12_filter_discovery() -> None:
    """Bundled default filters are auto-discovered (docker_ps_clean, npm_install_quiet, etc.)."""
    # Reload from bundled dir only (no ~/.artemis/filters/ needed)
    bh.load_filters()
    registry = bh._filter_registry
    expected = {"docker_ps_clean", "npm_install_quiet", "cargo_build_summary", "git_log_condensed"}
    missing = expected - set(registry)
    assert not missing, f"Missing filters: {missing}"


try:
    _t12_filter_discovery()
    _PASS += 1
    print("  PASS  T12 filter auto-discovery (bundled defaults)")
    _tests.append(("T12 filter auto-discovery", True, ""))
except AssertionError as exc:
    _FAIL += 1
    print(f"  FAIL  T12 filter auto-discovery: {exc}")
    _tests.append(("T12 filter auto-discovery", False, str(exc)))


# ── T13: filter live-reload ───────────────────────────────────────────────────

def _t13_filter_reload() -> None:
    """reload_filters() updates the registry without daemon restart."""
    with tempfile.TemporaryDirectory() as tmpdir:
        user_dir = Path(tmpdir) / "filters"
        user_dir.mkdir()
        (user_dir / "my_custom.py").write_text(
            "def filter(raw): return 'custom'\n", encoding="utf-8"
        )
        original_dir = bh._FILTERS_DIR
        bh._FILTERS_DIR = user_dir
        try:
            bh.reload_filters()
            assert "my_custom" in bh._filter_registry, "Custom filter not loaded after reload"
        finally:
            bh._FILTERS_DIR = original_dir
            bh.reload_filters()


try:
    _t13_filter_reload()
    _PASS += 1
    print("  PASS  T13 filter live-reload")
    _tests.append(("T13 filter live-reload", True, ""))
except AssertionError as exc:
    _FAIL += 1
    print(f"  FAIL  T13 filter live-reload: {exc}")
    _tests.append(("T13 filter live-reload", False, str(exc)))


# ── T14: §8.6 hook NOT built ──────────────────────────────────────────────────

def _t14_no_pretooluse_hook() -> None:
    """Conductor Review: §8.6 PreToolUse informational-rejection hook must NOT exist."""
    import inspect
    src = inspect.getsource(bh)
    # The hook would reference PreToolUse or pretooluse (case-insensitive)
    assert "PreToolUse" not in src, "§8.6 PreToolUse hook found — must NOT be built"
    assert "pretooluse" not in src.lower(), "§8.6 pretooluse hook found — must NOT be built"


try:
    _t14_no_pretooluse_hook()
    _PASS += 1
    print("  PASS  T14 §8.6 PreToolUse hook NOT built")
    _tests.append(("T14 §8.6 PreToolUse hook NOT built", True, ""))
except AssertionError as exc:
    _FAIL += 1
    print(f"  FAIL  T14 §8.6 PreToolUse hook NOT built: {exc}")
    _tests.append(("T14 §8.6 PreToolUse hook NOT built", False, str(exc)))


# ── T15: safety-gate transformer stub is LOUD ────────────────────────────────

def _t15_safety_gate_loud() -> None:
    """Safety-gate transformer stub logs at WARNING level with V4/5 notice."""
    import inspect
    src = inspect.getsource(bh._register_safety_gate_transformer)
    assert "STUB" in src.upper(), "Safety gate must be documented as a STUB"
    assert "_log.warning" in src, "Safety gate stub must log at WARNING level"


try:
    _t15_safety_gate_loud()
    _PASS += 1
    print("  PASS  T15 safety-gate transformer stub is LOUD")
    _tests.append(("T15 safety-gate transformer stub is LOUD", True, ""))
except AssertionError as exc:
    _FAIL += 1
    print(f"  FAIL  T15 safety-gate transformer stub is LOUD: {exc}")
    _tests.append(("T15 safety-gate transformer stub is LOUD", False, str(exc)))


# ── T16: recall via Read is supported (handoff file is readable) ──────────────

async def _t16_handoff_readable() -> None:
    """Handoff file can be read back with the standard Read tool (Path.read_text)."""
    cmd_id = "recall-test"
    raw_output = "line1\nline2\nresult: 42"

    with tempfile.TemporaryDirectory() as tmpdir:
        bh._HANDOFF_DIR = Path(tmpdir) / "bash-handoffs"

        with (
            patch("artemis.exec.bash_handler.exec_queue.enqueue",
                  new_callable=AsyncMock,
                  return_value=_make_pending(cmd_id, stdout=raw_output)),
            patch("artemis.exec.bash_handler.exec_output.mcp_full_output_resource",
                  return_value=raw_output),
            patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
                  return_value=_setup_db_mock()),
            patch("artemis.exec.bash_handler._emit", new_callable=AsyncMock),
        ):
            result = await bh.handle_artemis_bash(
                session_id="sess-16", command="echo lines"
            )

        assert result["was_trimmed"] is True
        # Extract path from pointer
        for line in result["output"].splitlines():
            if line.startswith("path:"):
                handoff_path = Path(line.split(":", 1)[1].strip())
                break
        else:
            raise AssertionError("No path: line in handoff pointer")

        # Recall via standard Read (simulated by Path.read_text)
        recalled = handoff_path.read_text(encoding="utf-8")
        assert recalled == raw_output


_run("T16 handoff file readable (recall via Read)", _t16_handoff_readable())


# ── T17: prune_handoffs respects TTL ─────────────────────────────────────────

async def _t17_prune_ttl() -> None:
    """prune_handoffs deletes files older than TTL; keeps recent ones."""
    with tempfile.TemporaryDirectory() as tmpdir:
        bh._HANDOFF_DIR = Path(tmpdir) / "bash-handoffs"
        bh._HANDOFF_DIR.mkdir(parents=True)

        old_file = bh._HANDOFF_DIR / "old.txt"
        new_file = bh._HANDOFF_DIR / "new.txt"
        old_file.write_text("old", encoding="utf-8")
        new_file.write_text("new", encoding="utf-8")

        # Make old_file appear 25h old
        old_mtime = time.time() - (25 * 3600)
        os.utime(old_file, (old_mtime, old_mtime))

        db_mock = _setup_db_mock()
        with (
            patch("artemis.exec.bash_handler.get_config",
                  return_value={"handoff_ttl_seconds": 86400}),
            patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
                  return_value=db_mock),
        ):
            deleted = await bh.prune_handoffs()

        assert deleted == 1, f"Expected 1 file deleted, got {deleted}"
        assert not old_file.exists(), "Old file should be deleted"
        assert new_file.exists(), "New file should be kept"


_run("T17 prune_handoffs respects TTL", _t17_prune_ttl())


# ── T18: heavy-detection extension point ─────────────────────────────────────

def _t18_heavy_extension_point() -> None:
    """set_heavy_detector() replaces the heavy-detection function."""
    original = bh._heavy_detector
    try:
        bh.set_heavy_detector(lambda cmd: "CUSTOM_HEAVY" in cmd)
        assert bh.is_heavy_command("CUSTOM_HEAVY cmd")
        assert not bh.is_heavy_command("cargo build")  # normally heavy but overridden
    finally:
        bh._heavy_detector = original


try:
    _t18_heavy_extension_point()
    _PASS += 1
    print("  PASS  T18 heavy-detection extension point")
    _tests.append(("T18 heavy-detection extension point", True, ""))
except AssertionError as exc:
    _FAIL += 1
    print(f"  FAIL  T18 heavy-detection extension point: {exc}")
    _tests.append(("T18 heavy-detection extension point", False, str(exc)))


# ── T19: query unknown queue_id returns error ────────────────────────────────

async def _t19_query_unknown() -> None:
    """artemis_query_bash for unknown queue_id returns RejectError shape."""
    db_mock = _setup_db_mock()
    db_mock.fetch_one = AsyncMock(return_value=None)

    with patch("artemis.exec.bash_handler.get_db", new_callable=AsyncMock,
               return_value=db_mock):
        result = await bh.handle_artemis_query_bash("no-such-queue-id")

    assert result.get("reason") == "queue_not_found", (
        f"expected reason=queue_not_found; got {result}"
    )
    assert "human_message" in result, f"missing human_message; got {result}"
    assert "correction_hint" in result, f"missing correction_hint; got {result}"


_run("T19 query unknown queue_id returns error", _t19_query_unknown())


# ── T20: default heavy patterns match plan list ───────────────────────────────

def _t20_heavy_patterns() -> None:
    """Default heavy patterns match expected commands from the plan."""
    bh._reload_heavy_patterns()
    heavy = [
        "cargo build --release",
        "npm install",
        "yarn install",
        "pnpm install",
        "docker compose up",
        "gradle build",
        "mvn install",
        "bazel build //...",
        "uv sync",
        "make build",
    ]
    not_heavy = [
        "ls -la",
        "git status",
        "echo hello",
        "cat file.txt",
        "python script.py",
    ]
    for cmd in heavy:
        assert bh.is_heavy_command(cmd), f"Expected heavy: {cmd!r}"
    for cmd in not_heavy:
        assert not bh.is_heavy_command(cmd), f"Expected not heavy: {cmd!r}"


try:
    _t20_heavy_patterns()
    _PASS += 1
    print("  PASS  T20 default heavy patterns match plan list")
    _tests.append(("T20 default heavy patterns", True, ""))
except AssertionError as exc:
    _FAIL += 1
    print(f"  FAIL  T20 default heavy patterns: {exc}")
    _tests.append(("T20 default heavy patterns", False, str(exc)))


# ── Summary ───────────────────────────────────────────────────────────────────

print()
print(f"{'=' * 50}")
print(f"Results: {_PASS} PASS, {_FAIL} FAIL  (total {_PASS + _FAIL})")
if _FAIL > 0:
    print("FAILED tests:")
    for name, ok, msg in _tests:
        if not ok:
            print(f"  - {name}: {msg}")
    sys.exit(1)
else:
    print("ALL PASS")
    sys.exit(0)
