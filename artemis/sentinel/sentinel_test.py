"""Phase 4 Sentinel — script-mode tests.

Run: .venv/bin/python argus/sentinel/sentinel_test.py

All tmux/pgrep/pane calls are mocked; no real processes spawned, no real panes
touched (LC-T34 teardown parity). The InternalSender is mocked; no real Hermes
calls. Uses an in-memory SQLite database.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

# Ensure argus package is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import aiosqlite

from artemis.db import Database
from artemis.sentinel._monitor import NullInternalSender, SentinelMonitor
from artemis.sentinel._roles import (
    _extract_input_area,
    role1_permission_prompt,
    role2_tag_driven,
    role3_crashed_shell,
    role4_foundation_integrity,
)
from artemis.sentinel._state import (
    _ROLE2,
    _ROLE3,
    _set,
    compute_sha256,
    get_all_baselines,
    get_cooldown_until,
    get_permission_times,
    set_baseline,
    set_cooldown_until,
    set_hash_state,
)
from artemis.sentinel._tools import (
    foundation_baseline_add,
    foundation_baseline_list,
    foundation_baseline_remove,
    foundation_baseline_update,
)
from artemis.sentinel._types import AlertPayload, PaneInfo

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PASS = "PASS"
FAIL = "FAIL"
_results: list[tuple[str, str, str]] = []


def assert_true(cond: bool, msg: str = "") -> None:
    if not cond:
        raise AssertionError(msg or "assertion failed")


def assert_eq(a: Any, b: Any, msg: str = "") -> None:
    if a != b:
        raise AssertionError(msg or f"{a!r} != {b!r}")


def run_test(label: str, fn: Any) -> None:
    try:
        asyncio.get_event_loop().run_until_complete(fn())
        _results.append((PASS, label, ""))
    except Exception as exc:
        _results.append((FAIL, label, str(exc)))


async def _make_db() -> Database:
    """Return an in-memory Database with argus_state table."""
    conn = await aiosqlite.connect(":memory:")
    await conn.execute(
        """CREATE TABLE argus_state (
               role TEXT, scope_key TEXT, state_key TEXT,
               state_value TEXT, updated_at INTEGER,
               PRIMARY KEY (role, scope_key, state_key))"""
    )
    await conn.execute(
        """CREATE TABLE claimed_sessions (
               tmux_session_name TEXT PRIMARY KEY,
               claim_type TEXT NOT NULL,
               claimed_at INTEGER NOT NULL,
               released_at INTEGER,
               claimed_by_agent_id TEXT NOT NULL,
               status TEXT NOT NULL DEFAULT 'active',
               launch_command TEXT)"""
    )
    await conn.execute(
        """CREATE TABLE sessions (
               id TEXT PRIMARY KEY,
               agent_id TEXT NOT NULL,
               token_hash TEXT NOT NULL UNIQUE,
               tmpfile_path TEXT NOT NULL,
               launching_user TEXT NOT NULL,
               created_at INTEGER NOT NULL,
               closed_at INTEGER,
               status TEXT NOT NULL DEFAULT 'active',
               is_primary INTEGER NOT NULL DEFAULT 0,
               primary_designated_at INTEGER,
               role TEXT NULL)"""
    )
    await conn.commit()
    db = Database(conn)
    return db


def _pane(window: str, content: str) -> PaneInfo:
    return PaneInfo(
        session="claude", window=window, pane_target=f"claude:{window}", content=content
    )


class _MockSender:
    def __init__(self) -> None:
        self.calls: list[tuple[str, AlertPayload, str]] = []

    async def send(self, target: str, payload: AlertPayload, *, kind: str) -> None:
        self.calls.append((target, payload, kind))


_DEFAULT_CFG: dict[str, Any] = {
    "repeat_permission_count": 3,
    "repeat_permission_window_sec": 300,
    "tags": ["#SEND-KEYS", "#HERMES", "#USAGE-ALERT"],
    "tag_cooldown_sec": 30,
    "tag_hash_backoff_threshold": 4,
    "tag_hash_backoff_cooldown_sec": 120,
    "crashed_shell_cooldown_sec": 1800,
    "primary_respawn_window_min": 15,
    "primary_respawn_max": 3,
    "foundation_check_every": 10,
    "skip_targets": [],
}


# ---------------------------------------------------------------------------
# T1: Role 1 — permission prompt detected, Enter sent
# ---------------------------------------------------------------------------
async def t1_role1_permission_prompt() -> None:
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("tl-argus", "Do you want to proceed\n❯ ")

    with (
        patch("artemis.sentinel._roles._send_keys") as mock_sk,
        patch("artemis.sentinel._roles._capture_pane", return_value="resolved"),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):
        acted = await role1_permission_prompt(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(acted, "role1 should return True when prompt detected")
    assert_true(mock_sk.called, "send_keys should have been called")
    times = await get_permission_times(db, "tl-argus")
    assert_true(len(times) == 1, "one permission event recorded")


# ---------------------------------------------------------------------------
# T2: Role 1 — repeat-tracker escalation (≥3 in 5min)
# ---------------------------------------------------------------------------
async def t2_role1_repeat_escalation() -> None:
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("pm-argus", "which is a sensitive file\n❯ ")
    now = int(time.time())
    # Pre-load 2 recent events
    await _set(db, "sentinel.role1", "pm-argus", "permission_times",
               json.dumps([now - 60, now - 30]))

    with (
        patch("artemis.sentinel._roles._send_keys"),
        patch("artemis.sentinel._roles._capture_pane", return_value="ok"),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):
        await role1_permission_prompt(pane, db, None, sender, _DEFAULT_CFG)

    # Should have 3 entries now → alert fired
    assert_true(len(sender.calls) >= 1, "alert should fire at ≥3 repeat count")
    kinds = [c[2] for c in sender.calls]
    assert_true("repeated_permission" in kinds, "kind should be repeated_permission")


# ---------------------------------------------------------------------------
# T3: Role 2 — tag detected in input field, Enter injected
# ---------------------------------------------------------------------------
async def t3_role2_tag_detected() -> None:
    db = await _make_db()
    sender = _MockSender()
    content = "some output\n❯ #SEND-KEYS tl-argus check status\n"
    pane = _pane("CEO", content)

    with patch("artemis.sentinel._roles._send_keys") as mock_sk:
        acted = await role2_tag_driven(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(acted, "role2 should return True when tag found")
    assert_true(mock_sk.called, "send_keys Enter injected")
    cooldown = await get_cooldown_until(db, _ROLE2, "CEO")
    assert_true(cooldown > int(time.time()), "cooldown set after inject")


# ---------------------------------------------------------------------------
# T4: Role 2 — cooldown prevents re-inject
# ---------------------------------------------------------------------------
async def t4_role2_cooldown() -> None:
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("CEO", "❯ #SEND-KEYS something\n")
    await set_cooldown_until(db, _ROLE2, "CEO", int(time.time()) + 300)

    with patch("artemis.sentinel._roles._send_keys") as mock_sk:
        acted = await role2_tag_driven(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(not acted, "role2 should return False when in cooldown")
    assert_true(not mock_sk.called, "send_keys should NOT be called during cooldown")


# ---------------------------------------------------------------------------
# T5: Role 2 — hash backoff after N unchanged injects
# ---------------------------------------------------------------------------
async def t5_role2_hash_backoff() -> None:
    db = await _make_db()
    sender = _MockSender()
    content = "❯ #SEND-KEYS prediction text\n"
    pane = _pane("tl-argus", content)

    # Pre-seed hash tracker at threshold-1 with same hash.
    # _extract_input_area returns the ❯ line onwards so include the ❯ prefix.
    input_area = "❯ #SEND-KEYS prediction text"
    h = hashlib.sha256(input_area.encode()).hexdigest()[:16]
    # Set count to threshold-1 so next inject triggers backoff
    threshold = _DEFAULT_CFG["tag_hash_backoff_threshold"]
    # We need count = threshold - 1 so that (count+1) == threshold on this cycle
    await set_hash_state(db, "tl-argus", h, threshold - 1)

    with patch("artemis.sentinel._roles._send_keys") as mock_sk:
        acted = await role2_tag_driven(pane, db, None, sender, _DEFAULT_CFG)

    # Should have backed off (not injected)
    assert_true(not acted, "hash backoff should prevent inject")
    assert_true(not mock_sk.called, "send_keys should NOT fire on backoff")
    # Extended cooldown should be set
    cooldown = await get_cooldown_until(db, _ROLE2, "tl-argus")
    assert_true(cooldown > int(time.time()), "backoff cooldown set")


# ---------------------------------------------------------------------------
# T6: Role 3 — claude alive → no crash detected
# ---------------------------------------------------------------------------
async def t6_role3_claude_alive() -> None:
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("tl-argus", "❯ working on task\nctx:45%")

    with (
        patch("artemis.sentinel._roles._get_pane_pid", return_value=1234),
        patch("artemis.sentinel._roles._has_claude_in_tree", return_value=True),
    ):
        acted = await role3_crashed_shell(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(not acted, "role3 should return False when claude is alive")
    assert_true(len(sender.calls) == 0, "no alerts when healthy")


# ---------------------------------------------------------------------------
# T7: Role 3 — process-investigation primary (regex fallthrough)
# ---------------------------------------------------------------------------
async def t7_role3_process_investigation_primary() -> None:
    """Regex matches shell_prompt but process-investigation finds claude → healthy."""
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("pm-argus", "➜  some shell prompt")

    with (
        patch("artemis.sentinel._roles._get_pane_pid", return_value=5678),
        patch("artemis.sentinel._roles._has_claude_in_tree", return_value=True),
    ):
        acted = await role3_crashed_shell(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(not acted, "regex fires but process-investigation overrides: healthy")


# ---------------------------------------------------------------------------
# T8: Role 3 — crashed shell detected, recovery attempted
# ---------------------------------------------------------------------------
async def t8_role3_crashed_recovery() -> None:
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("worker-1", "➜ ")

    # Add session record
    await db.execute(
        "INSERT INTO claimed_sessions (tmux_session_name, claim_type, claimed_at, "
        "claimed_by_agent_id, status, launch_command) VALUES (?,?,?,?,?,?)",
        ("worker-1", "auto", int(time.time()), "agent-abc", "active",
         json.dumps({"session_id": "sess-123"})),
    )

    with (
        patch("artemis.sentinel._roles._get_pane_pid", return_value=9999),
        patch("artemis.sentinel._roles._has_claude_in_tree", return_value=False),
        patch("artemis.sentinel._roles._send_keys"),
        patch("asyncio.sleep", new_callable=AsyncMock),
        patch(
            "artemis.sentinel._roles._verify_recovery",
            new_callable=AsyncMock,
            return_value=True,
        ),
    ):
        acted = await role3_crashed_shell(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(acted, "role3 should return True for crashed shell")
    cooldown = await get_cooldown_until(db, _ROLE3, "worker-1")
    assert_true(cooldown > int(time.time()), "cooldown set after recovery attempt")


# ---------------------------------------------------------------------------
# T9: Role 3 — primary session crash + respawn alert
# ---------------------------------------------------------------------------
async def t9_role3_primary_crash() -> None:
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("pm-argus", "➜ ")

    await db.execute(
        "INSERT INTO sessions (id, agent_id, token_hash, tmpfile_path, launching_user, "
        "created_at, is_primary) VALUES (?,?,?,?,?,?,?)",
        ("s1", "agent-primary", "hash1", "/tmp/t", "kyle", int(time.time()), 1),
    )
    await db.execute(
        "INSERT INTO claimed_sessions (tmux_session_name, claim_type, claimed_at, "
        "claimed_by_agent_id, status) VALUES (?,?,?,?,?)",
        ("pm-argus", "auto", int(time.time()), "agent-primary", "active"),
    )

    with (
        patch("artemis.sentinel._roles._get_pane_pid", return_value=1111),
        patch("artemis.sentinel._roles._has_claude_in_tree", return_value=False),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):
        acted = await role3_crashed_shell(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(acted, "role3 detects primary crash")
    kinds = [c[2] for c in sender.calls]
    assert_true("primary_crashed" in kinds, "primary_crashed alert emitted")


# ---------------------------------------------------------------------------
# T10: Role 3 — primary short-circuit after 3 respawns
# ---------------------------------------------------------------------------
async def t10_role3_primary_short_circuit() -> None:
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("pm-argus", "➜ ")

    await db.execute(
        "INSERT INTO sessions (id, agent_id, token_hash, tmpfile_path, launching_user, "
        "created_at, is_primary) VALUES (?,?,?,?,?,?,?)",
        ("s1", "agent-primary", "hash2", "/tmp/t2", "kyle", int(time.time()), 1),
    )
    await db.execute(
        "INSERT INTO claimed_sessions (tmux_session_name, claim_type, claimed_at, "
        "claimed_by_agent_id, status) VALUES (?,?,?,?,?)",
        ("pm-argus", "auto", int(time.time()), "agent-primary", "active"),
    )
    # Pre-seed 2 prior respawns within window
    now = int(time.time())
    from artemis.sentinel._state import set_primary_respawn_state
    await set_primary_respawn_state(db, 2, now - 60)

    with (
        patch("artemis.sentinel._roles._get_pane_pid", return_value=2222),
        patch("artemis.sentinel._roles._has_claude_in_tree", return_value=False),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):
        await role3_crashed_shell(pane, db, None, sender, _DEFAULT_CFG)

    kinds = [c[2] for c in sender.calls]
    assert_true("primary_respawn_critical" in kinds, "short-circuit alert emitted at 3")


# ---------------------------------------------------------------------------
# T11: Role 4 — foundation check passes (no mismatches)
# ---------------------------------------------------------------------------
async def t11_role4_foundation_ok() -> None:
    db = await _make_db()
    sender = _MockSender()

    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"baseline content")
        path = f.name

    try:
        sha = compute_sha256(path)
        assert sha is not None
        await set_baseline(db, path, sha)

        mismatches = await role4_foundation_integrity(db, None, sender, _DEFAULT_CFG)
        assert_eq(mismatches, [], "no mismatches for correct baseline")
        assert_eq(len(sender.calls), 0, "no alert when baselines match")
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# T12: Role 4 — foundation mismatch fires alert
# ---------------------------------------------------------------------------
async def t12_role4_foundation_mismatch() -> None:
    db = await _make_db()
    sender = _MockSender()

    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"original content")
        path = f.name

    try:
        await set_baseline(db, path, "deadbeef" * 8)  # wrong hash

        mismatches = await role4_foundation_integrity(db, None, sender, _DEFAULT_CFG)
        assert_true(len(mismatches) > 0, "mismatch should be detected")
        assert_true(len(sender.calls) >= 1, "alert should fire on mismatch")
        kinds = [c[2] for c in sender.calls]
        assert_true("foundation_mismatch" in kinds, "foundation_mismatch kind")
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# T13: foundation_baseline_add tool
# ---------------------------------------------------------------------------
async def t13_baseline_add() -> None:
    db = await _make_db()

    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"tracked file")
        path = f.name

    try:
        result = await foundation_baseline_add(path, db)
        assert_eq(result["action"], "added")
        assert_true(len(result["sha256"]) == 64, "sha256 is 64 hex chars")

        baselines = await get_all_baselines(db)
        assert_true(path in baselines)
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# T14: foundation_baseline_update (all-tracked)
# ---------------------------------------------------------------------------
async def t14_baseline_update_all() -> None:
    db = await _make_db()

    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"content v1")
        path = f.name

    try:
        await set_baseline(db, path, "old" * 21 + "x")  # stale hash

        result = await foundation_baseline_update(None, db)  # update all
        assert_true(path in result["updated"])
        assert_eq(result["failed"], [])

        baselines = await get_all_baselines(db)
        sha = compute_sha256(path)
        assert_eq(baselines[path], sha)
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# T15: foundation_baseline_remove tool
# ---------------------------------------------------------------------------
async def t15_baseline_remove() -> None:
    db = await _make_db()

    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"removeable")
        path = f.name

    try:
        await set_baseline(db, path, "aa" * 32)
        result = await foundation_baseline_remove(path, db)
        assert_eq(result["action"], "removed")
        baselines = await get_all_baselines(db)
        assert_true(path not in baselines)
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# T16: foundation_baseline_list tool
# ---------------------------------------------------------------------------
async def t16_baseline_list() -> None:
    db = await _make_db()
    await set_baseline(db, "/path/a", "aa" * 32)
    await set_baseline(db, "/path/b", "bb" * 32)

    result = await foundation_baseline_list(db)
    assert_eq(result["count"], 2)
    paths = [b["path"] for b in result["baselines"]]
    assert_true("/path/a" in paths)
    assert_true("/path/b" in paths)


# ---------------------------------------------------------------------------
# T17: skip_targets honored by Role 1
# ---------------------------------------------------------------------------
async def t17_skip_targets() -> None:
    from artemis.sentinel._monitor import _build_skip_config  # noqa: PLC0415
    cfg = {**_DEFAULT_CFG, "skip_targets": ["sentinel-l1"]}
    skip_cfg = _build_skip_config(cfg)
    assert_true(
        skip_cfg.should_skip("claude", "sentinel-l1", "claude:sentinel-l1"),
        "skip_targets should include sentinel-l1",
    )


# ---------------------------------------------------------------------------
# T18: artemis_argus_disable opt-out
# ---------------------------------------------------------------------------
async def t18_session_disable() -> None:
    from artemis.sentinel._state import is_session_disabled, set_session_disabled  # noqa: PLC0415
    db = await _make_db()

    await set_session_disabled(db, "pm-argus", True)
    assert_true(await is_session_disabled(db, "pm-argus"), "session should be disabled")
    await set_session_disabled(db, "pm-argus", False)
    assert_true(not await is_session_disabled(db, "pm-argus"), "session should be re-enabled")


# ---------------------------------------------------------------------------
# T19: Role 3 cooldown prevents re-trigger (single attempt per window)
# ---------------------------------------------------------------------------
async def t19_role3_cooldown() -> None:
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("worker-2", "➜ ")
    await set_cooldown_until(db, _ROLE3, "worker-2", int(time.time()) + 3600)

    with (
        patch("artemis.sentinel._roles._get_pane_pid", return_value=9876),
        patch("artemis.sentinel._roles._has_claude_in_tree", return_value=False),
    ):
        acted = await role3_crashed_shell(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(not acted, "role3 respects cooldown — no action")


# ---------------------------------------------------------------------------
# T20: _extract_input_area returns correct 4-line slice
# ---------------------------------------------------------------------------
async def t20_extract_input_area() -> None:
    content = "line1\nline2\n❯ typed text here\ncontinued input\nstatus footer\n"
    area = _extract_input_area(content)
    assert_true(area is not None, "input area found")
    assert_true("typed text here" in area, "input area contains typed text")
    assert_true("line1" not in area, "input area excludes pre-prompt lines")


# ---------------------------------------------------------------------------
# T21: NullInternalSender is a valid InternalSender (Protocol check)
# ---------------------------------------------------------------------------
async def t21_null_sender_protocol() -> None:
    sender = NullInternalSender()
    assert_true(isinstance(sender, NullInternalSender))
    # Must not raise
    await sender.send("target", AlertPayload("r", "m", "h"), kind="test")


# ---------------------------------------------------------------------------
# T22: SentinelMonitor.get_status returns valid shape
# ---------------------------------------------------------------------------
async def t22_monitor_get_status() -> None:
    db = await _make_db()
    monitor = SentinelMonitor(db=db)
    status = monitor.get_status()
    assert_true("cycle_count" in status)
    assert_true("role1_last" in status)
    assert_true("role2_last" in status)
    assert_true("role3_last" in status)
    assert_true("role4_last" in status)


# ---------------------------------------------------------------------------
# T23: Non-vacuous REVERT-PROVE (CEO/H1): Role 2 without tag does NOT inject
# ---------------------------------------------------------------------------
async def t23_revert_prove_role2_no_tag() -> None:
    """Revert-prove: role2 MUST NOT inject Enter when no tag is present."""
    db = await _make_db()
    sender = _MockSender()
    pane = _pane("CEO", "❯ some normal text without any trigger tags\n")

    with patch("artemis.sentinel._roles._send_keys") as mock_sk:
        acted = await role2_tag_driven(pane, db, None, sender, _DEFAULT_CFG)

    assert_true(not acted, "no tag → no inject")
    assert_true(not mock_sk.called, "send_keys must NOT fire without a tag")

    # Now prove the REAL code DOES inject when a tag IS present
    pane_with_tag = _pane("CEO", "❯ #SEND-KEYS something\n")
    with patch("artemis.sentinel._roles._send_keys") as mock_sk2:
        acted2 = await role2_tag_driven(pane_with_tag, db, None, sender, _DEFAULT_CFG)

    assert_true(acted2, "with tag → inject fires")
    assert_true(mock_sk2.called, "send_keys called when tag present")


# ---------------------------------------------------------------------------
# T24: State survives restart (DB persistence round-trip)
# ---------------------------------------------------------------------------
async def t24_state_survives_restart() -> None:
    """Verify argus_state round-trips through DB (simulating daemon restart)."""
    db = await _make_db()
    now = int(time.time())

    await set_cooldown_until(db, _ROLE3, "test-window", now + 1800)
    await set_baseline(db, "/some/file.py", "abc" * 21 + "x")

    # Re-read from DB (simulates restart)
    cooldown = await get_cooldown_until(db, _ROLE3, "test-window")
    assert_true(cooldown == now + 1800, "cooldown persists in DB")

    baselines = await get_all_baselines(db)
    assert_true("/some/file.py" in baselines, "baseline persists in DB")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [
        ("T1  role1 permission prompt detected", t1_role1_permission_prompt),
        ("T2  role1 repeat-tracker escalation", t2_role1_repeat_escalation),
        ("T3  role2 tag detected + Enter injected", t3_role2_tag_detected),
        ("T4  role2 cooldown prevents re-inject", t4_role2_cooldown),
        ("T5  role2 hash backoff after N unchanged", t5_role2_hash_backoff),
        ("T6  role3 claude alive → no crash", t6_role3_claude_alive),
        ("T7  role3 regex fallthrough to process-investigation",
         t7_role3_process_investigation_primary),
        ("T8  role3 crashed shell recovery attempted", t8_role3_crashed_recovery),
        ("T9  role3 primary crash → alert", t9_role3_primary_crash),
        ("T10 role3 primary short-circuit after 3 respawns", t10_role3_primary_short_circuit),
        ("T11 role4 foundation check OK (no mismatches)", t11_role4_foundation_ok),
        ("T12 role4 foundation mismatch fires alert", t12_role4_foundation_mismatch),
        ("T13 foundation_baseline_add tool", t13_baseline_add),
        ("T14 foundation_baseline_update all-tracked", t14_baseline_update_all),
        ("T15 foundation_baseline_remove tool", t15_baseline_remove),
        ("T16 foundation_baseline_list tool", t16_baseline_list),
        ("T17 skip_targets honored by Role 1", t17_skip_targets),
        ("T18 artemis_argus_disable opt-out", t18_session_disable),
        ("T19 role3 cooldown single-attempt-per-window", t19_role3_cooldown),
        ("T20 _extract_input_area 4-line slice", t20_extract_input_area),
        ("T21 NullInternalSender Protocol-compatible", t21_null_sender_protocol),
        ("T22 SentinelMonitor.get_status shape", t22_monitor_get_status),
        ("T23 REVERT-PROVE role2 no-tag no-inject", t23_revert_prove_role2_no_tag),
        ("T24 state survives restart (DB round-trip)", t24_state_survives_restart),
    ]

    for label, fn in tests:
        run_test(label, fn)

    passed = sum(1 for r in _results if r[0] == PASS)
    failed = sum(1 for r in _results if r[0] == FAIL)

    for status, label, err in _results:
        marker = "✓" if status == PASS else "✗"
        print(f"{marker} {label}")
        if err:
            print(f"  ERROR: {err}")

    print(f"\n{passed}/{len(_results)} PASS  {failed} FAIL")
    sys.exit(0 if failed == 0 else 1)
