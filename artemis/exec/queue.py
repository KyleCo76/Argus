"""Per-session serial command queue for stateful exec pane dispatch.

Each session_id gets one asyncio.Lock (lazy-created). Commands for the same
session serialize; different sessions run in parallel. The queue composes
pane.py (exec pane) and state_echo.py (PWD/env tracking) and defines Protocols
for W2 (capture) and W3 (signals + interactive detection) to implement.

W4 wires concrete implementations by calling configure() at MCP-tool setup.
Until then, all stubs raise NotImplementedError on every method call.

Sentinel constants are defined here (not in capture.py) because queue.py emits
them; W2's capture.py imports them for sentinel-bracketed region extraction.
"""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from dataclasses import dataclass
from typing import Protocol

from artemis.exec.bg_procs import refresh_session
from artemis.exec.output import record_full_output, truncate
from artemis.exec.pane import get_or_create_pane, send_line
from artemis.exec.state_echo import STATE_ECHO_BLOCK, parse_state_echo

# ---------------------------------------------------------------------------
# Sentinel format strings (module constants — W2's capture.py imports these)
# ---------------------------------------------------------------------------

SENTINEL_BEGIN: str = "__ARTEMIS_BEGIN_{cmd_id}__"
SENTINEL_END: str = "__ARTEMIS_END_{cmd_id}__ exit=$?"

# ---------------------------------------------------------------------------
# Protocols for W2 and W3 to implement (injected via configure())
# ---------------------------------------------------------------------------


class CaptureSink(Protocol):
    """W2 (capture.py) implements. Manages tmux pipe-pane for one command
    lifecycle; returns the sentinel-bracketed captured region on end()."""

    async def begin(self, pane_id: str, cmd_id: str) -> None: ...

    async def end(self, pane_id: str, cmd_id: str) -> str: ...


class SignalHandler(Protocol):
    """W3 (signals.py) implements. Cancels a running command via SIGTERM →
    SIGKILL-after-5s to the command's process group."""

    async def cancel(self, pane_id: str, cmd_id: str) -> None: ...


class InteractiveDetector(Protocol):
    """W3 (interactive_detector.py) implements. Watches for interactive prompts
    or 15s silent-wait threshold; emits interactive_blocked on match."""

    async def watch(self, pane_id: str, cmd_id: str) -> None: ...


# ---------------------------------------------------------------------------
# Stub implementations — raise NotImplementedError; replaced by W4
# ---------------------------------------------------------------------------


class _StubCapture:
    # TODO(W4): replace with concrete CaptureSink from W2's capture.py

    async def begin(self, pane_id: str, cmd_id: str) -> None:
        raise NotImplementedError("CaptureSink not wired; call configure() first")

    async def end(self, pane_id: str, cmd_id: str) -> str:
        raise NotImplementedError("CaptureSink not wired; call configure() first")


class _StubSignals:
    # TODO(W4): replace with concrete SignalHandler from W3's signals.py

    async def cancel(self, pane_id: str, cmd_id: str) -> None:
        raise NotImplementedError("SignalHandler not wired; call configure() first")


class _StubInteractive:
    # TODO(W4): replace with concrete InteractiveDetector from W3

    async def watch(self, pane_id: str, cmd_id: str) -> None:
        raise NotImplementedError(
            "InteractiveDetector not wired; call configure() first"
        )


# ---------------------------------------------------------------------------
# Module-level dependency injection state (default: stubs until W4 wires)
# ---------------------------------------------------------------------------

_capture: CaptureSink = _StubCapture()
_signals: SignalHandler = _StubSignals()
_interactive: InteractiveDetector = _StubInteractive()


def configure(
    *,
    capture: CaptureSink,
    signals: SignalHandler,
    interactive: InteractiveDetector,
) -> None:
    """Wire concrete Protocol implementations. W4 calls at MCP-tool setup."""
    global _capture, _signals, _interactive
    _capture = capture
    _signals = signals
    _interactive = interactive


# ---------------------------------------------------------------------------
# Per-session lock registry (lazy-created; no await in _get_lock — race-safe)
# ---------------------------------------------------------------------------

_locks: dict[str, asyncio.Lock] = {}


def _get_lock(session_id: str) -> asyncio.Lock:
    if session_id not in _locks:
        _locks[session_id] = asyncio.Lock()
    return _locks[session_id]


# ---------------------------------------------------------------------------
# Public data types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CommandResult:
    cmd_id: str
    stdout: str
    exit_code: int | None  # None if killed by signal
    pwd: str
    env_hash: str
    truncated: bool    # W2's output.py sets True when 500-line bound applied
    total_lines: int


@dataclass
class PendingCommand:
    """Handle for a queued command. future resolves to CommandResult."""

    cmd_id: str
    session_id: str
    command: str
    submitted_at: float        # time.monotonic() at enqueue time
    future: asyncio.Future[CommandResult]
    pane_id: str | None = None  # set by _dispatch after pane creation; used by cancel()


# ---------------------------------------------------------------------------
# Cancel-by-cmd-id registry (W4-introduced; populated by enqueue/cleaned by _dispatch)
# ---------------------------------------------------------------------------

