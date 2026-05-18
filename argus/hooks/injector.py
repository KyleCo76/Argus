"""Atomic .claude/settings.json merge writer for Argus-owned hook entries.

Identifies Argus's own matcher-group entries by the `command` field path
prefix `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh` (Option B convention, CEO-
approved Phase 2→3). The `argus-` prefix lives in the SCRIPT NAME, not the
hook event key name. User-defined matcher groups not matching the prefix
are preserved verbatim.

Writes are atomic via temp+rename. Reads validate JSON shape before merge.

Inviolable #7: this module is the SOLE WRITER of .claude/settings.json
matcher groups in Phase B. Phase F + H plugin contributions reach this
writer via control-plane RPC, NEVER by direct write.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# The 6 CC hook event keys Argus injects matcher groups for.
# Order matches inviolable #4 (hook semantic discriminator).
ARGUS_HOOK_EVENT_KEYS: tuple[str, ...] = (
    "PreToolUse",
    "PostToolUse",
    "Stop",
    "UserPromptSubmit",
    "Notification",
    "TodoWrite",
)


# Map from CC hook event key to the Argus shell script filename (relative).
_SCRIPT_FILENAME_BY_EVENT_KEY: dict[str, str] = {
    "PreToolUse": "argus-pre-tool-use.sh",
    "PostToolUse": "argus-post-tool-use.sh",
    "Stop": "argus-stop.sh",
    "UserPromptSubmit": "argus-user-prompt-submit.sh",
    "Notification": "argus-notification.sh",
    "TodoWrite": "argus-todo-write.sh",
}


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
    HooksDriftedEvent (schema at argus._interfaces.HooksDriftedEvent)."""

    settings_path: Path
    missing_matcher_groups: list[str]  # hook event keys lacking Argus group


def _is_argus_command(command: str, argus_project_dir: Path) -> bool:
    """Option B identifier: True iff the command field path starts with
    `${argus_project_dir}/hooks/argus-`."""
    prefix = str(argus_project_dir / "hooks" / "argus-")
    return command.startswith(prefix)


def _group_has_argus_command(group: dict[str, Any], argus_project_dir: Path) -> bool:
    """True iff the matcher group contains at least one hook command matching
    the Option B prefix."""
    hooks = group.get("hooks", [])
    if not isinstance(hooks, list):
        return False
    return any(
        isinstance(h, dict) and _is_argus_command(h.get("command", ""), argus_project_dir)
        for h in hooks
    )


def _argus_matcher_group_for(event_key: str, argus_project_dir: Path) -> dict[str, Any]:
    """Build the canonical Argus matcher-group entry for a given event key.
    Matcher empty-string = match all tools (CC convention)."""
    script_path = str(argus_project_dir / "hooks" / _SCRIPT_FILENAME_BY_EVENT_KEY[event_key])
    return {
        "matcher": "",
        "hooks": [{"type": "command", "command": script_path}],
    }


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


def inject_hooks(settings_path: Path, argus_project_dir: Path) -> InjectResult:
    """Read settings.json (or treat as empty), merge in Argus matcher groups
    for all 6 event keys, atomic-write back. User-defined matcher groups are
    preserved verbatim; pre-existing Argus matcher groups (identified by
    command path prefix) are REPLACED with fresh canonical entries.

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

    for event_key in ARGUS_HOOK_EVENT_KEYS:
        groups = hooks_section.setdefault(event_key, [])
        if not isinstance(groups, list):
            raise SettingsCorruptedError(
                f"{settings_path}: hooks[{event_key!r}] must be a JSON array"
            )

        argus_groups = [
            g for g in groups
            if isinstance(g, dict) and _group_has_argus_command(g, argus_project_dir)
        ]
        user_groups = [
            g for g in groups
            if not (isinstance(g, dict) and _group_has_argus_command(g, argus_project_dir))
        ]

        was_present = len(argus_groups) > 0
        hooks_section[event_key] = user_groups + [
            _argus_matcher_group_for(event_key, argus_project_dir)
        ]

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


def remove_hooks(settings_path: Path, argus_project_dir: Path) -> RemovalResult:
    """Remove all Argus matcher groups from settings.json. User-defined groups
    are preserved. Empty hooks keys are cleaned up after removal.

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

    for event_key in ARGUS_HOOK_EVENT_KEYS:
        if event_key not in hooks_section:
            continue

        groups = hooks_section[event_key]
        if not isinstance(groups, list):
            continue

        user_groups = [
            g for g in groups
            if not (isinstance(g, dict) and _group_has_argus_command(g, argus_project_dir))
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


def scan_for_drift(settings_path: Path, argus_project_dir: Path) -> DriftReport:
    """Check settings.json for missing Argus matcher groups. Returns a
    DriftReport listing event keys whose Argus group is absent.

    Non-dict hooks section is treated as fully drifted (all 6 keys missing)."""
    data = _read_settings_or_empty(settings_path)

    raw_hooks = data.get("hooks", {})
    hooks_section: dict[str, Any] = raw_hooks if isinstance(raw_hooks, dict) else {}

    missing_matcher_groups: list[str] = []

    for event_key in ARGUS_HOOK_EVENT_KEYS:
        groups = hooks_section.get(event_key, [])
        if not isinstance(groups, list):
            missing_matcher_groups.append(event_key)
            continue

        has_argus = any(
            isinstance(g, dict) and _group_has_argus_command(g, argus_project_dir)
            for g in groups
        )
        if not has_argus:
            missing_matcher_groups.append(event_key)

    return DriftReport(
        settings_path=settings_path,
        missing_matcher_groups=missing_matcher_groups,
    )
