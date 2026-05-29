"""artemis.ctl.restore_statusline — artemis-ctl restore-statusline CLI (Phase 5).

Restores ~/.claude/settings.json from a backup created by augment_statusline.
On uninstall, restores the user's original script path (it was never modified).

CLI: artemis-ctl restore-statusline [<ts>]
  <ts>  Optional backup timestamp (epoch suffix from ~/.artemis/backups/).
        If omitted, restores the most recent backup.
"""

from __future__ import annotations

import argparse
import logging

_log = logging.getLogger(__name__)


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "restore-statusline",
        help="Restore settings.json from backup (omit <ts> for most recent)",
    )
    p.add_argument(
        "ts",
        nargs="?",
        default=None,
        help="Backup timestamp suffix (e.g. 1716800000); omit for most recent",
    )


async def run(args: argparse.Namespace) -> int:
    from artemis.budget.statusline import list_backups, restore_statusline  # noqa: PLC0415

    try:
        restored = restore_statusline(ts=args.ts)
        print(f"restore-statusline: settings.json restored from {restored}")
        _log.info("restore-statusline: restored from %s", restored)
        return 0
    except FileNotFoundError as e:
        print(f"restore-statusline: {e}")
        backups = list_backups()
        if backups:
            print("Available backups:")
            for b in backups:
                print(f"  {b.name}")
        else:
            print("No backups found.")
        return 1
