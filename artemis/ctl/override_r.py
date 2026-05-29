"""artemis.ctl.override_r — artemis-ctl override-r CLI (Phase 5).

Sets the current-day-only (R) budget override. Persists to argus_state
and applies immediately if the budget monitor is running. Auto-clears at
the next local-midnight roll.

CLI: artemis-ctl override-r <pct>
  <pct>  Override percentage (0–98). Capped at 98%.
         When ≥ 90, the (R) ladder falls back to (T)-only.
"""

from __future__ import annotations

import argparse
import logging

_log = logging.getLogger(__name__)


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "override-r",
        help="Set current-day-only (R) budget override (0–98%); auto-clears at midnight",
    )
    p.add_argument(
        "pct",
        type=float,
        help="Override percentage (0–98; capped at 98; ≥90 → (T)-only mode)",
    )


async def run(args: argparse.Namespace) -> int:
    pct = min(float(args.pct), 98.0)
    if pct < 0:
        print(f"override-r: invalid pct={pct:.1f} (must be ≥ 0)")
        return 2

    import time as _time  # noqa: PLC0415
    from datetime import date as _date  # noqa: PLC0415

    from artemis.db import get_db  # noqa: PLC0415

    db = await get_db()
    today = _date.today()
    now = int(_time.time())
    async with db.transaction():
        for key, val in (("value", str(pct)), ("day", today.isoformat())):
            await db.execute(
                "INSERT INTO argus_state"
                " (role, scope_key, state_key, state_value, updated_at)"
                " VALUES ('budget', 'override_r', ?, ?, ?)"
                " ON CONFLICT(role, scope_key, state_key) DO UPDATE SET"
                " state_value=excluded.state_value,"
                " updated_at=excluded.updated_at",
                (key, val, now),
            )

    t_only_note = " (≥90%: (T)-only mode active)" if pct >= 90 else ""
    print(f"override-r: set to {pct:.1f}%{t_only_note} (day={today}; auto-clears at midnight)")
    _log.info("override-r: %.1f%% set for %s", pct, today)
    return 0
