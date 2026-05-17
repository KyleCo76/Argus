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

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        global _supervisor

        # 1. Open SQLite database — first call applies all pending migrations
        #    from argus/db/migrations/ (core) and argus/plugin/migrations/ (a2).
        await get_db(db_path=db_path)
        _log.info("Database ready: %s", db_path)

        # 2. Start process supervisor. Instantiated here so it auto-binds to
        #    the running asyncio event loop via asyncio.get_running_loop().
        _supervisor = ProcessSupervisor()
        _app.state.supervisor = _supervisor
        _log.info("Process supervisor started")

        # 3. Signal systemd readiness. Fires AFTER uvicorn has bound the TCP
        #    socket (lifespan startup runs post-bind) and AFTER db + supervisor
        #    are fully initialized above. No-op outside systemd.
        sd_notify("READY=1")
        _log.info("sd_notify(READY=1) sent")

        try:
            yield
        finally:
            _log.info("Argus daemon shutting down")
            sd_notify("STOPPING=1")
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
