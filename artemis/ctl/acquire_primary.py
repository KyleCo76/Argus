"""artemis.ctl.acquire_primary — artemis-ctl acquire-primary CLI.

Per Tier B iter-2 §13 STAMP §4 (CEO #4 doctrine endorsement preliminary on
primary_lock Option (a)) and DRAFT-4 primary_lock acquisition surface.
Auto-discovered by artemis.ctl.__init__._discover_subcommands.

Wraps artemis.lifecycle.primary_lock.claim_primary for CLI access.
"""

from __future__ import annotations

import argparse
import logging

_log = logging.getLogger(__name__)


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "acquire-primary",
        help="Acquire primary lock for the given agent_id",
    )
    p.add_argument("--agent-id", required=True, help="Caller agent_id requesting primary lock")


async def run(args: argparse.Namespace) -> int:
    """Acquire primary lock. Returns artemis-ctl exit code.

    Exit codes:
      0 — claimed (new claim OR idempotent re-claim of existing primary)
      1 — rejected (TTL not expired OR suspended primary alive OR liveness probe failed)
      2 — invalid input (missing required args; handled by argparse)
    """
    from artemis.lifecycle.primary_lock import claim_primary

    claimed, reason = await claim_primary(args.agent_id, pane_tty=None)
    print(f"acquire-primary: {reason}", flush=True)
    if claimed:
        _log.info("acquire-primary: %r → %s", args.agent_id, reason)
        return 0
    _log.warning("acquire-primary: %r rejected — %s", args.agent_id, reason)
    return 1
