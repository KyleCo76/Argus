"""release-session subcommand for argus-ctl.

Usage: argus-ctl release-session <name>

Exit codes:
  0 — release succeeded (new or idempotent)
  1 — operational failure (database)
  2 — no claim exists for this name (NoActiveClaimError)
"""

from __future__ import annotations

import argparse

from argus.claim.cli import EXIT_OK, error_to_exit_code, format_claim_record
from argus.claim.manager import ClaimManager
from argus.ctl._auth import verify_aletheia_key_from_env
from argus.db import get_db


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Argument schema for `argus-ctl release-session`."""
    p = subparsers.add_parser(
        "release-session",
        help="Release a previously-claimed tmux session.",
    )
    p.add_argument("name", help="tmux session name to release")


async def run(args: argparse.Namespace) -> int:
    """Execute the release. Returns argus-ctl exit code."""
    name: str = args.name

    try:
        verify_aletheia_key_from_env()
        db = await get_db()
        mgr = ClaimManager(db)
        record = await mgr.release(name)
    except Exception as exc:  # noqa: BLE001
        print(f"argus-ctl release-session: {exc}", flush=True)
        return error_to_exit_code(exc)

    print(format_claim_record(record), flush=True)
    return EXIT_OK
