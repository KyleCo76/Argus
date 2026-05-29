"""Process supervisor for the Argus daemon.

Linux-only: raises RuntimeError at module import on non-Linux (sys.platform != 'linux').

Design:
- Dedicated OS thread polls os.waitpid(-1, WNOHANG) at _POLL_INTERVAL for child exits
- asyncio bridge via asyncio.run_coroutine_threadsafe for on_exit delivery
- Every spawned process gets pdeathsig=SIGKILL via prctl(PR_SET_PDEATHSIG) between
  os.fork() and os.execvpe() — Argus daemon crash → all children killed (no orphans)
- Python 3.12+: uses os.fork() + os.execvpe() directly; preexec_fn is deprecated in
  multithreaded processes and Argus is multithreaded from ProcessSupervisor.__init__
"""

import asyncio
import ctypes
import fcntl
import logging
import os
import signal
import sys
import threading
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

# ── Linux-only guard ─────────────────────────────────────────────────────────

if sys.platform != "linux":
    raise RuntimeError("Argus supervisor requires Linux (PR_SET_PDEATHSIG)")

_log = logging.getLogger(__name__)

# ── prctl binding ────────────────────────────────────────────────────────────

PR_SET_PDEATHSIG: int = 1

_libc = ctypes.CDLL("libc.so.6", use_errno=True)
_libc.prctl.restype = ctypes.c_int
_libc.prctl.argtypes = [
    ctypes.c_int,
    ctypes.c_ulong,
    ctypes.c_ulong,
    ctypes.c_ulong,
    ctypes.c_ulong,
]

# Capture signal constants at module level so the same names used as parameters
# in method signatures (e.g. kill(signal=...)) never shadow the module values.
_SIGKILL: int = signal.SIGKILL
_SIGTERM: int = signal.SIGTERM

_STDERR_TAIL: int = 4096  # bytes kept from child stderr for autopsy
_POLL_INTERVAL: float = 0.05  # seconds between waitpid polls


def _set_pdeathsig_sigkill() -> None:
    """Call prctl(PR_SET_PDEATHSIG, SIGKILL) in the child between fork and exec.

    Must be called after os.setsid() and before os.execvpe(). Causes the kernel
    to deliver SIGKILL to the child if the parent (Argus daemon) exits for any
    reason — preventing orphan plugin processes.
    """
    ret: int = _libc.prctl(PR_SET_PDEATHSIG, _SIGKILL, 0, 0, 0)
    if ret != 0:
        errno = ctypes.get_errno()
        raise OSError(errno, "prctl(PR_SET_PDEATHSIG, SIGKILL) failed")


# ── Public dataclasses ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class ProcessHandle:
    """Opaque handle to a supervised child process."""

    pid: int
    name: str          # caller-supplied identifier; surfaces in audit log + logs
    started_at: float  # time.monotonic() at fork; for uptime + crash-loop detection

    def is_alive(self) -> bool:
        """Cheap process-table check via os.kill(pid, 0)."""
        try:
            os.kill(self.pid, 0)
            return True
        except OSError:
            return False


@dataclass(frozen=True)
class ExitInfo:
    """Exit details delivered to the on_exit callback after the child is reaped."""

    handle: ProcessHandle
    exit_code: int | None  # None if the process was killed by a signal
    signal: int | None     # None if the process exited normally
    runtime_seconds: float
    last_stderr: bytes     # last ~4 KB of stderr; best-effort autopsy data


# ── Internal record ──────────────────────────────────────────────────────────


@dataclass
class _ChildRecord:
    handle: ProcessHandle
    on_exit: Callable[[ExitInfo], Coroutine[Any, Any, None]] | None
    stderr_r: int  # read end of the stderr pipe; closed by supervisor after drain


# ── ProcessSupervisor ────────────────────────────────────────────────────────


