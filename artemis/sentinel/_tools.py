"""MCP tool implementations for Phase 4 Sentinel.

Provides:
  artemis_argus_status [session]   — per-role state snapshot
  artemis_foundation_baseline_add   — add a file path to tracked baselines
  artemis_foundation_baseline_update — reground hash(es) from current file state
  artemis_foundation_baseline_remove — stop tracking a path
  artemis_foundation_baseline_list  — list all tracked baselines + stored hashes
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from artemis.errors import RejectError
from artemis.sentinel._state import (
    compute_sha256,
    get_all_baselines,
    remove_baseline,
    set_baseline,
)

if TYPE_CHECKING:
    from artemis.db import Database
    from artemis.sentinel._monitor import SentinelMonitor


async def artemis_argus_status(
    session: str | None,
    monitor: "SentinelMonitor",
) -> dict[str, Any]:
    """Return per-role Sentinel state snapshot.

    If session is provided (e.g. '#session-name'), filter the last_action fields
    to that session where applicable.
    """
    return monitor.get_status(session=session)


async def foundation_baseline_add(path: str, db: "Database") -> dict[str, Any]:
    """Add `path` to foundation baseline tracking.

    Computes the current SHA256 and stores it. Error if file not found.
    """
    sha = compute_sha256(path)
    if sha is None:
        raise RejectError(
            f"foundation_baseline_add: cannot read file {path!r} (missing or unreadable)"
        )
    await set_baseline(db, path, sha)
    return {"path": path, "sha256": sha, "action": "added"}


async def foundation_baseline_update(
    path: str | None,
    db: "Database",
) -> dict[str, Any]:
    """Update stored hash(es) from current on-disk state.

    If `path` is None or empty, updates ALL tracked baselines (ergonomic re-ground).
    Returns a summary of updated / failed paths.
    """
    if path:
        paths = [path]
    else:
        baselines = await get_all_baselines(db)
        paths = list(baselines.keys())

    updated: list[str] = []
    failed: list[str] = []
    for p in paths:
        sha = compute_sha256(p)
        if sha is None:
            failed.append(p)
        else:
            await set_baseline(db, p, sha)
            updated.append(p)

    return {
        "updated": updated,
        "failed": failed,
        "total": len(paths),
    }


async def foundation_baseline_remove(path: str, db: "Database") -> dict[str, Any]:
    """Stop tracking `path` in foundation baselines."""
    baselines = await get_all_baselines(db)
    if path not in baselines:
        raise RejectError(f"foundation_baseline_remove: path {path!r} is not tracked")
    await remove_baseline(db, path)
    return {"path": path, "action": "removed"}


async def foundation_baseline_list(db: "Database") -> dict[str, Any]:
    """List all tracked foundation baselines and their stored SHA256 hashes."""
    baselines = await get_all_baselines(db)
    return {
        "baselines": [
            {"path": p, "sha256": h} for p, h in sorted(baselines.items())
        ],
        "count": len(baselines),
    }
