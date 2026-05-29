"""Hook contribution aggregator for Argus Phase F Category F.

Collects hook_contributions from manifest across all healthy plugins; sorts
per event_key by (lifecycle.priority asc, plugin_id asc) per joint memo
§2(c)+(e); emits HOOK_CONTRIBUTIONS_UPDATED to consumer (B's
_PluginContributionConsumer at argus/hooks/injector.py post-0ce2099).

In-process emit (NOT a control-plane wire RPC). The consumer is daemon-
local. F NEVER writes settings.json directly — emits intent via the
Protocol; B's injector.py (consumer side) writes atomically.

Sealed inputs (REFERENCE only; do NOT modify any):
  - Joint memo: comms/2026-05-18-tl-plugin-foundation-tl-sessions-hook-
    contributions-schema-memo.md (proposed answers §2(a)-(g))
  - TL-Sessions reply: comms/2026-05-18-tl-sessions-reply-hook-
    contributions-schema-memo.md (CONCUR with refinements)
  - HookContributionEntry TypedDict (sealed at commit a05f2f8): 4 required
    fields (plugin_id / priority / matcher / hooks)
  - HookContributionAggregator Protocol (post-amendment): on_plugin_healthy
    takes dict[HookSemantic, list[HookContributionEntry]]
  - B-side amendment (committed at 0ce2099):
    - inject_hooks gained `plugin_entries_by_event_key` kwarg
    - _PluginContributionConsumer class added (HookContributionConsumer impl)
    - scan_for_drift gained `plugin_snapshot` kwarg
    - DriftReport gained `missing_plugin_groups: dict[str, list[str]]` field

Sealed invariants:
  - 6 sealed CC event_keys only (CANONICAL_EVENT_KEYS derived from
    HookSemantic Literal); WARN-skip non-canonical entries per memo §2(a).
  - Aggregate per event_key sorted by (priority asc, plugin_id asc) per
    memo §2(c)+(e).
  - Option B path-prefix validation: hook commands MUST start with
    `${artemis_project_dir}/hooks/artemis-${plugin_id}-` per memo §2(d);
    non-conforming entries rejected with ESCALATION-level log + skip.
  - on_plugin_healthy is idempotent (REPLACES prior plugin state); covers
    state-machine re-spawn quirks.
  - on_plugin_unhealthy removes plugin contributions across all event_keys
    + recomputes/emits per affected event_key (entries may shrink to empty).
  - In-process emit only; F NEVER writes settings.json directly.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import get_args

from artemis._interfaces import (
    HookContributionAggregator,  # noqa: F401  (Protocol; reference only)
    HookContributionConsumer,
    HookContributionEntry,
    HookSemantic,
)

_log = logging.getLogger(__name__)


# ============================================================================
# Sealed constants — derived from sealed Literal type
# ============================================================================


CANONICAL_EVENT_KEYS: frozenset[str] = frozenset(get_args(HookSemantic))
"""The 6 sealed CC hook event keys derived from HookSemantic Literal.
Single source of truth — if HookSemantic is extended in v2, this constant
extends automatically via get_args reflection.