class ProcessSupervisor:
    """Cross-thread process supervisor. Owns a dedicated OS thread for SIGCHLD/waitpid
    handling; bridges back to asyncio via run_coroutine_threadsafe for on_exit delivery.

    Linux-only. Raises RuntimeError at module import on non-Linux platforms.

    Usage::

        supervisor = ProcessSupervisor()
        handle = await supervisor.spawn("my-plugin", ["/usr/bin/plugin", "--arg"])
        ...
        await supervisor.kill(handle)
        await supervisor.stop()
    """

    def __init__(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        if loop is None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = asyncio.get_event_loop()
        self._loop = loop
        # pid → child record; protected by _lock for concurrent spawn() callers
        self._children: dict[int, _ChildRecord] = {}
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._stopped = False
        self._thread = threading.Thread(
            target=self._waitpid_loop,
            name="artemis-supervisor-waitpid",
            daemon=True,
        )
        self._thread.start()

    # ── Private: waitpid thread ──────────────────────────────────────────────

    def _drain_stderr(self, fd: int) -> bytes:
        """Non-blocking drain of a stderr pipe fd; returns last _STDERR_TAIL bytes.

        Called after waitpid confirms the child has exited — at that point the
        child's write-end is closed by the OS, so all buffered bytes are readable
        immediately via a non-blocking drain loop.
        """
        flags = fcntl.fcntl(fd, fcntl.F_GETFL)
        fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
        chunks: list[bytes] = []
        try:
            while True:
                try:
                    chunk = os.read(fd, _STDERR_TAIL)
                    if not chunk:
                        break
                    chunks.append(chunk)
                except BlockingIOError:
                    break
        except OSError:
            pass
        data = b"".join(chunks)
        return data[-_STDERR_TAIL:]

    def _handle_child_exit(self, pid: int, status: int) -> None:
        """Called from the waitpid thread once a child has been reaped by the OS."""
        with self._lock:
            record = self._children.pop(pid, None)
        if record is None:
            # Reaped an unknown pid (shouldn't happen; safe to ignore)
            _log.debug("Reaped unknown pid %d — not in supervision table", pid)
            return

        runtime = time.monotonic() - record.handle.started_at

        if os.WIFEXITED(status):
            exit_code: int | None = os.WEXITSTATUS(status)
            exit_signal: int | None = None
        elif os.WIFSIGNALED(status):
            exit_code = None
            exit_signal = os.WTERMSIG(status)
        else:
            exit_code = None
            exit_signal = None

        last_stderr = b""
        try:
            last_stderr = self._drain_stderr(record.stderr_r)
        except Exception:
            _log.debug(
                "stderr drain failed for pid %d (%r)", pid, record.handle.name
            )
        finally:
            try:
                os.close(record.stderr_r)
            except OSError:
                pass

        info = ExitInfo(
            handle=record.handle,
            exit_code=exit_code,
            signal=exit_signal,
            runtime_seconds=runtime,
            last_stderr=last_stderr,
        )

        if record.on_exit is not None:
            try:
                asyncio.run_coroutine_threadsafe(record.on_exit(info), self._loop)
            except Exception:
                _log.exception(
                    "Failed to schedule on_exit for pid %d (%r)",
                    pid,
                    record.handle.name,
                )

    def _waitpid_loop(self) -> None:
        """Dedicated OS thread: polls waitpid(-1, WNOHANG) for child exits.

        Uses WNOHANG + sleep rather than blocking waitpid(-1, 0) so that the
        stop signal (threading.Event) can interrupt the loop cleanly without
        requiring a sentinel child process or platform-specific signal tricks.
        """
        while not self._stop_event.is_set():
            try:
                pid, status = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                # ECHILD: no child processes exist at all right now
                self._stop_event.wait(timeout=_POLL_INTERVAL)
                continue
            except OSError as exc:
                _log.warning("waitpid error: %s", exc)
                self._stop_event.wait(timeout=_POLL_INTERVAL)
                continue

            if pid == 0:
                # Children exist but none have exited yet — sleep and retry
                self._stop_event.wait(timeout=_POLL_INTERVAL)
                continue

            # A child exited; handle without sleeping so back-to-back exits
            # are drained immediately.
            self._handle_child_exit(pid, status)

    # ── Public API ───────────────────────────────────────────────────────────

    async def spawn(
        self,
        name: str,
        argv: list[str],
        *,
        env: dict[str, str] | None = None,
        cwd: str | os.PathLike[str] | None = None,
        on_exit: Callable[[ExitInfo], Coroutine[Any, Any, None]] | None = None,
    ) -> ProcessHandle:
        """Fork + exec a subprocess under supervision. on_exit is scheduled on the
        asyncio loop (the one this supervisor was bound to) when the supervisor
        thread reaps the child via waitpid.

        Sets pdeathsig=SIGKILL on the child via PR_SET_PDEATHSIG between fork and exec.
        Daemon crash → child terminated automatically.

        Safe to call concurrently from multiple asyncio tasks.
        """
        if self._stopped:
            raise RuntimeError("ProcessSupervisor is stopped; cannot spawn")

        # Build exec_env in the parent before fork — dict iteration in the child
        # would technically work but violates the spirit of async-signal-safe
        # programming (avoid non-trivial Python between fork and exec).
        exec_env: dict[str, str] = dict(os.environ) if env is None else env

        stderr_r, stderr_w = os.pipe()
        # Mark both ends close-on-exec so they don't leak into exec'd children
        # beyond our immediate child (the child intentionally inherits stderr_w
        # before closing it after dup2; FD_CLOEXEC would close it at exec, which
        # is also fine since we dup2 first).
        os.set_inheritable(stderr_r, False)
        os.set_inheritable(stderr_w, True)

        started_at = time.monotonic()

        try:
            pid = os.fork()
        except Exception:
            os.close(stderr_r)
            os.close(stderr_w)
            raise

        if pid == 0:
            # ── Child process ────────────────────────────────────────────────
            # Only async-signal-safe operations are safe between fork and exec
            # in a multithreaded process. CPython itself (malloc, GIL, gc) is
            # NOT async-signal-safe, but in practice exec follows immediately
            # so the window is tiny. Minimize Python work here.
            try:
                # Redirect stderr → pipe write-end so supervisor can drain it
                if stderr_w != 2:
                    os.dup2(stderr_w, 2)
                    os.close(stderr_w)
                os.close(stderr_r)

                # Silence stdin + stdout (plugin comms go over ZMQ-UDS per a2)
                devnull_fd = os.open(os.devnull, os.O_RDWR)
                if devnull_fd != 0:
                    os.dup2(devnull_fd, 0)
                if devnull_fd != 1:
                    os.dup2(devnull_fd, 1)
                if devnull_fd > 2:
                    os.close(devnull_fd)

                # New session: detach from parent's controlling terminal
                os.setsid()

                # pdeathsig=SIGKILL: kernel sends SIGKILL to this process if the
                # parent (Argus daemon) exits for any reason. Called after setsid
                # so reparenting to init (which setsid does NOT trigger, but
                # daemon double-fork would) doesn't accidentally clear the flag.
                _set_pdeathsig_sigkill()

                if cwd is not None:
                    os.chdir(cwd)

                # Replace this child image — no Python code runs after this line
                os.execvpe(argv[0], argv, exec_env)

            except Exception as exc:
                # Last resort: write the error to stderr before exiting so the
                # supervisor can surface it via last_stderr in the ExitInfo.
                try:
                    os.write(2, f"artemis: exec failed for {name!r}: {exc}\n".encode())
                except OSError:
                    pass
            finally:
                os._exit(127)

        # ── Parent process ────────────────────────────────────────────────────
        os.close(stderr_w)

        handle = ProcessHandle(pid=pid, name=name, started_at=started_at)
        with self._lock:
            self._children[pid] = _ChildRecord(
                handle=handle,
                on_exit=on_exit,
                stderr_r=stderr_r,
            )

        _log.debug("Spawned %r pid=%d", name, pid)
        return handle

    async def kill(
        self,
        handle: ProcessHandle,
        *,
        signal: int = _SIGTERM,
        grace_seconds: float = 5.0,
    ) -> None:
        """Send signal; escalate to SIGKILL after grace_seconds if still alive.
        Returns when the process is confirmed dead (or grace_seconds elapsed and
        SIGKILL was sent; the on_exit callback fires asynchronously later)."""
        try:
            os.kill(handle.pid, signal)
        except ProcessLookupError:
            return  # Already gone before we could signal it

        deadline = time.monotonic() + grace_seconds
        while time.monotonic() < deadline:
            if not handle.is_alive():
                return
            await asyncio.sleep(0.05)

        # Grace period elapsed; send unconditional SIGKILL
        try:
            os.kill(handle.pid, _SIGKILL)
        except ProcessLookupError:
            pass  # Died between last liveness check and SIGKILL

    async def stop(self) -> None:
        """Shut down the supervisor: signal the OS thread to exit; wait for it to join;
        do NOT kill any still-running spawned processes (caller's responsibility).
        Idempotent; subsequent spawn() calls raise RuntimeError."""
        if self._stopped:
            return
        self._stopped = True
        self._stop_event.set()
        # Join in a thread-pool worker so the event loop is not blocked
        await asyncio.to_thread(self._thread.join)
        _log.debug("ProcessSupervisor stopped")
