"""artemis.ctl.reclaim_session — artemis-ctl reclaim-session CLI.

Per plan §Phase-D line 466 + Sub-TL Primary-Lock brief.
Auto-discovered by artemis.ctl.__init__._discover_subcommands.
"""

from __future__ import annotations

import argparse
import logging

_log = logging.getLogger(__name__)


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "reclaim-session",
        help="Break-glass-auth: forcibly reclaim primary session",
    )
    p.add_argument("--by-agent-id", required=True, help="Caller agent_id")
    p.add_argument(
        "--token",
        default=None,
        help="Break-glass token (hex). If omitted, prompts via getpass.",
    )


async def run(args: argparse.Namespace) -> int:
    import getpass

    from artemis.db import get_db
    from artemis.lifecycle.break_glass import verify_break_glass_token
    from artemis.lifecycle.close import AsyncAuditWriter
    from artemis.lifecycle.yield_reclaim import BreakGlassAuthRequired, reclaim_session

    token: str = (
        args.token if args.token is not None else getpass.getpass("Break-glass token: ")
    )

    try:
        db = await get_db()
        result = await reclaim_session(
            args.by_agent_id,
            break_glass_token=token,
            verify_token=verify_break_glass_token,
            audit_writer=AsyncAuditWriter(db),
        )
    except BreakGlassAuthRequired:
        del token
        _log.warning(
            "auth denied for caller=%s subcommand=reclaim-session",
            args.by_agent_id,
        )
        return 1
    except Exception as exc:
        del token
        _log.error("reclaim failed: %s", exc)
        return 2

    del token

    _log.info(
        "session reclaimed by caller=%s from_agent_id=%s token_id=%d",
        args.by_agent_id,
        result.from_agent_id,
        result.break_glass_token_id,
    )
    return 0
