"""claim-session subcommand for artemis-ctl.

Usage: artemis-ctl claim-session <name> [--agent-id ID] [--force]
       [--no-verify-tmux]

Exit codes:
  0 — claim succeeded (new or idempotent re-activation)
  1 — operational failure (database, supervisor unavailable)
  2 — invalid input (missing tmux session and --no-verify-tmux not passed)
  3 — refused: prior status='vanished' without --force
"""

from __future__ import annotations

import argparse
import os

from artemis.claim.cli import (
    EXIT_OK,
    error_to_exit_code,
    format_claim_record,
)
from artemis.claim.manager import ClaimManager
from artemis.ctl._auth import verify_aletheia_key_from_env
from artemis.db import get_db  # singleton accessor; concrete in argus/db/__init__.py


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Argument schema for `artemis-ctl claim-session`."""
    p = subparsers.add_parser(
        "claim-session",
        help="Claim a tmux session for Argus governance.",
    )
    p.add_argument("name", help="tmux session name to claim")
    p.add_argument(
        "--agent-id",
        default=None,
        help="Agent ID recorded as claimed_by_agent_id (default: $USER or 'cli')",
    )
    p.add_argument(
        "--force",
        action="store_true",
        help=(
            "Override status='vanished' refusal"
            " (security implication — caller asserts authenticity)"
        ),
    )
    p.add_argument(
        "--no-verify-tmux",
        action="store_true",
        help="Skip `tmux has-session` existence check (for testing or Argus-internal use)",
    )


async def run(args: argparse.Namespace) -> int:
    """Execute the claim. Returns artemis-ctl exit code."""
    name: str = args.name
    agent_id: str = args.agent_id or os.environ.get("USER", "cli")
    force: bool = args.force
    verify_tmux: bool = not args.no_verify_tmux

    try:
        verify_aletheia_key_from_env()
        db = await get_db()
        mgr = ClaimManager(db)
        record = await mgr.claim(
            name,
            claim_type="manual",
            claimed_by_agent_id=agent_id,
            verify_tmux_exists=verify_tmux,
            force_vanished_override=force,
        )
    except Exception as exc:  # noqa: BLE001 — explicit error→exit-code mapping below
        print(f"artemis-ctl claim-session: {exc}", flush=True)
        return error_to_exit_code(exc)

    print(format_claim_record(record), flush=True)
    return EXIT_OK
