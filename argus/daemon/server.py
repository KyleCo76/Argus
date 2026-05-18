"""Argus daemon entry point.

Wires W1 (storage + token), W2 (supervisor), W3 (MCP-over-HTTP) into a
runnable systemd Type=notify service. Binds TCP-localhost only. Fires
sd_notify("READY=1") via Starlette lifespan handler after HTTP + SQLite
are both ready.

Entry: python -m argus.daemon.server

Configuration (env-vars):
  ARGUS_PORT        TCP port to bind (default: 8765)
  ARGUS_DATA_DIR    Data directory for argus.db (overrides XDG_DATA_HOME)
  XDG_DATA_HOME     XDG base dir; argus subdir used if ARGUS_DATA_DIR unset
                    (default: ~/.local/share/argus)
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from starlette.applications import Starlette

from argus.daemon.mcp_server import create_mcp_server
from argus.daemon.supervisor import ProcessSupervisor
from argus.daemon.systemd_notify import sd_notify
from argus.db import get_db

_log = logging.getLogger(__name__)

DEFAULT_PORT: int = 8765

_supervisor: ProcessSupervisor | None = None
"""Module-level singleton set during lifespan startup; available for a2 plugin-system access."""


def _resolve_db_path() -> Path:
    """Return the path to argus.db, creating the data directory if needed."""
    if env_dir := os.environ.get("ARGUS_DATA_DIR"):
        data_dir = Path(env_dir)
    elif xdg := os.environ.get("XDG_DATA_HOME"):
        data_dir = Path(xdg) / "argus"
    else:
        data_dir = Path.home() / ".local" / "share" / "argus"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "argus.db"


async def _async_main() -> None:
    port = int(os.environ.get("ARGUS_PORT", DEFAULT_PORT))
    db_path = _resolve_db_path()

    _log.info("Starting Argus daemon on 127.0.0.1:%d (db: %s)", port, db_path)

    app = await create_mcp_server(daemon_port=port)

    # Phase B/W3: register hook event POST endpoint on the Starlette app
    # (route-mount only; no async startup needed). Endpoint is X-Argus-Token
    # validated via shared middleware; bounded asyncio.Queue receives events.
    from argus.hooks.post_endpoint import register_hook_endpoint

    register_hook_endpoint(app)
    _log.info("Hook event endpoint registered at POST /hooks/event")

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        global _supervisor
        _state_observer = None
        _drift_detector = None

        # 1. Open SQLite database — first call applies all pending migrations
        #    from argus/db/migrations/ (core) and argus/plugin/migrations/ (a2).
        await get_db(db_path=db_path)
        _log.info("Database ready: %s", db_path)

        # 2. Start process supervisor. Instantiated here so it auto-binds to
        #    the running asyncio event loop via asyncio.get_running_loop().
        _supervisor = ProcessSupervisor()
        _app.state.supervisor = _supervisor
        _log.info("Process supervisor started")

        # 3. Wire Phase C exec subsystem into the daemon process.
        #    Imports are inside lifespan to avoid module-import-time side effects
        #    and match Phase A's late-binding pattern for heavy subsystems.
        from argus.daemon import event_stream as _event_stream
        from argus.exec import interactive_detector as _interactive_detector
        from argus.exec import queue as _exec_queue
        from argus.exec.capture import TmuxPipePaneCapture
        from argus.exec.interactive_detector import PatternInteractiveDetector
        from argus.exec.signals import ProcessGroupSignaller

        _capture = TmuxPipePaneCapture()
        _signals = ProcessGroupSignaller()
        _interactive = PatternInteractiveDetector()
        _exec_queue.configure(capture=_capture, signals=_signals, interactive=_interactive)

        async def _emit_interactive_blocked(payload: dict) -> None:  # type: ignore[type-arg]
            await _event_stream.emit("interactive_blocked", payload)

        _interactive_detector.configure(emit_interactive_blocked=_emit_interactive_blocked)
        _log.info("Phase C exec subsystem wired (queue.configure + interactive_detector.configure)")

        # 4. Wire Phase B state-observer + drift-detector. observer consumes
        #    the hook event queue + ps -t correlation; drift_detector scans
        #    operator settings.json + re-injects on drift. Both subsystem
        #    factories are async; both return references held for shutdown.
        from argus.claim.manager import ClaimManager
        from argus.state.classifier import PaneClassifier
        from argus.state.drift_detector import start_drift_detector
        from argus.state.observer import start_state_observer

        _db = await get_db()
        _claim_manager = ClaimManager(_db)
        _classifier = PaneClassifier()
        _state_observer = await start_state_observer(
            db=_db, claim_manager=_claim_manager, classifier=_classifier,
        )
        _argus_project_dir = Path(
            os.environ.get("ARGUS_PROJECT_DIR", str(Path(__file__).resolve().parents[2])),
        )
        _settings_path = Path(
            os.environ.get("ARGUS_SETTINGS_PATH", str(Path.home() / ".claude" / "settings.json")),
        )
        _drift_detector = await start_drift_detector(
            db=_db, settings_path=_settings_path, argus_project_dir=_argus_project_dir,
        )
        _log.info(
            "Phase B state-observer + drift-detector wired (project=%s, settings=%s)",
            _argus_project_dir, _settings_path,
        )

        # 5. Signal systemd readiness. Fires AFTER uvicorn has bound the TCP
        #    socket (lifespan startup runs post-bind) and AFTER db + supervisor
        #    are fully initialized above. No-op outside systemd.
        sd_notify("READY=1")
        _log.info("sd_notify(READY=1) sent")

        try:
            yield
        finally:
            _log.info("Argus daemon shutting down")
            sd_notify("STOPPING=1")
            if _drift_detector is not None:
                await _drift_detector.stop()
            if _state_observer is not None:
                await _state_observer.stop()
            if _supervisor is not None:
                await _supervisor.stop()
            # Database singleton closes with the process; aiosqlite + SQLite
            # WAL mode is safe on process exit without an explicit close().

    app.router.lifespan_context = lifespan

    config = uvicorn.Config(
        app,
        host="127.0.0.1",  # TCP-localhost INVIOLABLE — no 0.0.0.0
        port=port,
        lifespan="on",
        log_level="info",
    )
    server = uvicorn.Server(config)
    await server.serve()


def main() -> None:
    """Daemon entry point. Invokable as: python -m argus.daemon.server"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
