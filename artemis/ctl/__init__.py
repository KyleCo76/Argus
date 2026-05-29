"""artemis-ctl admin CLI — main dispatcher.

Subcommand pattern: each subcommand file under argus/ctl/ exports
`register(subparsers)` that adds its subparser, and `run(args) -> int`
that executes. New subcommands (future TLs) just add a file + import.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import pkgutil
import sys
from typing import Protocol


class _Subcommand(Protocol):
    def register(self, subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None: ...
    async def run(self, args: argparse.Namespace) -> int: ...


def _discover_subcommands() -> dict[str, _Subcommand]:
    """Discover argus/ctl/<name>.py modules (excluding __init__ + __main__).
    Each must expose `register(subparsers)` + `async run(args) -> int`."""
    import artemis.ctl

    subcommands: dict[str, _Subcommand] = {}
    for module_info in pkgutil.iter_modules(artemis.ctl.__path__):
        if module_info.name.startswith("_"):
            continue  # skip __init__, __main__, _helpers, etc.
        mod = importlib.import_module(f"artemis.ctl.{module_info.name}")
        if hasattr(mod, "register") and hasattr(mod, "run"):
            subcommands[module_info.name.replace("_", "-")] = mod  # type: ignore[assignment]
    return subcommands


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="artemis-ctl", description="Artemis admin CLI")
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    subcommands = _discover_subcommands()
    for sc in subcommands.values():
        sc.register(subparsers)

    args = parser.parse_args(argv)
    from artemis.daemon.server import _resolve_db_path  # noqa: PLC0415
    from artemis.db import get_db  # noqa: PLC0415
    from artemis.lifecycle import break_glass as _break_glass  # noqa: PLC0415
    db_path = str(_resolve_db_path())
    _break_glass.configure(db_path)
    sc = subcommands[args.subcommand]

    async def _wrapped() -> int:
        # Prime the get_db() process-singleton with db_path before subcommand
        # coroutine runs. Subcommands call `await get_db()` without arguments,
        # expecting daemon lifespan (or this dispatcher) to have primed it.
        await get_db(db_path=db_path)
        try:
            return await sc.run(args)
        finally:
            # Close the aiosqlite background thread so the CLI process exits
            # cleanly after asyncio.run() returns. Without this the thread
            # keeps artemis-ctl alive past subcommand output → hang (RC=124
            # under `timeout`). Daemon lifespan handles its own close path;
            # this only fires when the CLI dispatcher primed get_db.
            import artemis.db as _db_module  # noqa: PLC0415
            if _db_module._DB is not None:
                await _db_module._DB._conn.close()
                _db_module._DB = None

    return asyncio.run(_wrapped())


if __name__ == "__main__":
    sys.exit(main())
