"""artemis.ctl.heartbeat — artemis-ctl heartbeat CLI.

Per plan §Phase-D line 466 + Sub-TL Primary-Lock brief.
Auto-discovered by artemis.ctl.__init__._discover_subcommands.
"""

from __future__ import annotations

import argparse
import logging

_log = logging.getLogger(__name__)


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser("heartbeat", help="Poke primary heartbeat")
    p.add_argument("--agent-id", required=True, help="Primary agent_id")


async def run(args: argparse.Namespace) -> int:
    from artemis.lifecycle.primary_lock import heartbeat_poke

    success = await heartbeat_poke(args.agent_id)
    if success:
        _log.info("heartbeat poked for agent_id=%s", args.agent_id)
        return 0
    _log.warning(
        "heartbeat no-op: agent_id=%s does not match current primary",
        args.agent_id,
    )
    return 1
