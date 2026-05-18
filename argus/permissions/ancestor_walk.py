"""Iterative depth-bounded ancestor walk over the Argus session registry.

The registry denormalizes parent_session_id per session (set at claim
time, persisted in SQLite per argus/db/migrations/0001 sessions table).
This module walks the chain to resolve caller↔target relationships for
the permission gate (W3).

API surface:
  - ParentIdLookup: sync callable type `Callable[[str], str | None]`
    returning a session's direct parent session id (or None for root /
    unknown). W3 wires this with a sync sqlite3 readonly connection;
    tests inject a dict-backed stub.
  - Relationship: literal enum {'ancestor', 'descendant', 'peer',
    'self', 'unrelated'} resolved between caller and target.
  - AncestorCache: per-request cache type `dict[tuple[str, str],
    Relationship]`. W3 creates fresh per check() invocation.
  - walk_ancestors(): returns the parent chain (length ≤ MAX_DEPTH).
  - resolve_relationship(): returns the Relationship between two
    session ids; uses cache.

Sealed invariants (do NOT relax without TL + PM coordination):
  - Iterative (NOT recursive) — clean stack usage; predictable
    behavior on cycles.
  - Hard depth bound MAX_DEPTH = 10. Cycle-safety AND
    misconfiguration fail-fast. No real hierarchy approaches this.
  - Per-request cache only. No cross-request cache (registry churn
    from claim/release makes staleness risk outweigh lookup-cost
    savings).
  - Sync only. F's RouterGate.check() is sync (sealed at
    _interfaces.py:606-609); this module is called from inside
    check() and MUST be sync.
  - 'peer' = same direct parent AND parent is not None AND caller !=
    target. (Two roots are NOT peers; they have no shared parent.)
"""

from __future__ import annotations

import logging
from typing import Callable, Final, Literal

_log = logging.getLogger(__name__)

ParentIdLookup = Callable[[str], "str | None"]
"""Sync callable returning a session's direct parent session id.

Returns None if:
  - The session has no parent (root claim, e.g., CEO).
  - The session id does not exist in the registry (treat as no-parent
    + log a warning; do NOT raise — the walk continues to its boundary
    safely).

W3 wires this with a sync sqlite3 readonly connection at daemon startup.
Tests inject a dict-backed stub."""

Relationship = Literal[
    "ancestor", "descendant", "peer", "self", "unrelated"
]
"""Relationship of caller-side to target-side:
  - 'ancestor': caller is in target's ancestor chain (caller's tree
    contains target). E.g., CEO → PM-Argus → target.
  - 'descendant': caller is a descendant of target. (RouterGate uses
    this rarely; mostly for symmetric ancestor checks.)
  - 'peer': caller and target share the same direct parent AND
    parent is not None AND caller != target.
  - 'self': caller_id == target_id.
  - 'unrelated': none of the above (and both walks completed without
    finding a connection).
"""

AncestorCache = dict[tuple[str, str], Relationship]
"""Per-request cache. Key = (caller_id, target_id) tuple. Lifetime =
single request. W3 creates fresh per check() invocation."""

MAX_DEPTH: Final[int] = 10
"""HARD depth bound per plan §Phase-E line 572 + brief inviolable. Do
NOT raise — this is a cycle-safety invariant against misconfigured
registry data."""


def walk_ancestors(
    lookup: ParentIdLookup,
    agent_id: str,
    *,
    max_depth: int = MAX_DEPTH,
) -> list[str]:
    """Walk the parent chain from `agent_id` upward; return ancestors.

    Returns the ancestor chain in order (immediate parent first, root
    last). Does NOT include `agent_id` itself. Length ≤ max_depth.

    Cycle / depth-bound behavior:
      - If a cycle is detected (an ancestor reappears in the chain),
        log warning + truncate the result at the cycle point; do NOT
        raise (return what was walked so far so callers can decide).
      - If max_depth is reached without root, log warning + return
        what was walked. Real hierarchies do not approach this; hitting
        the bound = misconfiguration.

    Args:
      lookup: sync callable; returns parent session id or None.
      agent_id: session id to walk from.
      max_depth: hard upper bound; defaults to MAX_DEPTH = 10. Do NOT
        pass a value higher than MAX_DEPTH — the constant is sealed.

    Returns:
      List of ancestor session ids (parent-first). Empty list if
      agent_id is a root or lookup returns None on first step.
    """
    if max_depth > MAX_DEPTH:
        # Callers must not exceed MAX_DEPTH; clamp + warn rather than
        # raise — raising on a hot path leaves callers without a result.
        _log.warning(
            "walk_ancestors called with max_depth=%d > MAX_DEPTH=%d; clamping",
            max_depth,
            MAX_DEPTH,
        )
        max_depth = MAX_DEPTH

    chain: list[str] = []
    seen: set[str] = {agent_id}
    current = agent_id
    for _ in range(max_depth):
        parent = lookup(current)
        if parent is None:
            break
        if parent in seen:
            _log.warning(
                "ancestor walk detected cycle at %s (chain so far: %s)",
                parent,
                chain,
            )
            break
        chain.append(parent)
        seen.add(parent)
        current = parent
    else:
        # for-else fires when loop exhausts range without hitting break.
        _log.warning(
            "ancestor walk reached MAX_DEPTH=%d without root for %s; "
            "registry may be misconfigured",
            max_depth,
            agent_id,
        )
    return chain


def resolve_relationship(
    lookup: ParentIdLookup,
    caller_id: str,
    target_id: str,
    *,
    cache: AncestorCache,
) -> Relationship:
    """Resolve the Relationship between caller and target.

    Order of checks (matches plan §Phase-E rule precedence):
      1. self (caller == target)
      2. ancestor (caller is in target's ancestor chain)
      3. descendant (target is in caller's ancestor chain)
      4. peer (same direct parent, parent not None, caller != target)
      5. unrelated

    Uses the per-request cache to avoid redundant walks within a single
    request (cache key = (caller_id, target_id)).
    """
    cache_key = (caller_id, target_id)
    if cache_key in cache:
        return cache[cache_key]

    result: Relationship
    if caller_id == target_id:
        result = "self"
    else:
        caller_ancestors = walk_ancestors(lookup, caller_id)
        target_ancestors = walk_ancestors(lookup, target_id)
        if caller_id in target_ancestors:
            result = "ancestor"  # caller is in target's ancestor chain
        elif target_id in caller_ancestors:
            result = "descendant"  # target is in caller's ancestor chain
        else:
            caller_parent = caller_ancestors[0] if caller_ancestors else None
            target_parent = target_ancestors[0] if target_ancestors else None
            if caller_parent is not None and caller_parent == target_parent:
                result = "peer"
            else:
                result = "unrelated"

    cache[cache_key] = result
    return result
