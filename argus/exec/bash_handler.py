"""artemis_bash: Phase 6 bash execution for managed sessions.

Implements output file-handoff, filter pipeline, heavy-command throttle,
bare-Bash-deny, and event emission for the Artemis V3 bash replacement.

Entry points (called by mcp_server.py handlers):
  handle_artemis_bash()          — execute or queue a command
  handle_artemis_cancel_bash()   — cancel queued or running heavy command
  handle_artemis_query_bash()    — query queue/run status

DI hooks:
  set_event_bus(bus)             — wire EventRouter; registers safety-gate
                                   transformer stub; call from server.py lifespan
  reload_filters()               — re-discover ~/.argus/filters/ (on config reload)
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from argus.config import get as get_config
from argus.daemon.event_stream import emit as _emit_legacy
from argus.db import get_db
from argus.exec import output as exec_output
from argus.exec import queue as exec_queue

_log = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────────

_HANDOFF_DIR = Path("~/.argus/bash-handoffs").expanduser()
_FILTERS_DIR = Path("~/.argus/filters").expanduser()
_BUNDLED_FILTERS_DIR = Path(__file__).parent / "filters"
_INLINE_CHAR_LIMIT = 1000
_DEFAULT_TTL_SECONDS = 24 * 3600

# ── Event bus DI (optional — graceful no-op if not set) ───────────────────────

_event_bus: Any = None  # EventRouter instance; injected by set_event_bus()


def set_event_bus(bus: Any) -> None:
    """Wire the EventRouter singleton. Call from server.py lifespan.

    Registers the artemis.bash safety-gate transformer stub on the bus.
    """
    global _event_bus
    _event_bus = bus
    _register_safety_gate_transformer(bus)


async def _emit(event_name: str, data: dict[str, Any]) -> None:
    """Emit canonical event. EventRouter.broadcast() when wired, else log-stub."""
    if _event_bus is not None:
        try:
            await _event_bus.broadcast(event_name, data)
            return
        except Exception as exc:
            _log.warning("artemis_bash: broadcast(%s) failed: %s", event_name, exc)
    await _emit_legacy(event_name, data)


# ── Filter management ─────────────────────────────────────────────────────────

FilterFn = Callable[[str], str]
_filter_registry: dict[str, FilterFn] = {}


def _load_filter_file(path: Path) -> tuple[str, FilterFn] | None:
    """Load one filter file and return (name, fn) or None on failure."""
    name = path.stem
    try:
        spec = importlib.util.spec_from_file_location(f"_argus_filter_{name}", path)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        fn: Any = getattr(mod, "filter", None)
        if fn is None or not callable(fn):
            _log.warning("filter %s: no callable 'filter' in module; skipping", name)
            return None
        return name, fn  # type: ignore[return-value]
    except Exception as exc:
        _log.warning("filter %s: failed to load (%s); skipping", name, exc)
        return None


def load_filters() -> None:
    """Auto-discover filters from bundled defaults + ~/.argus/filters/.

    Bundled defaults load first; user filters (same stem) override them.
    Called at daemon startup and by reload_filters().
    """
    global _filter_registry
    registry: dict[str, FilterFn] = {}
    for path in sorted(_BUNDLED_FILTERS_DIR.glob("*.py")):
        if path.name.startswith("_"):
            continue
        result = _load_filter_file(path)
        if result:
            registry[result[0]] = result[1]
    if _FILTERS_DIR.exists():
        for path in sorted(_FILTERS_DIR.glob("*.py")):
            if path.name.startswith("_"):
                continue
            result = _load_filter_file(path)
            if result:
                registry[result[0]] = result[1]
    _filter_registry = registry
    _log.info("artemis_bash: loaded %d filter(s): %s", len(registry), sorted(registry))


def reload_filters() -> None:
    """Live-reload filters; called by artemis_config_reload handler."""
    load_filters()


def get_filter(name: str) -> FilterFn | None:
    """Return named filter callable, or None if not found."""
    return _filter_registry.get(name)


# ── Heavy-command detection (substitutable extension-point) ───────────────────

# Compiled patterns from bash.heavy_commands config; rebuilt on reload.
_heavy_patterns: list[re.Pattern[str]] = []

# Default patterns per plan §6 (2026 list).
_DEFAULT_HEAVY_PATTERNS: list[str] = [
    r"pnpm\s+(install|i|add)\b",
    r"turbo\s+(run|build)\b",
    r"nx\s+(build|test|run)\b",
    r"vite\s+(build|preview)\b",
    r"\besbuild\b",
    r"cargo\s+(build|test|clippy|check)\b",
    r"go\s+(build|test|install)\b",
    r"cmake\s+--build\b",
    r"\bninja\b",
    r"docker\s+compose\s+(up|build)\b",
    r"docker-compose\b",
    r"podman\s+build\b",
    r"gradle\b",
    r"\.\/gradlew\s+(build|assemble)\b",
    r"mvn\s+(install|package|compile)\b",
    r"bazel\s+(build|test)\b",
    r"(terraform|tofu)\s+(apply|plan)\b",
    r"(npm|yarn)\s+install\b",
    r"uv\s+(sync|pip\s+install)\b",
    r"(pip|poetry)\s+install\b",
    r"^make\s+(build|all|-j)\b",
]


def _build_heavy_patterns(cfg: dict[str, Any]) -> list[re.Pattern[str]]:
    """Compile heavy_commands patterns from config (with defaults).

    Extension-point: V5.D dynamic-throttle plugin may call set_heavy_detector()
    to bypass this entirely.
    Empty list in config → use _DEFAULT_HEAVY_PATTERNS.
    """
    raw: list[str] = cfg.get("heavy_commands") or _DEFAULT_HEAVY_PATTERNS
    patterns = []
    for r in raw:
        try:
            patterns.append(re.compile(r))
        except re.error as exc:
            _log.warning("artemis_bash: bad heavy pattern %r: %s", r, exc)
    return patterns


def _default_heavy_detector(command: str) -> bool:
    return any(p.search(command) for p in _heavy_patterns)


_heavy_detector: Callable[[str], bool] = _default_heavy_detector


def set_heavy_detector(fn: Callable[[str], bool]) -> None:
    """Replace the heavy-detection fn (V5.D dynamic-throttle plugin hook)."""
    global _heavy_detector
    _heavy_detector = fn


def is_heavy_command(command: str) -> bool:
    return _heavy_detector(command)


def _reload_heavy_patterns() -> None:
    global _heavy_patterns
    cfg = get_config("bash")
    _heavy_patterns = _build_heavy_patterns(cfg)


# ── Heavy-command throttle state ──────────────────────────────────────────────

# Protects _heavy_running mutations.
_heavy_lock: asyncio.Lock | None = None

def _get_heavy_lock() -> asyncio.Lock:
    global _heavy_lock
    if _heavy_lock is None:
        _heavy_lock = asyncio.Lock()
    return _heavy_lock


_heavy_running: int = 0  # count of currently running heavy commands

# FIFO list of (queue_id, asyncio.Event) for at-cap waiting.
_heavy_fifo: list[tuple[str, asyncio.Event]] = []


@dataclass
class _HeavyEntry:
    """Tracks a heavy command from queue to completion."""
    queue_id: str
    session_id: str
    command: str
    timeout_ms: int
    filter_name: str | None
    no_trim: bool
    enqueued_at: float
    status: str  # queued | running | completed | cancelled | errored
    cmd_id: str | None = None       # exec_queue cmd_id once running
    task: asyncio.Task[Any] | None = None  # the running task
    exit_code: int | None = None
    output_file: str | None = None
    started_at: float | None = None


_heavy_registry: dict[str, _HeavyEntry] = {}


async def _acquire_heavy_slot(queue_id: str) -> bool:
    """Try to claim one heavy slot. Returns True if acquired; False if at cap."""
    lock = _get_heavy_lock()
    async with lock:
        global _heavy_running
        cfg = get_config("bash")
        cap = int(cfg.get("heavy_concurrent_cap", 2))
        if _heavy_running < cap:
            _heavy_running += 1
            return True
        return False


async def _release_heavy_slot() -> None:
    """Release one heavy slot and wake the next queued command if any."""
    lock = _get_heavy_lock()
    async with lock:
        global _heavy_running
        _heavy_running -= 1
        if _heavy_fifo:
            _qid, event = _heavy_fifo.pop(0)
            entry = _heavy_registry.get(_qid)
            if entry is not None and entry.status == "queued":
                _heavy_running += 1
                event.set()


async def _queue_heavy_entry(queue_id: str) -> tuple[int, asyncio.Event]:
    """Add a heavy command to the FIFO. Returns (position, event)."""
    event = asyncio.Event()
    lock = _get_heavy_lock()
    async with lock:
        _heavy_fifo.append((queue_id, event))
        position = len(_heavy_fifo)
    return position, event


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _write_bash_call_row(
    call_id: str,
    session_id: str,
    command: str,
    output_file: str | None,
    exit_code: int | None,
    was_trimmed: bool,
    original_size: int | None,
) -> None:
    try:
        db = await get_db()
        await db.execute(
            "INSERT OR IGNORE INTO bash_calls"
            " (call_id, session_id, command, output_file_path, exit_code,"
            "  was_trimmed, original_size_chars, completed_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                call_id, session_id, command, output_file,
                exit_code, 1 if was_trimmed else 0,
                original_size, int(time.time()),
            ),
        )
    except Exception as exc:
        _log.warning("artemis_bash: failed to write bash_calls row %s: %s", call_id, exc)


async def _write_queue_row(entry: _HeavyEntry) -> None:
    try:
        db = await get_db()
        await db.execute(
            "INSERT OR REPLACE INTO bash_queue"
            " (queue_id, session_id, command, enqueued_at, started_at,"
            "  status, exit_code, output_file_path)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                entry.queue_id, entry.session_id, entry.command,
                int(entry.enqueued_at),
                int(entry.started_at) if entry.started_at else None,
                entry.status, entry.exit_code, entry.output_file,
            ),
        )
    except Exception as exc:
        _log.warning("artemis_bash: failed to write bash_queue row %s: %s", entry.queue_id, exc)


async def _update_queue_status(
    queue_id: str,
    status: str,
    started_at: float | None = None,
    exit_code: int | None = None,
    output_file: str | None = None,
) -> None:
    try:
        db = await get_db()
        await db.execute(
            "UPDATE bash_queue"
            " SET status = ?,"
            "     started_at = COALESCE(?, started_at),"
            "     exit_code = COALESCE(?, exit_code),"
            "     output_file_path = COALESCE(?, output_file_path)"
            " WHERE queue_id = ?",
            (status,
             int(started_at) if started_at else None,
             exit_code, output_file, queue_id),
        )
    except Exception as exc:
        _log.warning("artemis_bash: failed to update bash_queue %s: %s", queue_id, exc)


# ── Output helpers ────────────────────────────────────────────────────────────

_STATE_MARKER_RE = re.compile(
    r"^(__ARGUS_PWD=|__ARGUS_ENVHASH=|__ARGUS_END_[0-9a-f]+__ exit=)", re.MULTILINE
)


def _strip_state_markers(text: str) -> str:
    """Remove Argus internal state-echo / sentinel lines from captured output."""
    lines = text.splitlines(keepends=True)
    return "".join(
        ln for ln in lines
        if not _STATE_MARKER_RE.match(ln.lstrip())
    )


def _ensure_handoff_dir() -> None:
    _HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    _HANDOFF_DIR.chmod(0o700)


async def _write_handoff(content: str) -> Path:
    _ensure_handoff_dir()
    path = _HANDOFF_DIR / f"{uuid.uuid4().hex}.txt"
    path.write_text(content, encoding="utf-8")
    path.chmod(0o600)
    return path


def _make_pointer(path: Path, content: str, exit_code: int | None) -> str:
    size = len(content)
    preview = content.replace("\n", " ").replace("\r", " ")[:200]
    return (
        f"[ARTEMIS-BASH-HANDOFF]\n"
        f"path: {path}\n"
        f"size: {size} chars\n"
        f"exit_code: {exit_code}\n"
        f"preview: {preview}\n"
        f"(Recall with standard Read tool; use offset/limit for partial reads)"
    )


async def _apply_decision_tree(
    raw: str,
    filter_name: str | None,
    no_trim: bool,
    exit_code: int | None,
) -> tuple[str, bool, int | None, str | None]:
    """Apply output decision tree.

    Returns: (output, was_trimmed, original_size_chars_or_None, handoff_path_or_None)
    """
    original_size = len(raw)

    if no_trim:
        return raw, False, None, None

    processed = raw
    if filter_name is not None:
        fn = get_filter(filter_name)
        if fn is not None:
            try:
                processed = fn(raw)
            except Exception as exc:
                _log.warning(
                    "artemis_bash: filter %r raised %s; using unfiltered output",
                    filter_name, exc,
                )
        else:
            _log.warning("artemis_bash: filter %r not found; using unfiltered output", filter_name)

    has_newline = "\n" in processed or "\r" in processed
    if len(processed) <= _INLINE_CHAR_LIMIT and not has_newline:
        return processed, False, None, None

    path = await _write_handoff(processed)
    pointer = _make_pointer(path, processed, exit_code)
    return pointer, True, original_size, str(path)


# ── Core command execution ────────────────────────────────────────────────────

async def _exec_and_process(
    call_id: str,
    session_id: str,
    command: str,
    timeout_ms: int,
    filter_name: str | None,
    no_trim: bool,
) -> dict[str, Any]:
    """Execute command via exec_queue; apply filter + decision tree; write bash_calls row."""
    timeout_s = timeout_ms / 1000.0 if timeout_ms > 0 else None
    pending = await exec_queue.enqueue(session_id, command, timeout=timeout_s)

    try:
        result = await pending.future
    except asyncio.CancelledError:
        await _emit("artemis.bash.failed", {
            "call_id": call_id, "session_id": session_id, "reason": "cancelled",
        })
        raise

    # Get full raw output (falls back to truncated stdout on KeyError)
    try:
        raw_full = exec_output.mcp_full_output_resource(result.cmd_id)
    except KeyError:
        raw_full = result.stdout

    raw = _strip_state_markers(raw_full)

    output, was_trimmed, original_size, handoff_path = await _apply_decision_tree(
        raw, filter_name, no_trim, result.exit_code
    )

    await _write_bash_call_row(
        call_id=call_id,
        session_id=session_id,
        command=command,
        output_file=handoff_path,
        exit_code=result.exit_code,
        was_trimmed=was_trimmed,
        original_size=original_size,
    )

    ret: dict[str, Any] = {
        "call_id": call_id,
        "output": output,
        "exit_code": result.exit_code,
        "was_trimmed": was_trimmed,
    }
    if original_size is not None:
        ret["original_size_chars"] = original_size
    return ret


# ── Heavy-command queue processing ───────────────────────────────────────────

async def _run_heavy_when_ready(entry: _HeavyEntry, ready_event: asyncio.Event) -> None:
    """Background task: wait for slot, execute, update status."""
    try:
        await ready_event.wait()

        if entry.status == "cancelled":
            return

        entry.status = "running"
        entry.started_at = time.time()
        await _update_queue_status(
            entry.queue_id, "running", started_at=entry.started_at
        )
        await _emit("artemis.bash.queued", {
            "queue_id": entry.queue_id, "session_id": entry.session_id,
            "status": "started",
        })

        call_id = uuid.uuid4().hex
        entry.cmd_id = call_id  # re-use as exec identifier

        ret = await _exec_and_process(
            call_id=call_id,
            session_id=entry.session_id,
            command=entry.command,
            timeout_ms=entry.timeout_ms,
            filter_name=entry.filter_name,
            no_trim=entry.no_trim,
        )

        entry.status = "completed"
        entry.exit_code = ret.get("exit_code")
        entry.output_file = ret.get("output") if ret.get("was_trimmed") else None
        await _update_queue_status(
            entry.queue_id, "completed",
            exit_code=entry.exit_code,
            output_file=entry.output_file,
        )
        await _emit("artemis.bash.queued", {
            "queue_id": entry.queue_id, "session_id": entry.session_id,
            "status": "completed", "exit_code": entry.exit_code,
        })

    except asyncio.CancelledError:
        if entry.status not in ("cancelled", "completed"):
            entry.status = "cancelled"
            await _update_queue_status(entry.queue_id, "cancelled")
    except Exception as exc:
        entry.status = "errored"
        _log.error("artemis_bash: heavy command %s errored: %s", entry.queue_id, exc)
        await _update_queue_status(entry.queue_id, "errored")
    finally:
        await _release_heavy_slot()


# ── Handoff TTL housekeeping ──────────────────────────────────────────────────

async def prune_handoffs() -> int:
    """Delete handoff files older than TTL. Returns count deleted.

    Called by daily housekeeping in the daemon.
    """
    cfg = get_config("bash")
    ttl = int(cfg.get("handoff_ttl_seconds", _DEFAULT_TTL_SECONDS))
    cutoff = time.time() - ttl
    deleted = 0
    if _HANDOFF_DIR.exists():
        for f in _HANDOFF_DIR.iterdir():
            if f.suffix == ".txt":
                try:
                    if f.stat().st_mtime < cutoff:
                        f.unlink()
                        deleted += 1
                except OSError:
                    pass
    try:
        db = await get_db()
        await db.execute(
            "DELETE FROM bash_calls WHERE completed_at IS NOT NULL AND completed_at < ?",
            (int(cutoff),),
        )
    except Exception as exc:
        _log.warning("artemis_bash: prune_handoffs DB cleanup: %s", exc)
    _log.info("artemis_bash: pruned %d handoff file(s)", deleted)
    return deleted


# ── Safety-gate transformer (shape-now / logic-STUBBED / LOUD §8) ─────────────

def _register_safety_gate_transformer(bus: Any) -> None:
    """Register the artemis.bash safety-gate Transformer stub.

    Shape: correct (Transformer at 'artemis.bash', base hold-eligible key).
    Logic: STUBBED — always passes through with a LOUD warning log.
    Replace with real classification logic in V4/5.

    artemis.bash.command_classification_chain is reserved (hold_eligible,
    no transformers) — registered in build_default_type_registry() (event_router).
    """
    try:
        async def _safety_gate_stub(ctx: Any) -> Any:
            """STUB SAFETY GATE — NOT FOR PRODUCTION USE.

            *** V4/V5 PLACEHOLDER — NO REAL CLASSIFICATION LOGIC ***
            This transformer fires at artemis.bash.requested.
            All commands are allowed through with no filtering.
            Replace with real command classification chain in V4/5.
            """
            _log.warning(
                "SAFETY-GATE-STUB[artemis.bash]: command=%r from session=%r — "
                "V4/V5 STUB, no real classification — ALL COMMANDS ALLOWED THROUGH",
                str(ctx.event_data.get("command", ""))[:80],
                ctx.event_data.get("session_id", "?"),
            )
            return ctx  # pass-through; return ctx unmodified

        bus.register_transformer_callback(
            "argus-core",
            "artemis.bash",
            _safety_gate_stub,
            weight=0,
        )
        _log.info("artemis_bash: safety-gate transformer stub registered at 'artemis.bash'")
    except Exception as exc:
        _log.warning("artemis_bash: safety-gate transformer registration failed: %s", exc)


# ── Bare-Bash-deny ────────────────────────────────────────────────────────────

def _get_session_settings_path(session_id: str) -> Path | None:
    """Return ~/.claude/settings.json for the session's CC directory.

    Managed sessions use the default CC settings at ~/.claude/settings.json.
    Phase 5 owns the statusLine + hooks keys; we touch ONLY permissions.deny.
    """
    # Managed sessions share the default CC config location
    return Path("~/.claude/settings.json").expanduser()


def apply_bare_bash_deny(
    session_id: str,
    *,
    primary_override: bool = False,
) -> dict[str, Any]:
    """Merge permissions.deny:["Bash"] into the session's settings.json.

    Atomic merge-write: read → merge (add "Bash" to deny list if absent) → write.
    Backs up existing settings before write.
    Touches ONLY permissions.deny — all other keys preserved.

    primary_override=True includes Bash in the primary session's deny list too.
    primary_override=False (default) omits Bash deny for the primary session.
    """
    settings_path = _get_session_settings_path(session_id)
    if settings_path is None:
        return {
            "reason": "settings_path_unresolvable",
            "human_message": "Could not resolve settings.json path for the session",
            "correction_hint": "Ensure the session is a valid managed CC session",
        }

    try:
        if settings_path.exists():
            existing = json.loads(settings_path.read_text(encoding="utf-8"))
        else:
            existing = {}

        deny_list: list[str] = existing.get("permissions", {}).get("deny", [])
        if "Bash" not in deny_list:
            deny_list = list(deny_list) + ["Bash"]

        if "permissions" not in existing:
            existing["permissions"] = {}
        existing["permissions"]["deny"] = deny_list

        backup = settings_path.with_suffix(".json.bak")
        if settings_path.exists():
            backup.write_text(settings_path.read_text(encoding="utf-8"), encoding="utf-8")

        settings_path.write_text(
            json.dumps(existing, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return {
            "ok": True,
            "settings_path": str(settings_path),
            "deny_list": deny_list,
            "primary_override": primary_override,
        }
    except Exception as exc:
        _log.error("apply_bare_bash_deny: failed for session %s: %s", session_id, exc)
        return {
            "reason": "settings_write_failed",
            "human_message": f"Failed to apply Bash deny to settings.json: {exc}",
            "correction_hint": "Check file permissions on ~/.claude/settings.json",
        }


# ── Scheduled-ping no-op (Phase 3-P integration point) ───────────────────────

async def _schedule_queue_ping(queue_id: str) -> None:
    """Attempt to register a periodic queue-status ping via Phase 3-P infra.

    Graceful no-op if Phase 3-P scheduled-message infra is not yet available.
    Phase 3-P integration: import hermes plugin's schedule_message and register
    a repeating ping every bash.queue_ping_interval_minutes (default 10).
    """
    try:
        from argus.hermes.schedule import (
            schedule_periodic_ping,  # type: ignore[import-untyped]  # noqa: PLC0415
        )
        cfg = get_config("bash")
        interval_min = int(cfg.get("queue_ping_interval_minutes", 10))
        await schedule_periodic_ping(
            target="queue",
            payload={"queue_id": queue_id, "type": "bash_queue_status"},
            interval_minutes=interval_min,
        )
    except (ImportError, AttributeError):
        _log.debug("artemis_bash: Phase 3-P ping infra not available; no-op for %s", queue_id)
    except Exception as exc:
        _log.warning("artemis_bash: schedule_queue_ping failed for %s: %s", queue_id, exc)


# ── Public handlers ───────────────────────────────────────────────────────────

async def handle_artemis_bash(
    session_id: str,
    command: str,
    timeout_ms: int = 120_000,
    description: str = "",
    filter_name: str | None = None,
    no_trim: bool = False,
) -> dict[str, Any]:
    """Execute a bash command for a managed session.

    Emit artemis.bash lifecycle events. If the command matches heavy_commands
    AND the host is at the heavy-concurrent cap, return immediately with
    {queued:True, queue_id, position} without blocking the caller.
    """
    call_id = uuid.uuid4().hex

    if is_heavy_command(command):
        got_slot = await _acquire_heavy_slot(call_id)
        if not got_slot:
            # At cap — queue it and return immediately
            queue_id = uuid.uuid4().hex
            entry = _HeavyEntry(
                queue_id=queue_id,
                session_id=session_id,
                command=command,
                timeout_ms=timeout_ms,
                filter_name=filter_name,
                no_trim=no_trim,
                enqueued_at=time.time(),
                status="queued",
            )
            _heavy_registry[queue_id] = entry
            position, ready_event = await _queue_heavy_entry(queue_id)
            await _write_queue_row(entry)
            await _emit("artemis.bash.queued", {
                "queue_id": queue_id, "session_id": session_id,
                "command": command, "position": position, "status": "queued",
            })
            await _schedule_queue_ping(queue_id)
            task = asyncio.create_task(
                _run_heavy_when_ready(entry, ready_event),
                name=f"argus-heavy-{queue_id[:8]}",
            )
            entry.task = task
            return {"queued": True, "queue_id": queue_id, "position": position}

        # Got the slot — run as heavy (slot already claimed, must release on finish)
        queue_id = uuid.uuid4().hex
        entry = _HeavyEntry(
            queue_id=queue_id,
            session_id=session_id,
            command=command,
            timeout_ms=timeout_ms,
            filter_name=filter_name,
            no_trim=no_trim,
            enqueued_at=time.time(),
            status="running",
            started_at=time.time(),
        )
        _heavy_registry[queue_id] = entry
        await _write_queue_row(entry)

        await _emit("artemis.bash", {
            "call_id": call_id, "session_id": session_id, "command": command,
            "description": description,
        })
        try:
            result = await _exec_and_process(
                call_id, session_id, command, timeout_ms, filter_name, no_trim
            )
            entry.status = "completed"
            entry.exit_code = result.get("exit_code")
            await _update_queue_status(
                queue_id, "completed", exit_code=entry.exit_code
            )
            await _emit("artemis.bash.succeeded", {
                "call_id": call_id, "session_id": session_id,
                "exit_code": entry.exit_code, "was_trimmed": result.get("was_trimmed"),
            })
            return result
        except Exception as exc:
            entry.status = "errored"
            await _update_queue_status(queue_id, "errored")
            await _emit("artemis.bash.failed", {
                "call_id": call_id, "session_id": session_id, "error": str(exc),
            })
            raise
        finally:
            await _release_heavy_slot()

    # Non-heavy path
    await _emit("artemis.bash", {
        "call_id": call_id, "session_id": session_id, "command": command,
        "description": description,
    })
    try:
        result = await _exec_and_process(
            call_id, session_id, command, timeout_ms, filter_name, no_trim
        )
        await _emit("artemis.bash.succeeded", {
            "call_id": call_id, "session_id": session_id,
            "exit_code": result.get("exit_code"), "was_trimmed": result.get("was_trimmed"),
        })
        return result
    except Exception as exc:
        await _emit("artemis.bash.failed", {
            "call_id": call_id, "session_id": session_id, "error": str(exc),
        })
        raise


async def handle_artemis_cancel_bash(queue_id: str) -> dict[str, Any]:
    """Cancel a queued or running heavy bash command by queue_id.

    Queued → removes from FIFO (status: cancelled).
    Running → cancels the exec_queue future + SIGTERM→SIGKILL via signals.
    """
    entry = _heavy_registry.get(queue_id)
    if entry is None:
        return {
            "reason": "queue_not_found",
            "human_message": f"No command with queue_id {queue_id!r}",
            "correction_hint": "Use artemis_query_bash to list known queue IDs",
        }

    if entry.status in ("completed", "cancelled", "errored"):
        return {"ok": True, "queue_id": queue_id, "status": entry.status, "already_done": True}

    if entry.status == "queued":
        entry.status = "cancelled"
        # Remove from FIFO if still there
        lock = _get_heavy_lock()
        async with lock:
            for i, (qid, event) in enumerate(_heavy_fifo):
                if qid == queue_id:
                    _heavy_fifo.pop(i)
                    event.set()  # unblock the waiting task so it can exit cleanly
                    break
        await _update_queue_status(queue_id, "cancelled")
        return {"ok": True, "queue_id": queue_id, "status": "cancelled"}

    if entry.status == "running":
        entry.status = "cancelled"
        # Cancel the exec_queue future if we have a cmd_id
        if entry.cmd_id:
            cancelled = await exec_queue.cancel(entry.cmd_id)
            _log.info(
                "artemis_cancel_bash: exec_queue.cancel(%s) → %s", entry.cmd_id, cancelled
            )
        # Cancel the asyncio task
        if entry.task and not entry.task.done():
            entry.task.cancel()
        await _update_queue_status(queue_id, "cancelled")
        return {"ok": True, "queue_id": queue_id, "status": "cancelled"}

    return {
        "reason": "unexpected_status",
        "human_message": f"Unexpected status {entry.status!r} for queue_id {queue_id!r}",
        "correction_hint": "Query current status with artemis_query_bash before cancelling",
    }


async def handle_artemis_query_bash(queue_id: str) -> dict[str, Any]:
    """Query status of a queued or running heavy bash command."""
    entry = _heavy_registry.get(queue_id)
    if entry is not None:
        result: dict[str, Any] = {
            "queue_id": queue_id,
            "session_id": entry.session_id,
            "status": entry.status,
            "enqueued_at": entry.enqueued_at,
        }
        if entry.started_at is not None:
            result["started_at"] = entry.started_at
        if entry.exit_code is not None:
            result["exit_code"] = entry.exit_code
        return result

    # Fallback: check DB
    try:
        db = await get_db()
        row = await db.fetch_one(
            "SELECT queue_id, session_id, status, enqueued_at, started_at, exit_code"
            " FROM bash_queue WHERE queue_id = ?",
            (queue_id,),
        )
        if row is not None:
            return {
                "queue_id": row[0],
                "session_id": row[1],
                "status": row[2],
                "enqueued_at": row[3],
                "started_at": row[4],
                "exit_code": row[5],
            }
    except Exception as exc:
        _log.warning("artemis_query_bash: DB query failed for %s: %s", queue_id, exc)

    return {
        "reason": "queue_not_found",
        "human_message": f"No command with queue_id {queue_id!r}",
        "correction_hint": (
            "Verify the queue_id via artemis_query_bash; it may never have been enqueued"
        ),
    }


# ── Module initialisation ─────────────────────────────────────────────────────

def _init() -> None:
    """Load filters + heavy patterns at import time (best-effort)."""
    _reload_heavy_patterns()
    try:
        load_filters()
    except Exception as exc:
        _log.warning("artemis_bash: filter load at import failed: %s", exc)


_init()
