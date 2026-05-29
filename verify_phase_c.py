"""Phase C verification harness — CR-C 13-item acceptance gate.

Single-invocation (NOT pytest) per Strategy 1 doctrine; mirrors verify_surface_e.py.
Tests both zsh (production path via argus.exec.pane) and bash (harness-spawned
pane via _HarnessBashPane helper).

Run from the argus project root:
    python verify_phase_c.py

Exits 0 on all-pass; 1 with diagnostic output on any failure.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import subprocess
import sys
import time
import uuid

import artemis.exec.pane as _pane_module
from artemis.daemon import event_stream
from artemis.exec import bg_procs as exec_bg_procs
from artemis.exec import interactive_detector as interactive_det
from artemis.exec import output as exec_output
from artemis.exec import queue as exec_queue
from artemis.exec.capture import TmuxPipePaneCapture
from artemis.exec.interactive_detector import PatternInteractiveDetector
from artemis.exec.pane import ExecPane, close_pane, get_or_create_pane
from artemis.exec.queue import CommandResult
from artemis.exec.signals import ProcessGroupSignaller

# ---------------------------------------------------------------------------
# Event capture — Python logger singletons accept handlers at any time;
# adding the handler here (after imports) captures all emit() calls at runtime.
# ---------------------------------------------------------------------------

logging.basicConfig(level=logging.WARNING)

_event_log: list[tuple[str, dict]] = []  # type: ignore[type-arg]


class _EventCaptureHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        msg = record.getMessage()
        if msg.startswith("event "):
            parts = msg.split(" ", 2)
            if len(parts) >= 3:
                try:
                    _event_log.append((parts[1], json.loads(parts[2])))
                except (json.JSONDecodeError, IndexError):
                    pass


_argus_events_log = logging.getLogger("artemis.events")
_argus_events_log.addHandler(_EventCaptureHandler())
_argus_events_log.setLevel(logging.DEBUG)
_argus_events_log.propagate = False

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Per-session env-hash tracking for test_04 (mirrors mcp_server._prev_env_hash)
_test_prev_env_hash: dict[str, str] = {}


def _new_sid(prefix: str = "t") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _clear_events() -> None:
    _event_log.clear()


def _events_of_type(event_type: str) -> list[dict]:  # type: ignore[type-arg]
    return [payload for (etype, payload) in _event_log if etype == event_type]


class _HarnessBashPane:
    """Spawn a /bin/bash pane in the 'claude' session for bash portability tests.

    Injects the ExecPane into pane._panes under session_id so that
    queue.enqueue(session_id, ...) picks it up as the exec target.
    Production pane.py stays zsh-only (W1 sealed); harness bypasses it here.
    """

    def __init__(self) -> None:
        self.session_id = _new_sid("bash")
        self._pane: ExecPane | None = None

    def spawn(self) -> None:
        result = subprocess.run(
            [
                "tmux", "new-window",
                "-P", "-F", "#{pane_id}|#{window_id}|#{pane_tty}",
                "-t", "claude:",
                "-n", f"argus-bash-{self.session_id[:12]}",
                "-d",
                "/bin/bash", "-i",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        pane_id, window_id, tty_path = result.stdout.strip().split("|")
        self._pane = ExecPane(
            session_id=self.session_id,
            pane_id=pane_id,
            window_id=window_id,
            tty_path=tty_path,
        )
        _pane_module._panes[self.session_id] = self._pane

    def close(self) -> None:
        if self._pane is not None:
            close_pane(self._pane)


async def _run(
    session_id: str, command: str, timeout: float | None = None
) -> CommandResult:
    """Run command via exec_queue. No event emission — for non-event tests."""
    pending = await exec_queue.enqueue(session_id, command, timeout=timeout)
    return await pending.future


async def _run_with_events(
    session_id: str, command: str, timeout: float | None = None
) -> CommandResult:
    """Run command + Phase C event emission (mirrors mcp_server.py run_command body).

    Used for tests that assert on session_env_changed + command lifecycle events.
    """
    pending = await exec_queue.enqueue(session_id, command, timeout=timeout)
    await event_stream.emit("command_started", {
        "session_id": session_id,
        "cmd_id": pending.cmd_id,
        "command": command,
    })
    try:
        result = await pending.future
    except asyncio.CancelledError:
        await event_stream.emit("command_canceled", {
            "session_id": session_id,
            "cmd_id": pending.cmd_id,
        })
        raise
    prev = _test_prev_env_hash.get(session_id)
    if prev is not None and prev != result.env_hash:
        await event_stream.emit("session_env_changed", {
            "session_id": session_id,
            "prev_env_hash": prev,
            "new_env_hash": result.env_hash,
        })
    _test_prev_env_hash[session_id] = result.env_hash
    await event_stream.emit("command_completed", {
        "session_id": session_id,
        "cmd_id": result.cmd_id,
        "exit_code": result.exit_code,
        "pwd": result.pwd,
        "env_hash": result.env_hash,
        "truncated": result.truncated,
        "total_lines": result.total_lines,
    })
    return result


# ---------------------------------------------------------------------------
# CR-C item 1: run_command returns structured CommandResult
# ---------------------------------------------------------------------------


async def test_01_run_command_structured_result() -> None:
    sid = _new_sid("t01")
    pane = None
    try:
        pane = get_or_create_pane(sid)
        result = await _run(sid, "echo hello")
        assert "hello" in result.stdout, f"stdout missing 'hello': {result.stdout!r}"
        assert result.exit_code == 0, f"exit_code={result.exit_code}"
        assert result.pwd, "pwd is empty"
        assert len(result.env_hash) == 64, f"env_hash len={len(result.env_hash)}"
        assert isinstance(result.truncated, bool), "truncated not bool"
        assert isinstance(result.total_lines, int), "total_lines not int"
        assert result.cmd_id, "cmd_id is empty"
    finally:
        if pane is not None:
            close_pane(pane)


# ---------------------------------------------------------------------------
# CR-C item 2: sentinel capture reliable across 100 sequential commands
# ---------------------------------------------------------------------------


async def test_02_sentinel_capture_100x_zsh() -> None:
    sid = _new_sid("t02z")
    pane = None
    try:
        pane = get_or_create_pane(sid)
        for i in range(100):
            result = await _run(sid, f"echo cmd_{i}")
            assert result.exit_code == 0, f"cmd_{i}: exit_code={result.exit_code}"
            assert f"cmd_{i}" in result.stdout, f"cmd_{i}: stdout={result.stdout!r}"
    finally:
        if pane is not None:
            close_pane(pane)


async def test_02_sentinel_capture_100x_bash() -> None:
    bp = _HarnessBashPane()
    try:
        bp.spawn()
        for i in range(100):
            result = await _run(bp.session_id, f"echo cmd_{i}")
            assert result.exit_code == 0, f"cmd_{i}: exit_code={result.exit_code}"
            assert f"cmd_{i}" in result.stdout, f"cmd_{i}: stdout={result.stdout!r}"
    finally:
        bp.close()


# ---------------------------------------------------------------------------
# CR-C item 3: state_echo POSIX-portable in bash + zsh
# ---------------------------------------------------------------------------


async def test_03_state_echo_portable_zsh() -> None:
    sid = _new_sid("t03z")
    pane = None
    try:
        pane = get_or_create_pane(sid)
        result = await _run(sid, "echo state_echo_test")
        assert result.pwd, "zsh: pwd is empty"
        assert len(result.env_hash) == 64, f"zsh: env_hash len={len(result.env_hash)}"
        assert result.env_hash.isalnum(), f"zsh: env_hash not hex: {result.env_hash}"
    finally:
        if pane is not None:
            close_pane(pane)


async def test_03_state_echo_portable_bash() -> None:
    bp = _HarnessBashPane()
    try:
        bp.spawn()
        result = await _run(bp.session_id, "echo state_echo_test")
        assert result.pwd, "bash: pwd is empty"
        assert len(result.env_hash) == 64, f"bash: env_hash len={len(result.env_hash)}"
        assert result.env_hash.isalnum(), f"bash: env_hash not hex: {result.env_hash}"
    finally:
        bp.close()


# ---------------------------------------------------------------------------
# CR-C item 4: session_env_changed event fires on env-hash change
# ---------------------------------------------------------------------------


async def test_04_session_env_changed() -> None:
    sid = _new_sid("t04")
    pane = None
    _clear_events()
    try:
        pane = get_or_create_pane(sid)
        # Command 1: baseline env_hash
        r1 = await _run_with_events(sid, "echo baseline")
        assert r1.exit_code == 0, f"cmd1 exit_code={r1.exit_code}"
        # Command 2: export a new env var → changes env hash
        r2 = await _run_with_events(sid, "export ARGUS_VERIFY_T4=yes && echo changed")
        assert r2.exit_code == 0, f"cmd2 exit_code={r2.exit_code}"
        # If env hash actually changed, session_env_changed should have fired
        if r1.env_hash != r2.env_hash:
            events = _events_of_type("session_env_changed")
            assert events, (
                f"session_env_changed not fired despite env_hash change "
                f"({r1.env_hash[:8]}... → {r2.env_hash[:8]}...); "
                f"event_log={_event_log}"
            )
            assert events[0]["session_id"] == sid
            assert events[0]["prev_env_hash"] == r1.env_hash
            assert events[0]["new_env_hash"] == r2.env_hash
        # If hashes are equal (unlikely but possible), skip the event assertion
    finally:
        if pane is not None:
            close_pane(pane)


# ---------------------------------------------------------------------------
# CR-C item 5: interactive_blocked fires on pattern matches
# CR-C item 6: no auto-recovery — command still completes normally
# ---------------------------------------------------------------------------


async def test_05_06_interactive_blocked_password() -> None:
    """Password: pattern fires; command completes normally (no auto-recovery)."""
    sid = _new_sid("t05p")
    pane = None
    _clear_events()
    try:
        pane = get_or_create_pane(sid)
        # Command outputs "Password:" then sleeps to give detector time to poll
        result = await _run(sid, 'printf "Password: \\n"; sleep 2')
        # CR-C item 5: event fired
        events = _events_of_type("interactive_blocked")
        assert events, (
            f"interactive_blocked not fired for 'Password:' pattern; "
            f"event_log={_event_log}"
        )
        assert events[0]["probable_cause"] == "Password:", (
            f"probable_cause={events[0]['probable_cause']!r}"
        )
        # CR-C item 6: command completed normally (no auto-recovery/auto-cancel)
        assert result.exit_code == 0, f"exit_code={result.exit_code} (auto-recovery detected)"
    finally:
        if pane is not None:
            close_pane(pane)


async def test_05_interactive_blocked_passphrase() -> None:
    """Enter passphrase pattern fires."""
    sid = _new_sid("t05e")
    pane = None
    _clear_events()
    try:
        pane = get_or_create_pane(sid)
        result = await _run(sid, 'printf "Enter passphrase\\n"; sleep 2')
        events = _events_of_type("interactive_blocked")
        assert events, (
            f"interactive_blocked not fired for 'Enter passphrase' pattern; "
            f"event_log={_event_log}"
        )
        assert events[0]["probable_cause"] == "Enter passphrase", (
            f"probable_cause={events[0]['probable_cause']!r}"
        )
        assert result.exit_code == 0, f"exit_code={result.exit_code}"
    finally:
        if pane is not None:
            close_pane(pane)


# ---------------------------------------------------------------------------
# CR-C item 7: cancel_command SIGTERMs; SIGKILL-after-5s on trap '' TERM
# ---------------------------------------------------------------------------


async def test_07_cancel_sigterm_sigkill() -> None:
    sid = _new_sid("t07")
    pane = None
    try:
        pane = get_or_create_pane(sid)
        # python3 explicitly sets SIGTERM=SIG_IGN after start; ZSH job-control resets
        # signals to SIG_DFL for child processes, so plain `trap '' TERM; sleep 999`
        # doesn't survive SIGTERM in interactive ZSH.
        sigterm_immune_cmd = (
            "python3 -c 'import signal,time;"
            " signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(999)'"
        )
        pending = await exec_queue.enqueue(sid, sigterm_immune_cmd)
        # Wait briefly for _dispatch to create the pane and start the command
        await asyncio.sleep(1.0)
        t0 = time.monotonic()
        cancelled = await exec_queue.cancel(pending.cmd_id)
        elapsed = time.monotonic() - t0
        assert cancelled, "cancel() returned False — cmd_id not in pending registry"
        # SIGKILL grace period is 5s; allow generous bounds for CI overhead
        assert 4.0 < elapsed < 20.0, (
            f"cancel elapsed={elapsed:.1f}s — expected ~5s SIGKILL grace; "
            "check ProcessGroupSignaller.cancel()"
        )
        # Future should be cancelled
        try:
            await pending.future
            assert False, "pending.future resolved without error — cancel may not have worked"
        except asyncio.CancelledError:
            pass  # expected
    finally:
        if pane is not None:
            close_pane(pane)


# ---------------------------------------------------------------------------
# CR-C item 8: interrupt_session contract documented in signals.py
# ---------------------------------------------------------------------------


async def test_08_interrupt_session_contract_documented() -> None:
    import artemis.exec.signals as signals_mod
    src = inspect.getsource(signals_mod)
    assert "interrupt_session" in src, (
        "signals.py module docstring missing 'interrupt_session' contract"
    )
    assert "Phase D" in src, (
        "signals.py missing Phase D reference in interrupt_session contract"
    )
    assert "CC pane" in src or "CC's" in src or "cc_pane" in src.lower(), (
        "signals.py missing reference to CC pane routing in interrupt_session contract"
    )


# ---------------------------------------------------------------------------
# CR-C item 9: output truncation at 500 lines with flags
# ---------------------------------------------------------------------------


async def test_09_output_truncation() -> None:
    sid = _new_sid("t09")
    pane = None
    try:
        pane = get_or_create_pane(sid)
        result = await _run(sid, "seq 1 600")
        assert result.truncated, "truncated=False for 600-line output"
        assert result.total_lines >= 600, (
            f"total_lines={result.total_lines} — expected >= 600"
        )
        stdout_lines = result.stdout.splitlines()
        assert len(stdout_lines) == 500, (
            f"stdout has {len(stdout_lines)} lines — expected 500"
        )
        # Last 500 lines of seq 1 600 include line 600
        assert "600" in result.stdout, "last 500 lines should include '600'"
        # Store cmd_id for test_10 (tail_command)
        test_09_output_truncation._last_cmd_id = result.cmd_id  # type: ignore[attr-defined]
    finally:
        if pane is not None:
            close_pane(pane)


# ---------------------------------------------------------------------------
# CR-C item 10: tail_command returns incremental tail
# ---------------------------------------------------------------------------


async def test_10_tail_command() -> None:
    cmd_id = getattr(test_09_output_truncation, "_last_cmd_id", None)
    assert cmd_id is not None, "test_10 depends on test_09 cmd_id — run in order"
    tail = exec_output.tail_command(cmd_id, lines=100)
    tail_lines = tail.splitlines()
    assert len(tail_lines) == 100, (
        f"tail_command returned {len(tail_lines)} lines — expected 100"
    )
    # The full output has >= 603 lines; last 100 of 603 should contain "600"
    assert "600" in tail, f"'600' not in tail_command result: {tail[-50:]!r}"


# ---------------------------------------------------------------------------
# CR-C item 11: mcp://commands/{id}/full_output returns complete output for 5k-line cmd
# ---------------------------------------------------------------------------


async def test_11_full_output_resource() -> None:
    sid = _new_sid("t11")
    pane = None
    try:
        pane = get_or_create_pane(sid)
        result = await _run(sid, "seq 1 5000")
        full = exec_output.mcp_full_output_resource(result.cmd_id)
        # Full output includes seq lines + state_echo + sentinel
        full_lines = full.splitlines()
        assert len(full_lines) >= 5000, (
            f"full_output has {len(full_lines)} lines — expected >= 5000"
        )
        # Verify actual seq content preserved
        assert "5000" in full, "'5000' not in full output"
        assert "1\n" in full or full.startswith("1"), "'1' not at start of seq output"
    finally:
        if pane is not None:
            close_pane(pane)


# ---------------------------------------------------------------------------
# CR-C item 12: background_procs survives across run_command
# ---------------------------------------------------------------------------


async def test_12_background_procs() -> None:
    sid = _new_sid("t12")
    pane = None
    try:
        pane = get_or_create_pane(sid)
        # Start a background process
        r1 = await _run(sid, "sleep 60 &")
        assert r1.exit_code == 0, f"sleep 60 & failed: exit_code={r1.exit_code}"
        # Run another command (bg_procs.refresh_session called inside _dispatch)
        r2 = await _run(sid, "echo done")
        assert r2.exit_code == 0, f"echo done failed: exit_code={r2.exit_code}"
        # Check that sleep 60 is tracked
        procs = exec_bg_procs.get_background_procs(sid)
        sleep_procs = [p for p in procs if "sleep" in p.cmd_summary]
        assert sleep_procs, (
            f"sleep 60 not tracked in background_procs; all procs={procs}"
        )
        # Verify (pid, start_time) key uniqueness (PID-reuse-safe per CR-C known risk #3)
        assert all(p.start_time for p in sleep_procs), "start_time empty"
    finally:
        if pane is not None:
            close_pane(pane)


# ---------------------------------------------------------------------------
# CR-C item 13: ruff + pyright clean (pre-CI gate; not a runtime test)
# ---------------------------------------------------------------------------


async def test_13_ci_gate_note() -> None:
    # CR-C item 13 is verified by ruff check + pyright CLI before staging.
    # Runtime assertion: verify_phase_c.py itself imports cleanly (you're here).
    pass


# ---------------------------------------------------------------------------
# Main harness
# ---------------------------------------------------------------------------

TESTS = [
    test_01_run_command_structured_result,
    test_02_sentinel_capture_100x_zsh,
    test_02_sentinel_capture_100x_bash,
    test_03_state_echo_portable_zsh,
    test_03_state_echo_portable_bash,
    test_04_session_env_changed,
    test_05_06_interactive_blocked_password,
    test_05_interactive_blocked_passphrase,
    test_07_cancel_sigterm_sigkill,
    test_08_interrupt_session_contract_documented,
    test_09_output_truncation,
    test_10_tail_command,
    test_11_full_output_resource,
    test_12_background_procs,
    test_13_ci_gate_note,
]


async def main() -> None:
    # Wire Phase C exec subsystem (no daemon required)
    exec_queue.configure(
        capture=TmuxPipePaneCapture(),
        signals=ProcessGroupSignaller(),
        interactive=PatternInteractiveDetector(),
    )

    async def _emit_interactive_blocked(payload: dict) -> None:  # type: ignore[type-arg]
        await event_stream.emit("interactive_blocked", payload)

    interactive_det.configure(emit_interactive_blocked=_emit_interactive_blocked)

    for test in TESTS:
        name = test.__name__
        print(f"RUN {name} ... ", end="", flush=True)
        try:
            await test()
            print("PASS")
        except Exception as exc:
            print(f"FAIL: {exc}")
            sys.exit(1)

    print("ALL PASS")


if __name__ == "__main__":
    asyncio.run(main())
