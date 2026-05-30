"""Tests for artemis/hooks/injector.py — PostToolUse+matcher taxonomy invariants."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from artemis.hooks import post_endpoint
from artemis.hooks.injector import (
    _is_artemis_command,
    _is_plugin_command,
    inject_hooks,
    remove_hooks,
)

_VALID_HOOK_EVENTS = {"PreToolUse", "PostToolUse", "Stop", "UserPromptSubmit", "Notification"}


def _inject(settings_path: Path, project_dir: Path) -> dict:
    inject_hooks(settings_path, project_dir)
    return json.loads(settings_path.read_text())


def _argus_groups(groups: list, project_dir: Path) -> list:
    return [
        g for g in groups
        if isinstance(g, dict) and any(
            isinstance(h, dict) and _is_artemis_command(h.get("command", ""), project_dir)
            for h in g.get("hooks", [])
        )
    ]


def test_no_todowrite_top_level_event(tmp_path: Path) -> None:
    """Invariant 1: no hooks["TodoWrite"] key; all top-level keys are valid CC events."""
    settings = tmp_path / ".claude" / "settings.json"
    project_dir = tmp_path / "project"
    (project_dir / "hooks").mkdir(parents=True)

    data = _inject(settings, project_dir)
    hooks = data["hooks"]
    assert "TodoWrite" not in hooks
    assert set(hooks.keys()) <= _VALID_HOOK_EVENTS
    assert "PostToolUse" in hooks


def test_posttooluse_has_two_argus_groups(tmp_path: Path) -> None:
    """Invariant 2: PostToolUse has exactly 2 Argus groups after inject."""
    settings = tmp_path / ".claude" / "settings.json"
    project_dir = tmp_path / "project"
    (project_dir / "hooks").mkdir(parents=True)

    data = _inject(settings, project_dir)
    groups = data["hooks"]["PostToolUse"]
    ag = _argus_groups(groups, project_dir)

    assert len(ag) == 2
    matchers = {g["matcher"] for g in ag}
    assert "" in matchers
    assert "TodoWrite" in matchers

    commands = {h["command"] for g in ag for h in g.get("hooks", [])}
    assert str(project_dir / "hooks" / "artemis-post-tool-use.sh") in commands
    assert str(project_dir / "hooks" / "artemis-todo-write.sh") in commands


def test_idempotent_reinject(tmp_path: Path) -> None:
    """Invariant 3: re-injecting twice yields exactly 2 Argus groups under PostToolUse, not 4."""
    settings = tmp_path / ".claude" / "settings.json"
    project_dir = tmp_path / "project"
    (project_dir / "hooks").mkdir(parents=True)

    _inject(settings, project_dir)
    data = _inject(settings, project_dir)
    ag = _argus_groups(data["hooks"]["PostToolUse"], project_dir)
    assert len(ag) == 2


def test_user_group_preserved(tmp_path: Path) -> None:
    """Invariant 4: pre-seeded user group survives inject, Argus groups appended after."""
    settings = tmp_path / ".claude" / "settings.json"
    project_dir = tmp_path / "project"
    (project_dir / "hooks").mkdir(parents=True)

    user_group = {
        "matcher": "Bash",
        "hooks": [{"type": "command", "command": "/usr/local/bin/my-hook.sh"}],
    }
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"hooks": {"PostToolUse": [user_group]}}))

    data = _inject(settings, project_dir)
    groups = data["hooks"]["PostToolUse"]

    assert user_group in groups
    user_idx = groups.index(user_group)
    argus_idxs = [i for i, g in enumerate(groups) if _argus_groups([g], project_dir)]
    assert all(user_idx < i for i in argus_idxs)
    assert len(argus_idxs) == 2


def test_remove_hooks_removes_both_argus_groups(tmp_path: Path) -> None:
    """Invariant 5: remove_hooks removes both PostToolUse Argus groups; user group survives."""
    settings = tmp_path / ".claude" / "settings.json"
    project_dir = tmp_path / "project"
    (project_dir / "hooks").mkdir(parents=True)

    user_group = {
        "matcher": "Bash",
        "hooks": [{"type": "command", "command": "/usr/local/bin/my-hook.sh"}],
    }
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"hooks": {"PostToolUse": [user_group]}}))

    inject_hooks(settings, project_dir)
    remove_hooks(settings, project_dir)

    data = json.loads(settings.read_text())
    groups = data.get("hooks", {}).get("PostToolUse", [])
    assert len(_argus_groups(groups, project_dir)) == 0
    assert user_group in groups


def test_todo_write_script_is_canonical_not_plugin(tmp_path: Path) -> None:
    """Invariant 6: artemis-todo-write.sh is classified canonical (not plugin)."""
    project_dir = tmp_path / "project"
    (project_dir / "hooks").mkdir(parents=True)

    todo_write_path = str(project_dir / "hooks" / "artemis-todo-write.sh")
    assert _is_plugin_command(todo_write_path, project_dir) is False


def test_hook_event_type_rejects_todowrite() -> None:
    """Invariant 7: HookEventType no longer accepts "TodoWrite"; "PostToolUse" validates."""
    from pydantic import ValidationError

    valid_body = (
        b'{"event_type":"PostToolUse","pane_tty":"/dev/pts/0",'
        b'"observed_at":"2026-05-30T00:00:00Z","payload":{}}'
    )
    event = post_endpoint._HookEventPayload.model_validate_json(valid_body)
    assert event.event_type == "PostToolUse"

    invalid_body = (
        b'{"event_type":"TodoWrite","pane_tty":"/dev/pts/0",'
        b'"observed_at":"2026-05-30T00:00:00Z","payload":{}}'
    )
    with pytest.raises((ValidationError, Exception)):
        post_endpoint._HookEventPayload.model_validate_json(invalid_body)
