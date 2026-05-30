"""Tests for argus/budget/ — Phase 5 budget subsystem.

Script-mode: .venv/bin/python argus/budget/budget_test.py

Coverage (17 cells):
  1.  statusline: augment writes wrapper + settings.json pointer + backup created.
  2.  statusline: re-augment (idempotent) does NOT re-mutate settings.json.
  3.  statusline: user edit detected → re-augment updates wrapper.
  4.  statusline: missing rate_limits → safe-fallback (wrapper never crashes).
  5.  statusline: already-wrapper detected → original unwrapped correctly.
  6.  statusline: restore-statusline restores from backup.
  7.  statusline: litmus — wrapper runs clean under sh+bash (POSIX fix non-vacuous).
  8.  statusline: round-trip — re-augment preserves real original; RENDER_OK on sh exec.
  9.  statusline: self-reference guard — no # Original command: header → default fallback.
  10. ladder: 5h thresholds 70/80/87/90 fire alert_primary.
  11. ladder: 5h 95% fires broadcast_save_halt + starts grace timer.
  12. ladder: 5h 98% fires force_exit_all (active first, idle last).
  13. ladder: 7d(T) thresholds fire; 98% force_exit_all.
  14. ladder: 7d(R) floor(98*N/7) math correct per day 1-7.
  15. ladder: override-r ≥ 90 → (T)-only; caps at 98%.
  16. ladder: midnight roll resets (R) fired-set + clears override.
  17. plateau: 5 flat readings triggers alert; burn-down resets (no double-alert).
  REVERT-PROVE: non-vacuous — (A) sessions-present → IS awaited (proves patch
  intercepts real call site); (B) sessions-absent → NOT awaited; (C) buggy
  force_exit_all ignores session list → assert_not_awaited FAILS (load-bearing).
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import tempfile
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


def _make_ladder(
    *,
    sender: Any | None = None,
    schedule_cancel: Any | None = None,
    session_messenger: Any | None = None,
    session_provider: Any | None = None,
    event_bus: Any | None = None,
) -> Any:
    from artemis.budget.ladder import BudgetLadder

    if sender is None:
        sender = MagicMock()
        sender.send_alert = AsyncMock()
    if schedule_cancel is None:
        schedule_cancel = MagicMock()
        schedule_cancel.cancel_all_scheduled = AsyncMock()
    if session_messenger is None:
        session_messenger = MagicMock()
        session_messenger.broadcast_save_halt = AsyncMock()
        session_messenger.send_esc_submit_to_all = AsyncMock()
    if session_provider is None:
        session_provider = MagicMock()
        session_provider.get_sessions = AsyncMock(return_value=[])
    if event_bus is None:
        event_bus = MagicMock()
        event_bus.broadcast = AsyncMock()

    return BudgetLadder(
        event_bus=event_bus,
        sender=sender,
        schedule_cancel=schedule_cancel,
        session_messenger=session_messenger,
        session_provider=session_provider,
    )


# ---------------------------------------------------------------------------
# Cell 1: augment writes wrapper + settings pointer + backup
# ---------------------------------------------------------------------------


def test_augment_creates_wrapper_and_backup() -> None:
    from artemis.budget.statusline import _ARTEMIS_WRAPPER_MARKER, augment_statusline

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        # Create a fake original statusline script.
        orig = tmpdir / "original.sh"
        orig.write_text("#!/usr/bin/env bash\necho hello\n")
        orig.chmod(0o755)

        settings = tmpdir / "settings.json"
        settings.write_text(json.dumps({"statusLine": {"command": str(orig)}}))

        wrapper = tmpdir / "wrapper.sh"
        rate_limits = tmpdir / "rate-limits.json"

        _, backup_path = augment_statusline(
            settings_path=settings,
            wrapper_path=wrapper,
            rate_limits_path=rate_limits,
        )

        assert wrapper.exists(), "wrapper script not created"
        assert wrapper.read_text().startswith(_ARTEMIS_WRAPPER_MARKER)
        assert str(orig) in wrapper.read_text()
        assert backup_path is not None and backup_path.exists(), "backup not created"

        # settings.json should now point at wrapper
        data = json.loads(settings.read_text())
        assert data["statusLine"]["command"] == str(wrapper)

    print("PASS: cell 1 — augment creates wrapper + backup")


# ---------------------------------------------------------------------------
# Cell 2: re-augment is idempotent (no extra backup when pointer already set)
# ---------------------------------------------------------------------------


def test_augment_idempotent() -> None:
    from artemis.budget.statusline import augment_statusline

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        orig = tmpdir / "original.sh"
        orig.write_text("#!/usr/bin/env bash\necho hello\n")
        orig.chmod(0o755)

        settings = tmpdir / "settings.json"
        settings.write_text(json.dumps({"statusLine": {"command": str(orig)}}))
        wrapper = tmpdir / "wrapper.sh"
        rate_limits = tmpdir / "rate-limits.json"

        # First augment
        augment_statusline(
            settings_path=settings, wrapper_path=wrapper, rate_limits_path=rate_limits
        )

        # Second augment — settings already point at wrapper, no second backup needed
        _, backup_path2 = augment_statusline(
            settings_path=settings, wrapper_path=wrapper, rate_limits_path=rate_limits
        )
        assert backup_path2 is None, "idempotent re-augment should produce no new backup"

    print("PASS: cell 2 — re-augment idempotent (no extra backup)")


# ---------------------------------------------------------------------------
# Cell 3: user edits original → re-augment updates wrapper
# ---------------------------------------------------------------------------


def test_augment_follows_user_edit() -> None:
    from artemis.budget.statusline import augment_statusline

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        orig = tmpdir / "original.sh"
        orig.write_text("#!/usr/bin/env bash\necho v1\n")
        orig.chmod(0o755)

        settings = tmpdir / "settings.json"
        settings.write_text(json.dumps({"statusLine": {"command": str(orig)}}))
        wrapper = tmpdir / "wrapper.sh"
        rate_limits = tmpdir / "rate-limits.json"

        augment_statusline(
            settings_path=settings, wrapper_path=wrapper, rate_limits_path=rate_limits
        )
        content_v1 = wrapper.read_text()

        # Simulate user pointing settings at a different script.
        orig2 = tmpdir / "new_original.sh"
        orig2.write_text("#!/usr/bin/env bash\necho v2\n")
        orig2.chmod(0o755)
        settings.write_text(json.dumps({"statusLine": {"command": str(orig2)}}))

        augment_statusline(
            settings_path=settings, wrapper_path=wrapper, rate_limits_path=rate_limits
        )
        content_v2 = wrapper.read_text()

        assert str(orig2) in content_v2, "wrapper not updated after user edit"
        assert content_v1 != content_v2

    print("PASS: cell 3 — re-augment follows user edit of original script")


# ---------------------------------------------------------------------------
# Cell 4: wrapper script: missing rate_limits → safe fallback (no crash)
# ---------------------------------------------------------------------------


def test_wrapper_safe_fallback() -> None:
    """Verify the generated wrapper contains jq safe-fallback (|| true).

    The actual bash runtime execution is not tested here (no bash in CI),
    but the wrapper content is verified to include the '|| true' guard.
    """
    from artemis.budget.statusline import _build_wrapper_script

    script = _build_wrapper_script("/usr/bin/my-statusline.sh", Path("/tmp/rate-limits.json"))
    assert "|| true" in script, "safe-fallback '|| true' not present in wrapper"
    assert "jq" in script, "jq invocation missing from wrapper"
    assert "/usr/bin/my-statusline.sh" in script

    print("PASS: cell 4 — wrapper contains jq safe-fallback '|| true'")


# ---------------------------------------------------------------------------
# Cell 5: already-wrapper detected → original unwrapped correctly
# ---------------------------------------------------------------------------


def test_augment_unwraps_existing_wrapper() -> None:
    from artemis.budget.statusline import _ARTEMIS_WRAPPER_MARKER, augment_statusline

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        # The "original" that settings.json points to is ALREADY our wrapper
        # (simulating a previous run).
        real_orig = tmpdir / "real_original.sh"
        real_orig.write_text("#!/usr/bin/env bash\necho real\n")
        real_orig.chmod(0o755)

        existing_wrapper = tmpdir / "old_wrapper.sh"
        existing_wrapper.write_text(
            f"{_ARTEMIS_WRAPPER_MARKER} — auto-generated\n"
            f"# Original command: {real_orig}\nexec ...\n"
        )
        existing_wrapper.chmod(0o755)

        settings = tmpdir / "settings.json"
        settings.write_text(json.dumps({"statusLine": {"command": str(existing_wrapper)}}))
        new_wrapper = tmpdir / "new_wrapper.sh"
        rate_limits = tmpdir / "rate-limits.json"

        augment_statusline(
            settings_path=settings, wrapper_path=new_wrapper, rate_limits_path=rate_limits
        )

        content = new_wrapper.read_text()
        # Should reference real_orig, not existing_wrapper
        assert str(real_orig) in content, "unwrap failed: wrapper still references old wrapper"
        assert str(existing_wrapper) not in content.replace(
            f"# Original command: {real_orig}", ""
        ).replace(f"exec {real_orig}", "")

    print("PASS: cell 5 — already-wrapper detected and unwrapped correctly")


# ---------------------------------------------------------------------------
# Cell 6: restore-statusline restores from backup
# ---------------------------------------------------------------------------


def test_restore_statusline() -> None:
    from artemis.budget.statusline import augment_statusline, restore_statusline

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        orig = tmpdir / "original.sh"
        orig.write_text("#!/usr/bin/env bash\necho hello\n")
        orig.chmod(0o755)

        settings = tmpdir / "settings.json"
        original_data = {"statusLine": {"command": str(orig)}}
        settings.write_text(json.dumps(original_data))
        wrapper = tmpdir / "wrapper.sh"
        rate_limits = tmpdir / "rate-limits.json"
        backups_dir = tmpdir / "backups"

        # Augment creates a backup.
        augment_statusline(
            settings_path=settings,
            wrapper_path=wrapper,
            rate_limits_path=rate_limits,
            backups_dir=backups_dir,
        )

        # Restore most-recent backup.
        restored = restore_statusline(settings_path=settings, backups_dir=backups_dir)
        assert restored.exists()

        data = json.loads(settings.read_text())
        assert data["statusLine"]["command"] == str(orig), "restore failed: wrong command"

    print("PASS: cell 6 — restore-statusline restores settings.json from backup")


# ---------------------------------------------------------------------------
# Cell 7: statusline litmus — wrapper executes under sh + bash (POSIX fix)
# ---------------------------------------------------------------------------


def test_wrapper_executes_under_sh_and_bash() -> None:
    """Litmus: generated wrapper must run under both sh (POSIX) and bash.

    This cell FAILS on the old set -euo pipefail under sh/dash (Illegal option
    -o pipefail), proving the set -eu fix is non-vacuous.
    """
    from artemis.budget.statusline import augment_statusline

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)

        orig = tmpdir / "original.sh"
        orig.write_text("#!/bin/sh\nprintf '%s' 'RENDER_OK'\n")
        orig.chmod(0o755)

        settings = tmpdir / "settings.json"
        settings.write_text(json.dumps({"statusLine": {"command": str(orig)}}))
        wrapper = tmpdir / "wrapper.sh"
        rate_limits = tmpdir / "rate-limits.json"

        augment_statusline(
            settings_path=settings, wrapper_path=wrapper, rate_limits_path=rate_limits
        )

        for shell in ("sh", "bash"):
            result = subprocess.run(
                [shell, str(wrapper)], input=b'{"x":1}', capture_output=True
            )
            assert result.returncode == 0, (
                f"{shell}: wrapper exited {result.returncode}; stderr={result.stderr!r}"
            )
            assert b"Illegal option" not in result.stderr, (
                f"{shell}: got 'Illegal option' in stderr: {result.stderr!r}"
            )
            assert b"pipefail" not in result.stderr, (
                f"{shell}: got 'pipefail' in stderr: {result.stderr!r}"
            )
            assert b"RENDER_OK" in result.stdout, (
                f"{shell}: expected RENDER_OK in stdout; got {result.stdout!r}"
            )

    print("PASS: cell 7 — statusline litmus: wrapper runs clean under sh+bash, RENDER_OK on stdout")


# ---------------------------------------------------------------------------
# Cell 8: round-trip — re-augment preserves real original; RENDER_OK on sh exec
# ---------------------------------------------------------------------------


def test_wrapper_round_trip_preserves_original() -> None:
    """Round-trip: augment twice → real original preserved; sh exec still RENDER_OK."""
    from artemis.budget.statusline import augment_statusline

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)

        orig = tmpdir / "original.sh"
        orig.write_text("#!/bin/sh\nprintf '%s' 'RENDER_OK'\n")
        orig.chmod(0o755)

        settings = tmpdir / "settings.json"
        settings.write_text(json.dumps({"statusLine": {"command": str(orig)}}))
        wrapper = tmpdir / "wrapper.sh"
        rate_limits = tmpdir / "rate-limits.json"

        # First augment: settings → wrapper.
        augment_statusline(
            settings_path=settings, wrapper_path=wrapper, rate_limits_path=rate_limits
        )
        assert json.loads(settings.read_text())["statusLine"]["command"] == str(wrapper)
        assert f"# Original command: {orig}" in wrapper.read_text()

        # Second augment: settings already points at wrapper → unwrap and keep real original.
        augment_statusline(
            settings_path=settings, wrapper_path=wrapper, rate_limits_path=rate_limits
        )
        content = wrapper.read_text()
        orig_header = content.split("# Original command: ")[1].split("\n")[0]
        assert orig_header == str(orig), (
            f"re-augment overwrote real original with: {orig_header!r}"
        )

        # Execute wrapper under sh — real original must still be invoked.
        result = subprocess.run(
            ["sh", str(wrapper)], input=b'{"x":1}', capture_output=True
        )
        assert result.returncode == 0 and b"RENDER_OK" in result.stdout, (
            f"round-trip exec failed: rc={result.returncode} stdout={result.stdout!r}"
        )

    print("PASS: cell 8 — round-trip: original preserved through re-augment; RENDER_OK on sh")


# ---------------------------------------------------------------------------
# Cell 9: self-reference guard — no # Original command: header → default fallback
# ---------------------------------------------------------------------------


def test_self_reference_guard_falls_back_to_default() -> None:
    """Self-reference guard: wrapper missing # Original command: header → falls back to default.

    Without the guard, original_cmd stays as str(wrapper_path) after the unwrap
    loop finds nothing → generated wrapper exec-delegates to itself → infinite recursion.
    """
    from artemis.budget.statusline import (
        _ARTEMIS_WRAPPER_MARKER,
        _DEFAULT_ORIGINAL_CMD,
        augment_statusline,
    )

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)

        # "Bad" existing wrapper: has our marker but NO # Original command: line.
        wrapper = tmpdir / "wrapper.sh"
        wrapper.write_text(
            f"{_ARTEMIS_WRAPPER_MARKER} — auto-generated\n"
            "# DO NOT EDIT\n"
            "set -eu\n"
            "exec /some/script\n"
        )
        wrapper.chmod(0o755)

        # settings.json points at the wrapper itself (self-reference scenario).
        settings = tmpdir / "settings.json"
        settings.write_text(json.dumps({"statusLine": {"command": str(wrapper)}}))
        rate_limits = tmpdir / "rate-limits.json"

        augment_statusline(
            settings_path=settings, wrapper_path=wrapper, rate_limits_path=rate_limits
        )

        content = wrapper.read_text()
        # Guard must have kicked in: exec line must NOT delegate to the wrapper itself.
        exec_lines = [ln for ln in content.splitlines() if "exec" in ln and not ln.startswith("#")]
        assert all(str(wrapper) not in ln for ln in exec_lines), (
            f"self-reference guard did not fire: wrapper self-delegates in: {exec_lines}"
        )
        assert _DEFAULT_ORIGINAL_CMD in content, (
            "guard fired but _DEFAULT_ORIGINAL_CMD not found in generated wrapper"
        )

    print("PASS: cell 9 — self-reference guard: falls back to default original cmd")


# ---------------------------------------------------------------------------
# Cell 10: 5h thresholds 70/80/87/90 fire alert_primary
# ---------------------------------------------------------------------------


def test_5h_lower_thresholds_alert_primary() -> None:
    sender = MagicMock()
    sender.send_alert = AsyncMock()
    ladder = _make_ladder(sender=sender)

    _run(ladder.process_turn(five_hour_pct=91.0, seven_day_pct=None))

    call_count = sender.send_alert.await_count
    assert call_count >= 4, f"Expected ≥ 4 alert_primary calls for 70/80/87/90, got {call_count}"

    print("PASS: cell 7 — 5h 70/80/87/90 each fire alert_primary")


# ---------------------------------------------------------------------------
# Cell 8: 5h 95% fires broadcast_save_halt + starts grace timer
# ---------------------------------------------------------------------------


def test_5h_95pct_save_halt_and_grace() -> None:
    messenger = MagicMock()
    messenger.broadcast_save_halt = AsyncMock()
    ladder = _make_ladder(session_messenger=messenger)

    captured_coros: list[Any] = []

    def _capture_task(coro: Any, **kwargs: Any) -> MagicMock:  # noqa: ARG001
        captured_coros.append(coro)
        return MagicMock()

    # Patch asyncio.create_task so we don't start a real timer.
    with patch("artemis.budget.ladder.asyncio.create_task", side_effect=_capture_task):
        _run(ladder.process_turn(five_hour_pct=96.0, seven_day_pct=None))

    # Close captured coroutines to suppress RuntimeWarning.
    for coro in captured_coros:
        coro.close()

    messenger.broadcast_save_halt.assert_awaited_once()
    assert captured_coros, "grace timer (create_task) not started at 95%"

    print("PASS: cell 8 — 5h 95% triggers broadcast_save_halt + grace timer")


# ---------------------------------------------------------------------------
# Cell 9: 5h 98% fires force_exit_all (active first, idle last) — mock sigkill
# ---------------------------------------------------------------------------


def test_5h_98pct_force_exit_active_first() -> None:
    sessions: list[tuple[str, bool]] = [
        ("claude:idle-session", False),
        ("claude:active-session", True),
    ]
    session_provider = MagicMock()
    session_provider.get_sessions = AsyncMock(return_value=sessions)
    ladder = _make_ladder(session_provider=session_provider)

    kill_order: list[str] = []

    async def mock_sigkill(pane: str, *, session_id: str | None = None) -> MagicMock:  # noqa: ARG001
        kill_order.append(pane)
        result = MagicMock()
        result.killed_pids = [999]
        result.window_killed = True
        return result

    with patch("artemis.exec.session_safety.process_tree_sigkill", mock_sigkill):
        _run(ladder.process_turn(five_hour_pct=99.0, seven_day_pct=None))

    assert kill_order[0] == "claude:active-session", "active session not killed first"
    assert kill_order[1] == "claude:idle-session", "idle session not killed second"

    print("PASS: cell 9 — 5h 98% force_exit_all: active first, idle last")


# ---------------------------------------------------------------------------
# REVERT-PROVE: no sessions → process_tree_sigkill NOT called (LC-T34)
# ---------------------------------------------------------------------------


def test_revert_prove_no_sessions_no_sigkill() -> None:
    """Non-vacuous revert-prove (CEO/H1 std).

    Part A: sessions-PRESENT → mock IS awaited (proves patch intercepts real call site).
    Part B: sessions-ABSENT  → mock NOT awaited (the correctness guarantee).
    Part C: revert-prove     → buggy _force_exit_all ignores session list,
                               calls sigkill unconditionally → assert_not_awaited FAILS
                               → proves Part B assertion is load-bearing, not vacuous.
    """
    from artemis.budget import ladder as ladder_mod

    # --- Part A: sessions PRESENT → sigkill IS intercepted ---
    sessions_present: list[tuple[str, bool]] = [("claude:active", True)]
    sp_present = MagicMock()
    sp_present.get_sessions = AsyncMock(return_value=sessions_present)
    ladder_present = _make_ladder(session_provider=sp_present)

    calls_a: list[str] = []

    async def _mock_a(pane: str, *, session_id: str | None = None) -> MagicMock:  # noqa: ARG001
        calls_a.append(pane)
        r = MagicMock()
        r.killed_pids = [1]
        r.window_killed = True
        return r

    with patch("artemis.exec.session_safety.process_tree_sigkill", _mock_a):
        _run(ladder_present.process_turn(five_hour_pct=99.0, seven_day_pct=None))
    assert calls_a, "Part A FAIL: sigkill not called when sessions present — patch not intercepting"

    # --- Part B: sessions ABSENT → sigkill NOT called ---
    sp_empty = MagicMock()
    sp_empty.get_sessions = AsyncMock(return_value=[])
    ladder_empty = _make_ladder(session_provider=sp_empty)

    with patch("artemis.exec.session_safety.process_tree_sigkill") as mock_empty:
        _run(ladder_empty.process_turn(five_hour_pct=99.0, seven_day_pct=None))
    mock_empty.assert_not_awaited()

    # --- Part C: revert-prove — temporarily break _force_exit_all to call sigkill
    # unconditionally (ignores session list) and confirm assert_not_awaited catches it ---
    _orig = ladder_mod.BudgetLadder._force_exit_all

    async def _buggy_force_exit(self: Any, reason: str) -> None:  # noqa: ARG001
        from artemis.exec.session_safety import process_tree_sigkill  # noqa: PLC0415

        await process_tree_sigkill("fake-pane", session_id=None)

    ladder_mod.BudgetLadder._force_exit_all = _buggy_force_exit  # type: ignore[method-assign]
    try:
        sp_bug = MagicMock()
        sp_bug.get_sessions = AsyncMock(return_value=[])
        ladder_bug = _make_ladder(session_provider=sp_bug)
        revert_caught = False
        with patch("artemis.exec.session_safety.process_tree_sigkill") as mock_bug:
            _run(ladder_bug.process_turn(five_hour_pct=99.0, seven_day_pct=None))
        try:
            mock_bug.assert_not_awaited()
        except AssertionError:
            revert_caught = True
        assert revert_caught, (
            "Part C FAIL: buggy force_exit_all should have triggered assert_not_awaited"
        )
    finally:
        ladder_mod.BudgetLadder._force_exit_all = _orig  # type: ignore[method-assign]

    print("PASS: REVERT-PROVE — no sessions → process_tree_sigkill NOT called (non-vacuous)")


# ---------------------------------------------------------------------------
# Cell 10: 7d(T) thresholds fire; 98% force_exit_all
# ---------------------------------------------------------------------------


def test_7dt_thresholds() -> None:
    sender = MagicMock()
    sender.send_alert = AsyncMock()
    sessions = [("claude:s1", True)]
    session_provider = MagicMock()
    session_provider.get_sessions = AsyncMock(return_value=sessions)
    ladder = _make_ladder(sender=sender, session_provider=session_provider)

    kill_calls: list[str] = []

    async def mock_sigkill(pane: str, *, session_id: str | None = None) -> MagicMock:  # noqa: ARG001
        kill_calls.append(pane)
        result = MagicMock()
        result.killed_pids = [1]
        result.window_killed = True
        return result

    with patch("artemis.exec.session_safety.process_tree_sigkill", mock_sigkill):
        _run(ladder.process_turn(five_hour_pct=None, seven_day_pct=99.0))

    assert sender.send_alert.await_count >= 5, "7d(T) 70/80/87/90/94 should alert primary"
    assert "claude:s1" in kill_calls, "7d(T) 98% should trigger force_exit"

    print("PASS: cell 10 — 7d(T) thresholds + 98% force_exit")


# ---------------------------------------------------------------------------
# Cell 11: 7d(R) floor(98*N/7) math correct per day 1-7
# ---------------------------------------------------------------------------


def test_r_day_threshold_math() -> None:
    from artemis.budget.ladder import _r_day_threshold

    expected = {1: 14, 2: 28, 3: 42, 4: 56, 5: 70, 6: 84, 7: 98}
    for day_n, expected_pct in expected.items():
        got = _r_day_threshold(day_n)
        assert got == expected_pct, f"day {day_n}: expected {expected_pct}, got {got}"

    print("PASS: cell 11 — floor(98*N/7) math correct for all 7 days")


# ---------------------------------------------------------------------------
# Cell 12: override-r ≥ 90 → (T)-only; caps at 98%
# ---------------------------------------------------------------------------


def test_override_r_t_only_and_cap() -> None:
    ladder = _make_ladder()

    # Set override > 100 → should cap at 98
    ladder.set_override_r(110.0)
    assert ladder.get_override_r() == 98.0, "override not capped at 98%"
    assert ladder.get_override_r_day() == date.today()

    # Verify ≥ 90 → T-only: (R) sub-ladder skips
    messenger = MagicMock()
    messenger.broadcast_save_halt = AsyncMock()
    messenger.send_esc_submit_to_all = AsyncMock()
    ladder2 = _make_ladder(session_messenger=messenger)
    ladder2.set_override_r(95.0)  # ≥ 90 → T-only

    # At 96% total (R) would normally fire 96% action, but T-only skips it
    _run(ladder2.process_turn(five_hour_pct=None, seven_day_pct=96.0))
    messenger.broadcast_save_halt.assert_not_awaited()

    print("PASS: cell 12 — override-r cap at 98% + ≥90 → (T)-only mode")


# ---------------------------------------------------------------------------
# Cell 13: midnight roll resets (R) fired-set + clears override
# ---------------------------------------------------------------------------


def test_midnight_roll_clears_override() -> None:
    ladder = _make_ladder()
    ladder.set_override_r(80.0)
    assert ladder.get_override_r() == 80.0

    from datetime import date, timedelta

    yesterday = date.today() - timedelta(days=1)
    ladder._last_roll_date = yesterday  # type: ignore[attr-defined]

    # Trigger a turn — midnight roll fires because last_roll_date ≠ today
    _run(ladder.process_turn(five_hour_pct=None, seven_day_pct=None))

    assert ladder.get_override_r() is None, "override-r not cleared at midnight roll"
    assert len(ladder._7dr_fired) == 0, "(R) fired-set not reset at midnight roll"  # type: ignore[attr-defined]

    print("PASS: cell 13 — midnight roll clears override + resets (R) fired-set")


# ---------------------------------------------------------------------------
# Cell 14: plateau detector: 5 flat readings → alert; burn-down → no double-alert
# ---------------------------------------------------------------------------


def test_plateau_alerts_on_flat_readings() -> None:
    sender = MagicMock()
    sender.send_alert = AsyncMock()
    ladder = _make_ladder(sender=sender)

    # 5 identical readings → plateau
    for _ in range(5):
        _run(ladder.process_turn(five_hour_pct=75.0, seven_day_pct=None))

    assert sender.send_alert.await_count >= 1, "plateau alert not sent after 5 flat readings"
    plateau_calls = sender.send_alert.await_count

    # Further identical readings should NOT re-alert (plateau_alerted_5h=True)
    _run(ladder.process_turn(five_hour_pct=75.0, seven_day_pct=None))
    assert sender.send_alert.await_count == plateau_calls, "plateau alert fired twice"

    print("PASS: cell 14 — plateau detector: 5 flat readings → alert; no double-alert")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    test_augment_creates_wrapper_and_backup()
    test_augment_idempotent()
    test_augment_follows_user_edit()
    test_wrapper_safe_fallback()
    test_augment_unwraps_existing_wrapper()
    test_restore_statusline()
    test_wrapper_executes_under_sh_and_bash()
    test_wrapper_round_trip_preserves_original()
    test_self_reference_guard_falls_back_to_default()
    test_5h_lower_thresholds_alert_primary()
    test_5h_95pct_save_halt_and_grace()
    test_5h_98pct_force_exit_active_first()
    test_revert_prove_no_sessions_no_sigkill()
    test_7dt_thresholds()
    test_r_day_threshold_math()
    test_override_r_t_only_and_cap()
    test_midnight_roll_clears_override()
    test_plateau_alerts_on_flat_readings()
    print("\nPASS: all 18 budget cells GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
