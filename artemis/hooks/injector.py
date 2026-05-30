"""Atomic .claude/settings.json merge writer for Argus-owned hook entries.

Identifies Argus's own matcher-group entries by the `command` field path
prefix `${ARTEMIS_PROJECT_DIR}/hooks/artemis-*.sh` (Option B convention, CEO-
approved Phase 2→3). The `artemis-` prefix lives in the SCRIPT NAME, not the
hook event key name. User-defined matcher groups not matching the prefix
are preserved verbatim.

Writes are atomic via temp+rename. Reads validate JSON shape before merge.

Inviolable #7: this module is the SOLE WRITER of .claude/settings.json
matcher groups in Phase B. Phase F + H plugin contributions reach this
writer via control-plane RPC, NEVER by direct write.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from artemis._interfaces import HookContributionEntry, HookSemantic

_log = logging.getLogger(__name__)

# The 5 CC hook event keys Argus injects matcher groups for.
# Order matches inviolable #4 (hook semantic discriminator).
ARTEMIS_HOOK_EVENT_KEYS: tuple[str, ...] = (
    "PreToolUse",
    "PostToolUse",
    "Stop",
    "UserPromptSubmit",
    "Notification",
)


# Map from CC hook event key to ordered (matcher, script-filename) tuples.
# PostToolUse emits TWO groups: the catch-all "" + the TodoWrite-scoped group.
_ARTEMIS_CANONICAL_GROUPS: dict[str, tuple[tuple[str, str], ...]] = {
    "PreToolUse": (("", "artemis-pre-tool-use.sh"),),
    "PostToolUse": (
        ("", "artemis-post-tool-use.sh"),
        ("TodoWrite", "artemis-todo-write.sh"),
    ),
    "Stop": (("", "artemis-stop.sh"),),
    "UserPromptSubmit": (("", "artemis-user-prompt-submit.sh"),),
    "Notification": (("", "artemis-notification.sh"),),
}

# All 6 canonical Argus script filenames — excludes them from plugin classification.
_CANONICAL_SCRIPT_FILENAMES: frozenset[str] = frozenset(
    fname for grps in _ARTEMIS_CANONICAL_GROUPS.values() for _, fname in grps
)


class SettingsCorruptedError(Exception):
    """Raised when .claude/settings.json exists but is not valid JSON
    OR not a dict at top level."""


@dataclass(frozen=True)
class InjectResult:
    """Outcome of inject_hooks(). Reports what changed at the matcher-group
    level so the caller can audit-log + emit hooks_drifted events."""

    settings_path: Path
    added_event_keys: list[str]  # hook event keys whose Argus group was newly added
    refreshed_event_keys: list[str]  # event keys whose pre-existing Argus group was replaced
    preserved_user_groups_total: int  # count of non-Argus matcher groups preserved


@dataclass(frozen=True)
class RemovalResult:
    """Outcome of remove_hooks(). Reports what was removed; mirror of InjectResult."""

    settings_path: Path
    removed_event_keys: list[str]
    preserved_user_groups_total: int


@dataclass(frozen=True)
class DriftReport:
    """Outcome of scan_for_drift(). Used by Drift-Detector (B/W5) to emit
    HooksDriftedEvent (schema at artemis._interfaces.HooksDriftedEvent)."""

    settings_path: Path
    missing_matcher_groups: list[str]  # hook event keys lacking Argus group
    missing_plugin_groups: dict[str, list[str]] = field(default_factory=dict)
    """event_key → list of plugin_ids whose contribution is missing for that
    event_key. Compared against the snapshot of expected plugin contributions
    passed in. Empty when no plugin snapshot provided OR no drift detected."""


def _is_artemis_command(command: str, artemis_project_dir: Path) -> bool:
    """Option B identifier: True iff the command field path starts with
    `${artemis_project_dir}/hooks/artemis-`."""
    prefix = str(artemis_project_dir / "hooks" / "artemis-")
    return command.startswith(prefix)


def _is_plugin_command(
    command: str,
    artemis_project_dir: Path,
    plugin_id: str | None = None,
) -> bool:
    """Per memo §2(d): plugin script paths conform to
    `${artemis_project_dir}/hooks/artemis-${plugin_id}-${script_label}.sh`.

    Returns True iff the command path matches the plugin sub-namespace.
    If plugin_id is None, matches ANY plugin (i.e., command starts with
    `${artemis_project_dir}/hooks/artemis-` AND contains another `-` after the
    plugin_id segment, distinguishing from canonical artemis-pre-tool-use.sh
    etc. which have known suffixes).

    Strict implementation note: detect plugin commands by EXCLUSION against
    the canonical 6-script set rather than positive `artemis-<id>-` matching
    (more robust against plugin_id strings that overlap canonical labels).
    """
    prefix = str(artemis_project_dir / "hooks" / "artemis-")
    if not command.startswith(prefix):
        return False
    # Subtract canonical Argus scripts (the 6 in _CANONICAL_SCRIPT_FILENAMES)
    canonical_paths = {
        str(artemis_project_dir / "hooks" / fname)
        for fname in _CANONICAL_SCRIPT_FILENAMES
    }
    if command in canonical_paths:
        return False
    if plugin_id is not None:
        # Targeted match: must start with `artemis-<plugin_id>-`
        targeted_prefix = str(artemis_project_dir / "hooks" / f"artemis-{plugin_id}-")
        return command.startswith(targeted_prefix)
    return True


def _group_has_artemis_command(group: dict[str, Any], artemis_project_dir: Path) -> bool:
    """True iff the matcher group contains at least one hook command matching
    the Option B prefix."""
    hooks = group.get("hooks", [])
    if not isinstance(hooks, list):
        return False
    return any(
        isinstance(h, dict) and _is_artemis_command(h.get("command", ""), artemis_project_dir)
        for h in hooks
    )


def _group_has_plugin_command(group: dict[str, Any], artemis_project_dir: Path) -> bool:
    """True iff the matcher group contains at least one hook command matching
    a plugin sub-namespace path (via _is_plugin_command with plugin_id=None)."""
    hooks = group.get("hooks", [])
    if not isinstance(hooks, list):
        return False
    return any(
        isinstance(h, dict) and _is_plugin_command(h.get("command", ""), artemis_project_dir)
        for h in hooks
    )


def _artemis_matcher_groups_for(event_key: str, artemis_project_dir: Path) -> list[dict[str, Any]]:
    """Build canonical Argus matcher-group entries for a given event key.
    Returns one group per (matcher, script) tuple in _ARTEMIS_CANONICAL_GROUPS."""
    return [
        {
            "matcher": matcher,
            "hooks": [{"type": "command", "command": str(artemis_project_dir / "hooks" / script)}],
        }
        for matcher, script in _ARTEMIS_CANONICAL_GROUPS[event_key]
    ]


def _read_settings_or_empty(settings_path: Path) -> dict[str, Any]:
    """Read settings.json; return parsed dict or empty {} if file absent.
    Raises SettingsCorruptedError if file exists but is malformed."""
    if not settings_path.exists():
        return {}
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SettingsCorruptedError(
            f"{settings_path}: invalid JSON ({exc})"
        ) from exc
    if not isinstance(data, dict):
        raise SettingsCorruptedError(
            f"{settings_path}: top-level value must be a JSON object"
        )
    return data


def _atomic_write_json(settings_path: Path, data: dict[str, Any]) -> None:
    """Atomic temp+rename write. tempfile created in same directory as the
    target (required for os.replace atomicity on same filesystem)."""
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=settings_path.parent,
        prefix=f".{settings_path.name}.",
        suffix=".tmp",
        delete=False,
    ) as tmp:
        json.dump(data, tmp, indent=2)
        tmp.write("\n")
        tmp.flush()
        os.fsync(tmp.fileno())
        tmp_path = tmp.name
    os.replace(tmp_path, settings_path)


def inject_hooks(
    settings_path: Path,
    artemis_project_dir: Path,
    *,
    plugin_entries_by_event_key: dict[str, list[HookContributionEntry]] | None = None,
) -> InjectResult:
    """Read settings.json (or treat as empty), merge in Argus matcher groups
    for all 6 event keys, atomic-write back. User-defined matcher groups are
    preserved verbatim; pre-existing Argus matcher groups (identified by
    command path prefix) are REPLACED with fresh canonical entries.

    If `plugin_entries_by_event_key` is provided (Phase F integration), plugin
    matcher groups are interleaved per joint memo §2(c):

        hooks_section[event_key] = (
            user_groups
            + plugin_groups_sorted_by_priority_then_plugin_id
            + [canonical_argus_matcher_group]
        )

    plugin_entries_by_event_key is keyed by event_key (one of
    ARTEMIS_HOOK_EVENT_KEYS); the value is a list of HookContributionEntry
    ALREADY SORTED ascending by (priority, plugin_id) by F's aggregator
    (per memo §2(e) — consumer trusts input order; do NOT re-sort).

    Pre-existing plugin matcher groups in the file (identified via
    _is_plugin_command path-prefix check) are REPLACED by the new entries.
    User-defined matcher groups (NOT matching _is_artemis_command OR
    _is_plugin_command) are preserved verbatim.

    Returns InjectResult summarizing changes."""
    data = _read_settings_or_empty(settings_path)

    hooks_section = data.setdefault("hooks", {})
    if not isinstance(hooks_section, dict):
        raise SettingsCorruptedError(
            f"{settings_path}: 'hooks' key must be a JSON object"
        )

    added_event_keys: list[str] = []
    refreshed_event_keys: list[str] = []
    preserved_user_groups_total: int = 0

    for event_key in ARTEMIS_HOOK_EVENT_KEYS:
        groups = hooks_section.setdefault(event_key, [])
        if not isinstance(groups, list):
            raise SettingsCorruptedError(
                f"{settings_path}: hooks[{event_key!r}] must be a JSON array"
            )

        # Partition into 3 buckets: argus canonical / plugin-contributed / user-defined
        argus_groups = [
            g for g in groups
            if isinstance(g, dict) and _group_has_artemis_command(g, artemis_project_dir)
        ]
        user_groups = [
            g for g in groups
            if not (isinstance(g, dict) and (
                _group_has_artemis_command(g, artemis_project_dir)
                or _group_has_plugin_command(g, artemis_project_dir)
            ))
        ]

        was_present = len(argus_groups) > 0

        # Build new plugin groups from incoming entries (already sorted by F)
        new_plugin_groups: list[dict[str, Any]] = []
        if plugin_entries_by_event_key is not None:
            for entry in plugin_entries_by_event_key.get(event_key, []):
                new_plugin_groups.append({
                    "matcher": entry["matcher"],
                    "hooks": list(entry["hooks"]),  # defensive copy
                })

        # Final layout per memo §2(c): [user-groups, plugin-groups, canonical-Argus-groups]
        hooks_section[event_key] = (
            user_groups
            + new_plugin_groups
            + _artemis_matcher_groups_for(event_key, artemis_project_dir)
        )

        if was_present:
            refreshed_event_keys.append(event_key)
        else:
            added_event_keys.append(event_key)

        preserved_user_groups_total += len(user_groups)

    _atomic_write_json(settings_path, data)

    return InjectResult(
        settings_path=settings_path,
        added_event_keys=added_event_keys,
        refreshed_event_keys=refreshed_event_keys,
        preserved_user_groups_total=preserved_user_groups_total,
    )


def remove_hooks(settings_path: Path, artemis_project_dir: Path) -> RemovalResult:
    """Remove all Argus matcher groups from settings.json. User-defined groups
    are preserved. Empty hooks keys are cleaned up after removal.

    Also removes plugin-contributed matcher groups (identified by
    _group_has_plugin_command). User-defined groups are always preserved.

    Returns RemovalResult summarising what was removed."""
    data = _read_settings_or_empty(settings_path)

    if "hooks" not in data or not isinstance(data["hooks"], dict):
        return RemovalResult(
            settings_path=settings_path,
            removed_event_keys=[],
            preserved_user_groups_total=0,
        )

    hooks_section: dict[str, Any] = data["hooks"]
    removed_event_keys: list[str] = []
    preserved_user_groups_total: int = 0

    for event_key in ARTEMIS_HOOK_EVENT_KEYS:
        if event_key not in hooks_section:
            continue

        groups = hooks_section[event_key]
        if not isinstance(groups, list):
            continue

        user_groups = [
            g for g in groups
            if not (isinstance(g, dict) and (
                _group_has_artemis_command(g, artemis_project_dir)
                or _group_has_plugin_command(g, artemis_project_dir)
            ))
        ]

        if len(user_groups) < len(groups):
            removed_event_keys.append(event_key)

        if not user_groups:
            del hooks_section[event_key]
        else:
            hooks_section[event_key] = user_groups
            preserved_user_groups_total += len(user_groups)

    if not hooks_section:
        del data["hooks"]

    _atomic_write_json(settings_path, data)

    return RemovalResult(
        settings_path=settings_path,
        removed_event_keys=removed_event_keys,
        preserved_user_groups_total=preserved_user_groups_total,
    )


def scan_for_drift(
    settings_path: Path,
    artemis_project_dir: Path,
    *,
    plugin_snapshot: dict[str, list[HookContributionEntry]] | None = None,
) -> DriftReport:
    """Check settings.json for missing Argus matcher groups. Returns a
    DriftReport listing event keys whose Argus group is absent.

    Non-dict hooks section is treated as fully drifted (all 6 keys missing).

    If plugin_snapshot is provided, scan also detects MISSING plugin groups
    per the snapshot expectation. For each event_key in plugin_snapshot, for
    each HookContributionEntry's plugin_id: verify that at least one matcher
    group in settings.json has a hook command matching the plugin's expected
    sub-namespace prefix (per _is_plugin_command with plugin_id targeted).
    Missing plugin contributions accumulate in DriftReport.missing_plugin_groups.
    """
    data = _read_settings_or_empty(settings_path)

    raw_hooks = data.get("hooks", {})
    hooks_section: dict[str, Any] = raw_hooks if isinstance(raw_hooks, dict) else {}

    missing_matcher_groups: list[str] = []

    for event_key in ARTEMIS_HOOK_EVENT_KEYS:
        groups = hooks_section.get(event_key, [])
        if not isinstance(groups, list):
            missing_matcher_groups.append(event_key)
            continue

        has_argus = any(
            isinstance(g, dict) and _group_has_artemis_command(g, artemis_project_dir)
            for g in groups
        )
        if not has_argus:
            missing_matcher_groups.append(event_key)

    missing_plugin_groups: dict[str, list[str]] = {}
    if plugin_snapshot is not None:
        for event_key, expected_entries in plugin_snapshot.items():
            groups = hooks_section.get(event_key, [])
            if not isinstance(groups, list):
                missing_plugin_groups[event_key] = [e["plugin_id"] for e in expected_entries]
                continue
            missing_for_key: list[str] = []
            for entry in expected_entries:
                plugin_id = entry["plugin_id"]
                present = any(
                    isinstance(g, dict) and any(
                        isinstance(h, dict)
                        and _is_plugin_command(
                            h.get("command", ""), artemis_project_dir, plugin_id=plugin_id
                        )
                        for h in g.get("hooks", [])
                    )
                    for g in groups
                )
                if not present:
                    missing_for_key.append(plugin_id)
            if missing_for_key:
                missing_plugin_groups[event_key] = missing_for_key

    return DriftReport(
        settings_path=settings_path,
        missing_matcher_groups=missing_matcher_groups,
        missing_plugin_groups=missing_plugin_groups,
    )


class _PluginContributionConsumer:
    """v1 consumer of F.4's HookContributionAggregator. Implements
    HookContributionConsumer Protocol (artemis._interfaces:984).

    Maintains in-memory state of current plugin contributions per event_key
    across all healthy plugins. On each on_contributions_updated() call,
    replaces state for that event_key and calls inject_hooks for the full
    merged write.

    Single-task asyncio discipline: state mutation + inject_hooks call are
    atomic from asyncio's perspective (inject_hooks is synchronous; no await
    between mutation and call). No lock needed.

    v2 optimization opportunity (per memo §2(g) CONCUR notes): debounce
    multiple emits within ~100ms window into single inject_hooks call.
    v1 ships per-emit; correct + idempotent + wasteful in multi-key plugin
    transitions; acceptable since transitions are rare.
    """

    def __init__(
        self,
        *,
        settings_path: Path,
        artemis_project_dir: Path,
    ) -> None:
        self._settings_path = settings_path
        self._artemis_project_dir = artemis_project_dir
        self._state: dict[str, list[HookContributionEntry]] = {}

    async def on_contributions_updated(
        self,
        plugin_id: str,
        event_key: HookSemantic,
        entries: list[HookContributionEntry],
    ) -> None:
        """Per Protocol: entries[] is the FULL sorted aggregate for event_key
        across ALL currently-healthy plugins (NOT a delta). Replace prior
        state for event_key and re-inject."""
        self._state[event_key] = entries
        # inject_hooks is synchronous; safe in asyncio context (fast local I/O)
        inject_hooks(
            self._settings_path,
            self._artemis_project_dir,
            plugin_entries_by_event_key=dict(self._state),
        )
        _log.info(
            "plugin contributions updated: plugin_id=%s event_key=%s entry_count=%d",
            plugin_id, event_key, len(entries),
        )

    def get_state_snapshot(self) -> dict[str, list[HookContributionEntry]]:
        """Return a copy of current state (event_key → entries). Used by
        Drift-Detector via dependency injection to get current plugin
        contributions for drift scan + re-injection."""
        return dict(self._state)


def start_plugin_contribution_consumer(
    *,
    settings_path: Path,
    artemis_project_dir: Path,
) -> _PluginContributionConsumer:
    """Factory: build a _PluginContributionConsumer. Caller (daemon lifespan)
    holds the returned reference, registers it with F.4's
    HookContributionAggregator via aggregator.register_consumer(consumer),
    and passes consumer.get_state_snapshot to drift_detector's constructor."""
    return _PluginContributionConsumer(
        settings_path=settings_path,
        artemis_project_dir=artemis_project_dir,
    )
