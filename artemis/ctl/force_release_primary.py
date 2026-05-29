"""artemis.ctl.force_release_primary — artemis-ctl force-release-primary CLI.

Per plan §Phase-D line 466 + Sub-TL Primary-Lock brief.
Auto-discovered by artemis.ctl.__init__._discover_subcommands.
"""

from __future__ import annotations

import argparse
import logging
import sys

_log = logging.getLogger(__name__)


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "force-release-primary",
        help="Admin override: force-release current primary",
    )
    p.add_argument("--by-agent-id", required=True, help="Caller agent_id")
    p.add_argument(
        "--token",
        default=None,
        help="Break-glass token (hex). If omitted, prompts via getpass.",
    )


async def run(args: argparse.Namespace) -> int:
    from artemis.ctl._auth import verify_aletheia_key_from_env
    try:
        verify_aletheia_key_from_env()
    except Exception as exc:
        _log.warning("force-release-primary: auth denied: %s", exc)
        return 4  # EXIT_AUTH_DENIED (LC-T21)

    import getpass

    from artemis.lifecycle.break_glass import verify_break_glass_token
    from artemis.lifecycle.primary_lock import force_release_primary

    token: str = (
        args.token if args.token is not None else getpass.getpass("Break-glass token: ")
    )

    if not verify_break_glass_token(token):
        _log.warning(
            "auth denied for caller=%s subcommand=force-release-primary",
            args.by_agent_id,
        )
        del token
        return 1

    del token  # not needed beyond verify

    released, reason = await force_release_primary(args.by_agent_id)
    if released:
        _log.info(
            "primary force-released by caller=%s reason=%s",
            args.by_agent_id,
            reason,
        )
        return 0
    print(
        "artemis-ctl force-release-primary: no primary to release",
        file=sys.stderr,
    )
    return 2
