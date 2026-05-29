"""artemis.ctl.mint_bootstrap_token — artemis-ctl mint-bootstrap-token CLI.

Phase 2 Track D. Mints a single-use 60s-TTL primary bootstrap token for
initial primary designation. Refuses if a live primary exists unless --force.

Auto-discovered by artemis.ctl.__init__._discover_subcommands.
"""

from __future__ import annotations

import argparse
import logging
import sys

_log = logging.getLogger(__name__)


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "mint-bootstrap-token",
        help=(
            "Mint a single-use 60s-TTL primary bootstrap token for initial"
            " primary designation. Fails if a live primary exists unless --force."
        ),
    )
    p.add_argument(
        "--by-agent-id",
        required=True,
        help="Caller agent_id (audit accountability)",
    )
    p.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Mint even if a live primary is registered (operator override)",
    )


async def run(args: argparse.Namespace) -> int:
    """Mint primary bootstrap token. Returns artemis-ctl exit code.

    Exit codes:
      0 — token minted; hex printed to stdout for admin TTY capture.
      1 — primary already registered (use --force to override).
      2 — invalid input (handled by argparse).
    """
    from artemis.errors import RejectError
    from artemis.lifecycle.primary_bootstrap import mint_bootstrap_token

    try:
        token_hex, expires_at = await mint_bootstrap_token(
            by_agent_id=args.by_agent_id,
            force=args.force,
        )
    except RejectError as exc:
        if exc.reason == "primary_already_registered":
            sys.stderr.write(
                f"ERROR: {exc.human_message}. Use --force to override.\n"
            )
            _log.warning(
                "mint-bootstrap-token: rejected (reason=%s, caller=%s)",
                exc.reason,
                args.by_agent_id,
            )
            return 1
        raise

    print(f"primary bootstrap token created (expires_at={expires_at}):", flush=True)
    print(token_hex, flush=True)
    _log.info(
        "mint-bootstrap-token: token minted (by=%r, expires_at=%d)",
        args.by_agent_id,
        expires_at,
    )
    return 0
