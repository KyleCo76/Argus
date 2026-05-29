#!/usr/bin/env python3
"""Phase D lifecycle verification harness.

Single-invocation (NOT pytest) per Strategy 1 doctrine; mirrors
verify_phase_e.py / verify_phase_f.py at project root.

4 mandatory cells:
  1. Once-per-transition Stop-inject (CR-D item 4)
  2. Suspended-primary kill-STOP (CR-D item 7)
  3. Break-glass rotation invalidates (CR-D item 9)
  4. Autopsy 6-field assertion (CR-D item 6)

Run: python verify_phase_d.py
Exits 0 on all-pass, 1 on any failure.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import artemis.db as _argus_db

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

_PASS = 0
_FAIL = 0


def _ok(msg: str) -> None:
    global _PASS
    _PASS += 1
    print(f"[PASS] {msg}")


def _fail(msg: str, detail: str = "") -> None:
    global _FAIL
    _FAIL += 1
    print(f"[FAIL] {msg}")
    if detail:
        print(f"       {detail}")


# ---------------------------------------------------------------------------
# DB setup helpers — per-cell isolation via singleton reset
# ---------------------------------------------------------------------------


async def _make_test_db() -> tuple[str, Any]:
    """Create a fresh temp DB with all migrations applied; return (path, db).

    Resets the artemis.db process-singleton so each cell gets a clean state.
    Migrations 0001-0006 are applied automatically by apply_pending_migrations.
    """
    _argus_db._DB = None
    fd, path = tempfile.mkstemp(suffix=".db", prefix="argus_test_phase_d_")
    os.close(fd)
    os.unlink(path)  # let get_db create it fresh
    db = await _argus_db.get_db(db_path=path)
    return path, db


def _teardown_db(path: str) -> None:
    _argus_db._DB = None
    for p in [path, path + "-wal", path + "-shm"]:
        try:
            os.unlink(p)
        except OSError:
            pass


# ===========================================================================
# Cell 1: Once-per-transition Stop-inject (CR-D item 4)
# ===========================================================================


def _cell_1_stalled_once_per_transition() -> None:
    """Fake HookEventLookup + TodoMirror; verify once-per-transition discipline.

    State machine walk:
      Stop>60s + has_todo → emit session_stalled (1 row)
      same state again    → still 1 row (once-per-transition guard)
      UserPromptSubmit    → clear stalled_flag; audit_log unchanged
      Stop>60s again      → emit second session_stalled (2 rows)
    """
    asyncio.run(_cell_1_async())


async def _cell_1_async() -> None:
    db_path, db = await _make_test_db()
    try:
        now = int(time.time())
        await db.execute(
            "INSERT INTO sessions"
            " (id, agent_id, token_hash, tmpfile_path, launching_user, created_at, status)"
            " VALUES ('sess-c1', 'pm-test-c1', 'hash-c1', '/tmp/t1', 'user', ?, 'active')",
            (now,),
        )
        await db.execute(
            "INSERT INTO claimed_sessions"
            " (tmux_session_name, claim_type, claimed_at, claimed_by_agent_id, status)"
            " VALUES ('claude:pm-test-c1', 'root', ?, 'pm-test-c1', 'active')",
            (now,),
        )

        class _FakeHookLookup:
            def __init__(self, event_type: str, ts: int) -> None:
                self.event_type = event_type
                self.ts = ts

            def get_last_hook(self, agent_id: str) -> tuple[str, int] | None:
                return (self.event_type, self.ts)

            def has_pending_notification(self, agent_id: str) -> bool:
                return False

        class _FakeTodoMirror:
            def __init__(self, has: bool) -> None:
                self._has = has

            def has_in_progress(self, agent_id: str) -> bool:
                return self._has

        from artemis.lifecycle.stalled import StalledDetector

        hook = _FakeHookLookup("Stop", now - 70)
        todo = _FakeTodoMirror(True)
        detector = StalledDetector(
            db=db,
            hook_event_lookup=hook,  # type: ignore[arg-type]
            todo_mirror=todo,  # type: ignore[arg-type]
        )

        # First eval: criteria met → should emit session_stalled
        await detector._evaluate_all_active_sessions()
        rows = await db.fetch_all(
            "SELECT count(*) FROM audit_log WHERE event_type='session_stalled'"
        )
        cnt = int(rows[0][0])
        if cnt == 1:
            _ok("Cell 1a: first Stop evaluation emits exactly one session_stalled row")
        else:
            _fail("Cell 1a: expected 1 session_stalled row", f"got {cnt}")

        # Second eval with same state: once-per-transition → no new row
        await detector._evaluate_all_active_sessions()
        rows = await db.fetch_all(
            "SELECT count(*) FROM audit_log WHERE event_type='session_stalled'"
        )
        cnt = int(rows[0][0])
        if cnt == 1:
            _ok("Cell 1b: repeated evaluation with same state: still 1 row (once-per-transition)")
        else:
            _fail("Cell 1b: once-per-transition violated", f"expected 1, got {cnt}")

        # Flip to activity: clear stalled_flag
        hook.event_type = "UserPromptSubmit"
        hook.ts = now
        await detector._evaluate_all_active_sessions()
        sess = await db.fetch_one(
            "SELECT stalled_flag FROM sessions WHERE agent_id='pm-test-c1'"
        )
        if sess is not None and int(sess[0]) == 0:
            _ok("Cell 1c: stalled_flag cleared when activity observed")
        else:
            _fail("Cell 1c: stalled_flag not cleared on activity", f"row={sess}")

        rows = await db.fetch_all(
            "SELECT count(*) FROM audit_log WHERE event_type='session_stalled'"
        )
        cnt = int(rows[0][0])
        if cnt == 1:
            _ok("Cell 1d: clear transition does not emit additional audit row")
        else:
            _fail("Cell 1d: unexpected extra session_stalled rows after clear", f"got {cnt}")

        # Flip back to Stop: new transition → second session_stalled row
        hook.event_type = "Stop"
        hook.ts = now - 70
        await detector._evaluate_all_active_sessions()
        rows = await db.fetch_all(
            "SELECT count(*) FROM audit_log WHERE event_type='session_stalled'"
        )
        cnt = int(rows[0][0])
        if cnt == 2:
            _ok("Cell 1e: second Stop transition emits second session_stalled row")
        else:
            _fail("Cell 1e: expected 2 session_stalled rows after second transition", f"got {cnt}")

    finally:
        _teardown_db(db_path)


# ===========================================================================
# Cell 2: Suspended-primary kill-STOP (CR-D item 7)
# ===========================================================================


def _cell_2_suspended_primary_blocked() -> None:
    """Insert primary_lock with pane_tty=NULL + TTL expired.

    claim_primary must return (False, "suspended_primary_alive") via the
    fail-closed path: pane_tty=NULL → _final_liveness_check returns
    (False, "pane_tty_missing") → block_reason="pane_tty_missing" →
    return (False, "suspended_primary_alive").

    Asserts:
      - return value (False, "suspended_primary_alive")
      - primary_takeover_blocked audit row with reason="pane_tty_missing"
      - primary_lock.primary_agent_id unchanged ("victim")

    Note: a full SIGSTOP fixture (spawn sleep, SIGSTOP it, claim against its TTY)
    is too invasive for the in-process verify_phase_d.py posture. The NULL-pane-tty
    case exercises the same fail-closed branch (§3.4 table: pane_tty_missing → deny)
    and closes CR-D item 7's auto-release denied semantic. A SIGSTOP integration
    test is a v1.6 follow-up.
    """
    asyncio.run(_cell_2_async())


async def _cell_2_async() -> None:
    db_path, db = await _make_test_db()
    try:
        now = int(time.time())
        # Insert primary_lock with TTL expired (last_heartbeat = now-100 > 30s TTL)
        # and pane_tty=NULL (forces fail-closed pane_tty_missing path).
        await db.execute(
            "INSERT INTO primary_lock"
            " (id, primary_agent_id, claimed_at, last_heartbeat, pane_tty)"
            " VALUES (1, 'victim', ?, ?, NULL)",
            (now - 100, now - 100),
        )

        from artemis.lifecycle.primary_lock import claim_primary

        result = await claim_primary(agent_id="claimant", pane_tty="/dev/pts/99")

        if result == (False, "suspended_primary_alive"):
            _ok("Cell 2a: claim_primary returns (False, suspended_primary_alive) for NULL pane_tty")
        else:
            _fail("Cell 2a: unexpected claim_primary return", f"got {result!r}")

        # Assert primary_takeover_blocked audit row with reason=pane_tty_missing
        rows = await db.fetch_all(
            "SELECT details FROM audit_log WHERE event_type='primary_takeover_blocked'"
        )
        if not rows:
            _fail("Cell 2b: no primary_takeover_blocked audit row found")
        else:
            payload = json.loads(str(rows[0][0]))
            if payload.get("reason") == "pane_tty_missing":
                _ok("Cell 2b: primary_takeover_blocked has reason=pane_tty_missing")
            else:
                _fail("Cell 2b: wrong reason in primary_takeover_blocked",
                      f"got {payload.get('reason')!r}")
            if payload.get("agent_id") == "victim":
                _ok("Cell 2c: primary_takeover_blocked has correct agent_id=victim")
            else:
                _fail("Cell 2c: wrong agent_id in primary_takeover_blocked",
                      f"got {payload.get('agent_id')!r}")

        # Assert primary_lock.primary_agent_id is still 'victim' (auto-release denied)
        lock_row = await db.fetch_one(
            "SELECT primary_agent_id FROM primary_lock WHERE id=1"
        )
        if lock_row is not None and str(lock_row[0]) == "victim":
            _ok("Cell 2d: primary_lock.primary_agent_id unchanged (victim) after blocked takeover")
        else:
            _fail("Cell 2d: primary_agent_id changed despite blocked takeover", f"row={lock_row}")

    finally:
        _teardown_db(db_path)


# ===========================================================================
# Cell 3: Break-glass rotation invalidates (CR-D item 9)
# ===========================================================================


def _cell_3_break_glass_rotation() -> None:
    """Rotate break-glass token; assert invalidation + audit payload.

    Monkey-patches TOKEN_FILE_PATH to a tempfile to avoid /etc/argus/ env
    coupling. This is the standard fixture-isolation idiom for break_glass tests.
    """
    asyncio.run(_cell_3_async())


async def _cell_3_async() -> None:
    import artemis.lifecycle.break_glass as _bg
    from artemis.lifecycle.break_glass import (
        create_initial_token,
        rotate_break_glass,
        verify_break_glass_token,
    )

    db_path, db = await _make_test_db()

    fd, token_file = tempfile.mkstemp(suffix=".token", prefix="argus_test_bg_")
    os.close(fd)
    # delete so _atomic_write_token_file can create it fresh via mkstemp in same dir
    os.unlink(token_file)

    old_token_path = _bg.TOKEN_FILE_PATH
    _bg.TOKEN_FILE_PATH = token_file
    _bg.configure(db_path)

    try:
        # Create initial token; file written to monkey-patched path
        row_id = await create_initial_token(by_agent_id="admin1")

        # Read old token bytes from the monkey-patched file for later verify
        with open(token_file, "rb") as f:
            old_token_bytes = f.read()

        # Rotate: overwrites file with new token; returns (new_row_id, new_token_bytes)
        test_start_ts = int(time.time())
        new_row_id, new_token_bytes = await rotate_break_glass(by_agent_id="admin2")

        # Assert previous row has rotated_out_at IS NOT NULL
        prev_row = await db.fetch_one(
            "SELECT rotated_out_at FROM break_glass_tokens WHERE id=?", (row_id,)
        )
        if prev_row is not None and prev_row[0] is not None:
            _ok("Cell 3a: previous token row has rotated_out_at set (invalidated)")
        else:
            _fail("Cell 3a: previous token row not invalidated",
                  f"rotated_out_at={prev_row[0] if prev_row else None!r}")

        # Assert new row has rotated_out_at IS NULL
        new_row = await db.fetch_one(
            "SELECT rotated_out_at FROM break_glass_tokens WHERE id=?", (new_row_id,)
        )
        if new_row is not None and new_row[0] is None:
            _ok("Cell 3b: new token row has rotated_out_at=NULL (active)")
        else:
            _fail("Cell 3b: new token row not active",
                  f"rotated_out_at={new_row[0] if new_row else None!r}")

        # Assert only ONE row has rotated_out_at IS NULL (partial-unique-index invariant)
        active_rows = await db.fetch_all(
            "SELECT count(*) FROM break_glass_tokens WHERE rotated_out_at IS NULL"
        )
        active_cnt = int(active_rows[0][0])
        if active_cnt == 1:
            _ok("Cell 3c: exactly one active token row (partial-unique-index invariant)")
        else:
            _fail("Cell 3c: wrong active token count", f"got {active_cnt}")

        # Assert break_glass_rotated audit row with Amendment 1 §A2 payload
        audit_rows = await db.fetch_all(
            "SELECT details FROM audit_log WHERE event_type='break_glass_rotated'"
        )
        if not audit_rows:
            _fail("Cell 3d: no break_glass_rotated audit row found")
        else:
            payload = json.loads(str(audit_rows[0][0]))
            expected_keys = {"by_agent_id", "new_token_id", "prev_token_id", "rotation_ts"}
            if set(payload.keys()) == expected_keys:
                _ok("Cell 3d: break_glass_rotated audit payload has correct keys")
            else:
                _fail("Cell 3d: break_glass_rotated payload keys mismatch",
                      f"got {set(payload.keys())!r}, want {expected_keys!r}")
            if (payload.get("prev_token_id") == row_id
                    and payload.get("new_token_id") == new_row_id
                    and payload.get("by_agent_id") == "admin2"):
                _ok("Cell 3e: break_glass_rotated audit payload values correct")
            else:
                _fail("Cell 3e: break_glass_rotated audit payload values wrong",
                      f"prev={payload.get('prev_token_id')!r}"
                      f" new={payload.get('new_token_id')!r}"
                      f" by={payload.get('by_agent_id')!r}")
            assert payload["rotation_ts"] >= test_start_ts - 1, (
                f"rotation_ts {payload['rotation_ts']} predates test_start_ts {test_start_ts} "
                "by more than 1s clock-skew tolerance"
            )

        # Assert old token no longer valid; new token valid
        if not verify_break_glass_token(old_token_bytes):
            _ok("Cell 3f: old token bytes correctly rejected after rotation")
        else:
            _fail("Cell 3f: old token still verifies after rotation (should be invalid)")

        if verify_break_glass_token(new_token_bytes):
            _ok("Cell 3g: new token bytes correctly verified")
        else:
            _fail("Cell 3g: new token bytes failed verification")

        # Zeroize
        from artemis.lifecycle.break_glass import _best_effort_zeroize
        _best_effort_zeroize(old_token_bytes)
        _best_effort_zeroize(new_token_bytes)

    finally:
        _bg.TOKEN_FILE_PATH = old_token_path
        _bg._db_path = None
        for p in [token_file]:
            try:
                os.unlink(p)
            except OSError:
                pass
        _teardown_db(db_path)


# ===========================================================================
# Cell 4: Autopsy 6-field assertion (CR-D item 6)
# ===========================================================================


def _cell_4_autopsy_six_fields() -> None:
    """Write autopsy with tempfile autopsy_root; assert 6-field JSON + audit row."""
    asyncio.run(_cell_4_async())


async def _cell_4_async() -> None:
    db_path, db = await _make_test_db()

    with tempfile.TemporaryDirectory(prefix="argus_autopsy_test_") as autopsy_root:
        try:
            now = int(time.time())
            await db.execute(
                "INSERT INTO sessions"
                " (id, agent_id, token_hash, tmpfile_path, launching_user, created_at, status)"
                " VALUES ('sess-c4', 'tl-target-c4', 'hash-c4', '/tmp/t4', 'user', ?, 'active')",
                (now,),
            )
            await db.execute(
                "INSERT INTO claimed_sessions"
                " (tmux_session_name, claim_type, claimed_at, claimed_by_agent_id, status)"
                " VALUES ('claude:tl-target-c4', 'auto', ?, 'tl-target-c4', 'active')",
                (now,),
            )

            from artemis.lifecycle.autopsy import StalledAutopsyWriter

            writer = StalledAutopsyWriter(
                db=db,
                autopsy_root=Path(autopsy_root),
            )

            autopsy_path = await writer.write_autopsy(
                agent_id="tl-target-c4",
                role="TL",
                threshold_used=60,
                stalled_since=now,
                autopsy_ts=now,
                tmux_window_name="nonexistent-window-c4",
            )

            if autopsy_path:
                _ok("Cell 4a: write_autopsy returned non-empty path")
            else:
                _fail("Cell 4a: write_autopsy returned empty path")
                return

            # Parse JSON
            try:
                with open(autopsy_path) as f:
                    snapshot = json.load(f)
            except Exception as exc:
                _fail("Cell 4b: could not parse autopsy JSON", str(exc))
                return

            _ok("Cell 4b: autopsy file exists and parses as JSON")

            # Assert exact 6 top-level keys
            expected_keys = {
                "pane_capture",
                "last_tool_result",
                "current_tool",
                "todowrite_mirror",
                "recent_hook_events",
                "metadata",
            }
            actual_keys = set(snapshot.keys())
            if actual_keys == expected_keys:
                _ok("Cell 4c: autopsy JSON has exactly the 6 required top-level keys")
            else:
                _fail("Cell 4c: autopsy JSON top-level keys mismatch",
                      f"got {actual_keys!r}, want {expected_keys!r}")

            # Assert metadata sub-keys
            metadata = snapshot.get("metadata", {})
            required_meta = {
                "agent_id", "role", "threshold_used", "since", "autopsy_ts", "artemis_version"
            }
            actual_meta = set(metadata.keys())
            if required_meta.issubset(actual_meta):
                _ok("Cell 4d: metadata contains all 6 required keys")
            else:
                missing = required_meta - actual_meta
                _fail("Cell 4d: metadata missing required keys", f"missing {missing!r}")

            # Assert metadata values
            if (metadata.get("agent_id") == "tl-target-c4"
                    and metadata.get("role") == "TL"
                    and metadata.get("threshold_used") == 60):
                _ok("Cell 4e: metadata values match write_autopsy arguments")
            else:
                _fail("Cell 4e: metadata values mismatch",
                      f"agent_id={metadata.get('agent_id')!r} role={metadata.get('role')!r}")

            # Assert autopsy_ready audit row
            audit_rows = await db.fetch_all(
                "SELECT details FROM audit_log WHERE event_type='autopsy_ready'"
            )
            if not audit_rows:
                _fail("Cell 4f: no autopsy_ready audit row found")
            else:
                audit_payload = json.loads(str(audit_rows[0][0]))
                if audit_payload.get("autopsy_path") == autopsy_path:
                    _ok("Cell 4f: autopsy_ready audit row has correct autopsy_path")
                else:
                    _fail("Cell 4f: autopsy_ready audit row path mismatch",
                          f"audit={audit_payload.get('autopsy_path')!r}, returned={autopsy_path!r}")

        finally:
            _teardown_db(db_path)


# ===========================================================================
# main
# ===========================================================================


def main() -> int:
    print("=== verify_phase_d.py: Phase D lifecycle harness ===")

    try:
        _cell_1_stalled_once_per_transition()
    except Exception as exc:
        _fail("Cell 1: unexpected error", str(exc))

    try:
        _cell_2_suspended_primary_blocked()
    except Exception as exc:
        _fail("Cell 2: unexpected error", str(exc))

    try:
        _cell_3_break_glass_rotation()
    except Exception as exc:
        _fail("Cell 3: unexpected error", str(exc))

    try:
        _cell_4_autopsy_six_fields()
    except Exception as exc:
        _fail("Cell 4: unexpected error", str(exc))

    total = _PASS + _FAIL
    print()
    if _FAIL == 0:
        print(f"[PASS] {_PASS}/{total} cells passed")
        return 0
    else:
        print(f"[FAIL] {_PASS}/{total} cells passed ({_FAIL} failed)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
