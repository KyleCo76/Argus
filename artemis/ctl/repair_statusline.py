"""artemis.ctl.repair_statusline — artemis-ctl repair-statusline CLI (Phase 5).

Re-runs statusline augmentation: re-reads the user's configured script,
re-generates ~/.local/bin/artemis-statusline-wrapper.sh, and updates
settings.json if the pointer has drifted. Safe to run at any time.
"""

from __future__ import annotations

import argparse


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    subparsers.add_parser(
        "repair-statusline",
        help="Re-augment CC statusline wrapper (re-reads user script; idempotent)",
    )


async def run(_args: argparse.Namespace) -> int:
    from artemis.budget.statusline import augment_statusline  # noqa: PLC0415

    wrapper_path, backup_path = augment_statusline()
    print(f"repair-statusline: wrapper written to {wrapper_path}")
    if backup_path:
        print(f"repair-statusline: settings.json backed up to {backup_path}")
    else:
        print("repair-statusline: settings.json already pointed at wrapper (no backup needed)")
    return 0
