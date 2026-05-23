"""argus.ctl.mint_break_glass — argus-ctl mint-break-glass CLI.

First-mint bootstrap for break-glass token. Fails (IntegrityError) if an
active token already exists; use rotate-break-glass for replacement.

Auto-discovered by argus.ctl.__init__._discover_subcommands.
"""

from __future__ import annotations

import argparse
import logging
import sys

_log = logging.getLogger(__name__)


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "mint-break-glass",
        help="First-mint break-glass token (bootstrap). Use rotate-break-glass for replacement.",
    )
    p.add_argument("--by-agent-id", required=True, help="Caller agent_id (audit accountability)")


async def run(args: argparse.Namespace) -> int:
    import sqlite3

    from argus.db import get_db
    from argus.lifecycle.break_glass import create_initial_token

    # Application-level guard: idx_break_glass_active partial unique index
    # does not enforce the constraint for NULL values in SQLite (NULLs are
    # treated as distinct). Check explicitly before calling create_initial_token.
    db = await get_db()
    existing = await db.fetch_one(
        "SELECT id FROM break_glass_tokens WHERE rotated_out_at IS NULL LIMIT 1"
    )
    if existing is not None:
        _log.warning(
            "mint-break-glass: active token already exists (id=%s)"
            " — use rotate-break-glass (caller=%s)",
            existing[0],
            args.by_agent_id,
        )
        sys.stderr.write(
            "ERROR: active break-glass token already exists. "
            "Use rotate-break-glass to replace.\n"
        )
        return 1

    try:
        new_id = await create_initial_token(args.by_agent_id)
    except sqlite3.IntegrityError:
        _log.warning(
            "mint-break-glass: IntegrityError on insert (caller=%s)",
            args.by_agent_id,
        )
        sys.stderr.write(
            "ERROR: active break-glass token already exists. "
            "Use rotate-break-glass to replace.\n"
        )
        return 1
    except Exception as e:
        _log.error(
            "mint-break-glass: failed (caller=%s err=%s)", args.by_agent_id, type(e).__name__
        )
        sys.stderr.write(f"ERROR: mint failed ({type(e).__name__})\n")
        return 2

    sys.stdout.write(f"mint-break-glass: token created (id={new_id})\n")
    sys.stdout.write(
        "(Plaintext written to /etc/argus/break-glass.token mode 0400 — "
        "this is the ONLY copy. Capture if needed; subsequent rotations "
        "will print NEW token to stdout once.)\n"
    )
    sys.stdout.flush()

    _log.info(
        "mint-break-glass: initial token minted by caller=%s new_id=%s", args.by_agent_id, new_id
    )
    return 0