_pending_by_cmd_id: dict[str, "PendingCommand"] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def enqueue(
    session_id: str,
    command: str,
    *,
    timeout: float | None = None,
) -> PendingCommand:
    """Schedule command on the session's serial queue. Returns immediately.

    The returned PendingCommand.future resolves to CommandResult on success,
    or to an exception on failure. To cancel before dispatch begins, call
    pending.future.cancel().
    """
    loop = asyncio.get_running_loop()
    cmd_id = uuid.uuid4().hex
    future: asyncio.Future[CommandResult] = loop.create_future()
    pending = PendingCommand(
        cmd_id=cmd_id,
        session_id=session_id,
        command=command,
        submitted_at=time.monotonic(),
        future=future,
    )
    _pending_by_cmd_id[cmd_id] = pending
    asyncio.create_task(
        _dispatch(pending, _capture, _signals, _interactive, timeout),
        name=f"artemis-exec-{session_id[:8]}-{cmd_id[:8]}",
    )
    return pending


async def cancel(cmd_id: str) -> bool:
    """Cancel an in-flight command by cmd_id.

    Returns True if cancellation was initiated, False if cmd_id not found
    (already completed or never enqueued). Sends SIGTERM → SIGKILL-after-5s
    to the command's process group via the configured SignalHandler.
    """
    pending = _pending_by_cmd_id.get(cmd_id)
    if pending is None:
        return False
    if not pending.future.done():
        pending.future.cancel()
        if pending.pane_id is not None:
            await _signals.cancel(pending.pane_id, cmd_id)
    return True


# ---------------------------------------------------------------------------
# Internal dispatch — serialized per-session via asyncio.Lock
# ---------------------------------------------------------------------------


async def _dispatch(
    pending: PendingCommand,
    capture: CaptureSink,
    signals: SignalHandler,
    interactive: InteractiveDetector,
    timeout: float | None = None,
) -> None:
    """Acquire session lock and execute one command. Dispatch order per brief §4 File 3:

      1. Acquire session lock (async with _get_lock)
      2. Lazy-spawn exec pane for session_id
      3. capture.begin(pane_id, cmd_id)             # TODO(W2): wire capture sink
      4. send_line(pane, echo open_sentinel)          # echo → stdout; substring-match works
      5. send_line(pane, command)
      5b. send_line(pane, '_argus_ec=$?')            # save exit code before STATE_ECHO_BLOCK
      5c. clear preexec_functions so printf output is at line-start for _PWD_RE
      6. send_line(pane, STATE_ECHO_BLOCK)
      6b. restore preexec_functions
      7. send_line(pane, echo end-sentinel with $_argus_ec)  # echo → stdout has digit
      8. concurrent: interactive.watch + capture.end # TODO(W3): wire interactive
      9. parse captured_region -> CommandResult
     10. resolve pending.future

    Checks pending.future.cancelled() at every await point; short-circuits if
    the caller cancelled before or during dispatch.
    """
    lock = _get_lock(pending.session_id)
    async with lock:
        if pending.future.cancelled():
            _pending_by_cmd_id.pop(pending.cmd_id, None)
            return

        pane = get_or_create_pane(pending.session_id)
        pane_id = pane.pane_id
        pending.pane_id = pane_id
        cmd_id = pending.cmd_id
        open_sentinel = SENTINEL_BEGIN.format(cmd_id=cmd_id)

        try:
            # TODO(W2): wire capture sink — begin() attaches tmux pipe-pane
            await capture.begin(pane_id, cmd_id)

            if pending.future.cancelled():
                return

            send_line(pane, f'echo "{open_sentinel}"')  # echo → stdout for substring-match
            send_line(pane, pending.command)
            send_line(pane, '_argus_ec=$?')  # save before STATE_ECHO_BLOCK clobbers $?
            # Clear preexec_functions so printf output is at line-start (no tmux title escapes)
            send_line(pane, '__argus_pef=("${preexec_functions[@]}"); preexec_functions=()')
            send_line(pane, STATE_ECHO_BLOCK)
            send_line(pane, 'preexec_functions=("${__argus_pef[@]}")')  # restore hooks
            send_line(pane, f'echo "__ARTEMIS_END_{cmd_id}__ exit=$_argus_ec"')

            if pending.future.cancelled():
                # TODO(W3): wire signal escalation — cancel() SIGTERMs process group
                await signals.cancel(pane_id, cmd_id)
                return

            # TODO(W3): wire interactive detection — runs concurrently with capture
            watch_task = asyncio.create_task(
                interactive.watch(pane_id, cmd_id),
                name=f"artemis-watch-{cmd_id[:8]}",
            )

            try:
                if timeout is not None:
                    captured_region = await asyncio.wait_for(
                        capture.end(pane_id, cmd_id), timeout=timeout
                    )
                else:
                    captured_region = await capture.end(pane_id, cmd_id)
            finally:
                watch_task.cancel()

            if pending.future.cancelled():
                return

            refresh_session(pending.session_id, pane_id)

            state = parse_state_echo(captured_region)

            exit_match = re.search(
                rf"__ARTEMIS_END_{re.escape(cmd_id)}__ exit=(\d+)",
                captured_region,
            )
            exit_code: int | None = int(exit_match.group(1)) if exit_match else None

            record_full_output(cmd_id, captured_region)
            bounded = truncate(captured_region)

            result = CommandResult(
                cmd_id=cmd_id,
                stdout=bounded.stdout,
                exit_code=exit_code,
                pwd=state.pwd,
                env_hash=state.env_hash,
                truncated=bounded.truncated,
                total_lines=bounded.total_lines,
            )

            if not pending.future.cancelled():
                pending.future.set_result(result)

        except Exception as exc:
            if not pending.future.cancelled():
                pending.future.set_exception(exc)
        finally:
            _pending_by_cmd_id.pop(pending.cmd_id, None)
