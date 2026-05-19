"""argus-ctl admin CLI — main dispatcher.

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
from collections.abc import Coroutine
from typing import Any, Protocol


class _Subcommand(Protocol):
    def register(self, subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None: ...
    async def run(self, args: argparse.Namespace) -> int: ...


def _discover_subcommands() -> dict[str, _Subcommand]:
    """Discover argus/ctl/<name>.py modules (excluding __init__ + __main__).
    Each must expose `register(subparsers)` + `async run(args) -> int`."""
    import argus.ctl

    subcommands: dict[str, _Subcommand] = {}
    for module_info in pkgutil.iter_modules(argus.ctl.__path__):
        if module_info.name.startswith("_"):
            continue  # skip __init__, __main__, _helpers, etc.
        mod = importlib.import_module(f"argus.ctl.{module_info.name}")
        if hasattr(mod, "register") and hasattr(mod, "run"):
            subcommands[module_info.name.replace("_", "-")] = mod  # type: ignore[assignment]
    return subcommands


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="argus-ctl", description="Argus admin CLI")
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    subcommands = _discover_subcommands()
    for sc in subcommands.values():
        sc.register(subparsers)

    args = parser.parse_args(argv)
    from argus.daemon.server import _resolve_db_path  # noqa: PLC0415
    from argus.lifecycle import break_glass as _break_glass  # noqa: PLC0415
    _break_glass.configure(str(_resolve_db_path()))
    sc = subcommands[args.subcommand]
    coro: Coroutine[Any, Any, int] = sc.run(args)  # type: ignore[assignment]
    return asyncio.run(coro)


if __name__ == "__main__":
    sys.exit(main())