Used in on_plugin_healthy validation to WARN-skip non-canonical event_keys
per memo §2(a) (manifest-typo robustness)."""


# ============================================================================
# HookContributionAggregatorImpl — concrete aggregator
# ============================================================================


class HookContributionAggregatorImpl:
    """Concrete hook contribution aggregator. Implements
    artemis._interfaces.HookContributionAggregator structurally.

    Single instance per daemon process; per-plugin per-event-key state in
    nested dict keyed by plugin_id then event_key.

    Lifecycle integration (path-a follow-up wiring):
      - On plugin healthy transition: supervisor extracts the plugin's
        manifest HookContributionsCapability.details dict (keyed by
        event_key per memo §2(b)) and calls aggregator.on_plugin_healthy(
        plugin_id, details_dict).
      - On plugin transition out of healthy: supervisor calls
        aggregator.on_plugin_unhealthy(plugin_id).

    Consumer integration (path-a follow-up wiring):
      - Daemon startup: consumer = start_plugin_contribution_consumer(
        settings_path=..., artemis_project_dir=...) [from artemis.hooks.injector
        committed at 0ce2099].
      - Daemon startup: aggregator.register_consumer(consumer).
      - On each plugin transition: aggregator emits per-event_key via
        consumer.on_contributions_updated for each affected event_key.

    Drift-Detector integration (post-0ce2099 + this worker):
      - Drift-Detector receives aggregator.get_current_plugin_contributions
        accessor via path-a wiring constructor injection. Drift-Detector
        passes the snapshot to inject_hooks(plugin_entries_by_event_key=)
        when scan detects drift.
    """

    def __init__(self, *, artemis_project_dir: Path) -> None:
        # plugin_id → event_key → list of HookContributionEntry
        # event_key is bare str at storage (Literal narrowing happens at
        # _emit boundary); WARN-skip filters non-canonical at the
        # on_plugin_healthy validation step so only CANONICAL_EVENT_KEYS
        # land in storage
        self._plugin_contributions: dict[
            str, dict[str, list[HookContributionEntry]]
        ] = {}
        self._consumer: HookContributionConsumer | None = None
        self._artemis_project_dir: Path = artemis_project_dir

    # === HookContributionAggregator Protocol implementation ===

    def register_consumer(self, consumer: HookContributionConsumer) -> None:
        """Register the in-process consumer. Single-consumer model in v1;
        repeat calls REPLACE the previous consumer (no fan-out).

        Path-a wiring calls this once at daemon lifespan startup with the
        _PluginContributionConsumer instance from
        artemis.hooks.injector.start_plugin_contribution_consumer()."""
        self._consumer = consumer
        _log.info("hook_contributions: consumer registered")

    async def on_plugin_healthy(
        self,
        plugin_id: str,
        manifest_hook_contributions: dict[HookSemantic, list[HookContributionEntry]],
    ) -> None:
        """Called by supervisor on plugin healthy transition.

        Validates entries per sealed invariants:
          1. event_key must be in CANONICAL_EVENT_KEYS (the 6 sealed CC
             keys per memo §2(a)). Non-canonical event_keys → WARN-skip
             ALL entries for that key.
          2. Each hook command must start with
             `${artemis_project_dir}/hooks/artemis-${plugin_id}-` per memo
             §2(d) Option B sub-namespace. Non-conforming entries →
             ESCALATION-level log + skip entry.

        After filtering, REPLACES prior contributions for plugin_id (covers
        state-machine quirks like SPAWNING→HEALTHY→FAILED_BACKOFF→SPAWNING→
        HEALTHY repeats).

        Computes affected event_keys = union(prior plugin event_keys, new
        plugin event_keys). Emits per affected event_key via consumer.
        """
        filtered: dict[str, list[HookContributionEntry]] = {}
        for event_key, entries in manifest_hook_contributions.items():
            if event_key not in CANONICAL_EVENT_KEYS:
                _log.warning(
                    "hook_contributions: plugin %r event_key %r non-canonical;"
                    " skipping all entries for this key (sealed CC event_keys"
                    " per memo §2(a): %r)",
                    plugin_id,
                    event_key,
                    sorted(CANONICAL_EVENT_KEYS),
                )
                continue
            valid_entries: list[HookContributionEntry] = []
            for entry in entries:
                if not self._validate_option_b_path(plugin_id, entry):
                    continue
                valid_entries.append(entry)
            if valid_entries:
                filtered[event_key] = valid_entries

        # Affected event_keys = union of prior + new keys
        prior = self._plugin_contributions.get(plugin_id, {})
        affected_keys: set[str] = set(prior.keys()) | set(filtered.keys())

        # Replace plugin state
        self._plugin_contributions[plugin_id] = filtered

        # Emit per affected event_key (entries may shrink/grow/change)
        for event_key in affected_keys:
            await self._emit(plugin_id, event_key)

        _log.info(
            "hook_contributions: plugin %r healthy; %d event_keys with valid entries;"
            " %d event_keys affected by recompute",
            plugin_id,
            len(filtered),
            len(affected_keys),
        )

    async def on_plugin_unhealthy(self, plugin_id: str) -> None:
        """Called by supervisor on plugin transition out of healthy.

        Removes plugin's contributions across all event_keys; recomputes
        aggregate per affected event_key (may shrink to empty); emits per
        affected event_key.

        Idempotent on missing plugin_id (no-op; no emit)."""
        prior = self._plugin_contributions.pop(plugin_id, None)
        if prior is None:
            return
        for event_key in prior.keys():
            await self._emit(plugin_id, event_key)
        _log.info(
            "hook_contributions: plugin %r unhealthy; %d event_keys recomputed",
            plugin_id,
            len(prior),
        )

    # === Internal helpers ===

    def _validate_option_b_path(
        self, plugin_id: str, entry: HookContributionEntry
    ) -> bool:
        """Validate every hook command in `entry` starts with the Option B
        sub-namespace prefix `${artemis_project_dir}/hooks/artemis-${plugin_id}-`
        per memo §2(d).

        Returns False (with ESCALATION-level log) if ANY hook's command
        fails the prefix check; True if all conform.

        Note: ESCALATION level is `.error()` in Python logging vocabulary
        (escalation severity in Argus convention; CR-F item 9 verifies
        rejection visibility)."""
        required_prefix = str(
            self._artemis_project_dir / "hooks" / f"artemis-{plugin_id}-"
        )
        hooks = entry.get("hooks", [])
        for hook in hooks:
            command = hook.get("command", "")
            if not command.startswith(required_prefix):
                _log.error(
                    "hook_contributions: ESCALATION plugin %r entry hook"
                    " command %r does NOT conform to Option B sub-namespace"
                    " prefix %r; SKIPPING entry per memo §2(d)",
                    plugin_id,
                    command,
                    required_prefix,
                )
                return False
        return True

    def _aggregate_for_event_key(
        self, event_key: str
    ) -> list[HookContributionEntry]:
        """Build the sorted aggregate of entries for event_key across all
        currently-stored plugins.

        Sort key: (priority asc, plugin_id asc) per memo §2(c)+(e).
        Returns empty list if no plugins contribute to event_key (the
        consumer interprets empty list as "clean up plugin matcher groups
        for this event_key" per Protocol invariant)."""
        entries: list[HookContributionEntry] = []
        for plugin_data in self._plugin_contributions.values():
            entries.extend(plugin_data.get(event_key, []))
        entries.sort(key=lambda e: (e["priority"], e["plugin_id"]))
        return entries

    async def _emit(self, plugin_id: str, event_key: str) -> None:
        """Compute aggregate for event_key + emit via consumer (if registered).

        plugin_id is informational (which plugin's transition triggered
        the emit); the consumer logs trigger source. event_key must be in
        CANONICAL_EVENT_KEYS (caller's responsibility; this is a private
        helper called only after validation)."""
        if self._consumer is None:
            _log.debug(
                "hook_contributions: no consumer registered; skipping emit"
                " for plugin %r event_key %r",
                plugin_id,
                event_key,
            )
            return
        entries = self._aggregate_for_event_key(event_key)
        # event_key is bare str at internal storage; HookSemantic Literal
        # narrowing via the CANONICAL_EVENT_KEYS check in on_plugin_healthy
        # guarantees runtime safety. pyright can't narrow str → Literal
        # from a set-membership check, so type: ignore is the pragmatic
        # correction (parallel to f-w2's noqa precedent).
        await self._consumer.on_contributions_updated(
            plugin_id=plugin_id,
            event_key=event_key,  # type: ignore[arg-type]
            entries=entries,
        )

    # === Query helpers (NOT in F.1 Protocol; concrete-only) ===

    def get_current_plugin_contributions(
        self,
    ) -> dict[str, list[HookContributionEntry]]:
        """Return a snapshot of current aggregate contributions, keyed by
        event_key. For Drift-Detector consumption per memo §2(g).

        Each event_key's value is the sorted aggregate across all healthy
        plugins. Event_keys with no contributions are NOT included (only
        event_keys with at least one valid entry across all plugins).

        Returned dict is a SHALLOW COPY of the internal state (caller may
        not mutate the lists in-place; consumer should treat as read-only).
        The path-a wiring closes over this method and passes the resulting
        snapshot to inject_hooks(plugin_entries_by_event_key=) on drift
        re-injection (drift_detector.py:91 amended at 0ce2099)."""
        out: dict[str, list[HookContributionEntry]] = {}
        for event_key in CANONICAL_EVENT_KEYS:
            entries = self._aggregate_for_event_key(event_key)
            if entries:
                out[event_key] = entries
        return out


# ============================================================================
# Factory — create_hook_contribution_aggregator
# ============================================================================


def create_hook_contribution_aggregator(
    *,
    artemis_project_dir: Path,
) -> HookContributionAggregatorImpl:
    """Construct a HookContributionAggregatorImpl.

    artemis_project_dir is used for Option B path-prefix validation against
    every plugin-contributed hook command in on_plugin_healthy.

    The daemon's startup (path-a follow-up commit) creates a single
    HookContributionAggregatorImpl via this factory; instantiates the
    consumer via artemis.hooks.injector.start_plugin_contribution_consumer(
    settings_path=..., artemis_project_dir=...) [committed at 0ce2099];
    registers the consumer via aggregator.register_consumer(consumer);
    passes aggregator.get_current_plugin_contributions to drift_detector
    constructor for snapshot consumption (memo §2(g))."""
    return HookContributionAggregatorImpl(
        artemis_project_dir=artemis_project_dir,
    )
