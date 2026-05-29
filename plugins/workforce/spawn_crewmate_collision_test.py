"""C3 §2.6 crewmate_name_collision guard + insert_crewmate name persistence test.

Tests:
  1. spawn_crewmate raises crewmate_name_collision when name already active in crew.
  2. spawn_crewmate with a distinct name proceeds past the collision guard (DB insert
     fails benignly since tmux is absent — we test ONLY the collision-guard path).
  3. insert_crewmate persists name; get_active_crewmate_by_name_in_crew finds it.
  4. Killed crewmate with same name does NOT trigger collision (active-only check).
  5. crewmate_name_invalid raised for names that fail AgentId regex.

Run: .venv/bin/python plugins/workforce/spawn_crewmate_collision_test.py
"""
from __future__ import annotations

import sqlite3
import tempfile
import uuid
from pathlib import Path
from unittest import mock

from artemis._interfaces import CallerContext
from artemis.errors import RejectError
from artemis.permissions.rules import ResolvedRequest


def _ctx(role: str = "pm") -> CallerContext:
    return {
        "caller_session_id": "pm-session",
        "caller_role": role,
        "target_plugin_id": "workforce",
        "issued_at": 1_700_000_000.0,
        "hmac_signature": "",
    }


def _resolved() -> ResolvedRequest:
    return ResolvedRequest(
        caller_context=_ctx(),
        target_agent_id="pm-session",
        relationship="self",
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
    )


def _init_test_db(db_path: Path) -> None:
    """Create a minimal crews + crewmates DB for testing."""
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE crews (
                crew_id      TEXT PRIMARY KEY,
                name         TEXT NOT NULL UNIQUE,
                parent_id    TEXT NOT NULL,
                kind         TEXT,
                created_at   INTEGER NOT NULL,
                status       TEXT NOT NULL,
                dismissed_at INTEGER,
                killed_at    INTEGER
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE crewmates (
                crewmate_id     TEXT PRIMARY KEY,
                crew_id         TEXT NOT NULL,
                parent_id       TEXT NOT NULL,
                created_at      INTEGER NOT NULL,
                status          TEXT NOT NULL,
                killed_at       INTEGER,
                last_cleared_at INTEGER,
                name            TEXT
            )
            """
        )
        # Seed one active crew
        conn.execute(
            "INSERT INTO crews VALUES "
            "('crew-1', 'alpha', 'pm-session', NULL, 1000, 'active', NULL, NULL)"
        )
        conn.commit()


def test_collision_raises_reject_error() -> None:
    """C3: spawn_crewmate raises crewmate_name_collision when name already active."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        # Pre-insert an active crewmate named "my-worker"
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute(
                "INSERT INTO crewmates VALUES "
                "('cm-existing', 'crew-1', 'pm-session', 999, 'active', NULL, NULL, 'my-worker')"
            )
            conn.commit()

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews_tools import spawn_crewmate
            try:
                spawn_crewmate(_resolved(), "alpha", "do something", "my-worker")
                assert False, "Expected RejectError(crewmate_name_collision)"
            except RejectError as exc:
                assert exc.reason == "crewmate_name_collision", (
                    f"Expected reason='crewmate_name_collision', got {exc.reason!r}"
                )
                assert "my-worker" in exc.human_message
                assert exc.correction_hint

    print("PASS C3.1: collision raises crewmate_name_collision RejectError")


def test_no_collision_for_distinct_name() -> None:
    """C3: spawn_crewmate with a different name passes the collision guard.

    spawn_crewmate_session is mocked (LC-T34): the real spawn would create a live
    tmux session on any fleet with tmux present. The mock asserts the spawn path
    IS reached (guard did not fire) without creating any real sessions or dirs.
    """
    _mock_result = {
        "crewmate_id": "mock-uuid",
        "status": "active",
        "dispatched_at": "2026-01-01T00:00:00Z",
    }
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        # Pre-insert active crewmate named "my-worker"
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute(
                "INSERT INTO crewmates VALUES "
                "('cm-existing', 'crew-1', 'pm-session', 999, 'active', NULL, NULL, 'my-worker')"
            )
            conn.commit()

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            with mock.patch(
                "plugins.workforce.crews_tools.spawn_crewmate_session",
                return_value=_mock_result,
            ) as mock_spawn:
                from plugins.workforce.crews_tools import spawn_crewmate
                try:
                    spawn_crewmate(_resolved(), "alpha", "do something", "other-worker")
                except RejectError as exc:
                    if exc.reason == "crewmate_name_collision":
                        assert False, (
                            "Got crewmate_name_collision for a DISTINCT name — guard misfired"
                        )
                    raise
                # Guard passed and spawn path was reached (mock invoked, no real session)
                assert mock_spawn.called, (
                    "spawn_crewmate_session not called — collision guard should have passed"
                )

    print("PASS C3.2: no collision for distinct name (guard did not fire)")


def test_revert_prove_spawn_path_reached() -> None:
    """REVERT-PROVE (LC-T34): confirms spawn_crewmate_session is on the hot path.

    Uses a sentinel side_effect to prove that without the mock in
    test_no_collision_for_distinct_name, the real spawn_crewmate_session would
    be invoked — which on a tmux-equipped fleet creates a real CC session.
    The sentinel raises without creating any real tmux session or dir.
    """
    _sentinel = RuntimeError("SENTINEL: spawn_crewmate_session on hot path")
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            with mock.patch(
                "plugins.workforce.crews_tools.spawn_crewmate_session",
                side_effect=_sentinel,
            ):
                from plugins.workforce.crews_tools import spawn_crewmate
                try:
                    spawn_crewmate(_resolved(), "alpha", "do something", "prove-worker")
                    assert False, "Expected sentinel RuntimeError from spawn_crewmate_session"
                except RuntimeError as exc:
                    assert "SENTINEL" in str(exc), f"Wrong exception: {exc}"

    print("PASS REVERT-PROVE: spawn_crewmate_session is on the hot path for distinct names")


def test_insert_crewmate_persists_name() -> None:
    """C3: insert_crewmate stores name; get_active_crewmate_by_name_in_crew finds it."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        crewmate_id = str(uuid.uuid4())
        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews import (
                get_active_crewmate_by_name_in_crew,
                insert_crewmate,
            )
            insert_crewmate(crewmate_id, "crew-1", "pm-session", 1001, "named-worker")
            row = get_active_crewmate_by_name_in_crew("crew-1", "named-worker")

        assert row is not None, "Expected to find crewmate by name"
        assert row["crewmate_id"] == crewmate_id
        assert row["name"] == "named-worker"
        assert row["status"] == "active"

    print("PASS C3.3: insert_crewmate persists name; get_active_crewmate_by_name_in_crew finds it")


def test_killed_crewmate_does_not_block_name_reuse() -> None:
    """C3: killed crewmate with same name does NOT trigger collision (active-only check)."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        # Insert a KILLED crewmate named "reusable"
        with sqlite3.connect(str(db_path)) as conn:
            conn.execute(
                "INSERT INTO crewmates VALUES "
                "('cm-killed', 'crew-1', 'pm-session', 999, 'killed', 1000, NULL, 'reusable')"
            )
            conn.commit()

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews import get_active_crewmate_by_name_in_crew
            row = get_active_crewmate_by_name_in_crew("crew-1", "reusable")

        assert row is None, (
            "Killed crewmate should NOT block name reuse (active-only check)"
        )

    print("PASS C3.4: killed crewmate does not block name reuse")


def test_invalid_name_raises_reject_error() -> None:
    """C3: crewmate_name_invalid raised for names that fail AgentId regex."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        invalid_names = [
            "MyWorker",     # uppercase
            "-bad-start",   # starts with hyphen
            "bad-end-",     # ends with hyphen
            "a",            # too short (only 1 char, needs ≥2)
            "has space",    # space
            "",             # empty
            "ALLCAPS",      # uppercase
        ]

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            from plugins.workforce.crews_tools import spawn_crewmate
            for bad_name in invalid_names:
                try:
                    spawn_crewmate(_resolved(), "alpha", "prompt", bad_name)
                    assert False, f"Expected RejectError for name={bad_name!r}"
                except RejectError as exc:
                    assert exc.reason == "crewmate_name_invalid", (
                        f"Expected reason='crewmate_name_invalid' for {bad_name!r}; "
                        f"got {exc.reason!r}"
                    )

    print("PASS C3.5: invalid names raise crewmate_name_invalid RejectError")


def test_valid_name_passes_format_check() -> None:
    """C3: valid AgentId names pass format validation (collision guard reached)."""
    _mock_result = {
        "crewmate_id": "mock-uuid",
        "status": "active",
        "dispatched_at": "2026-01-01T00:00:00Z",
    }
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crews.db"
        _init_test_db(db_path)

        valid_names = [
            "ab",           # minimum 2 chars
            "my-worker",
            "worker1",
            "tl-hermes-migration",
            "a1",
        ]

        with mock.patch("plugins.workforce.crews._db_path", return_value=db_path):
            with mock.patch(
                "plugins.workforce.crews_tools.spawn_crewmate_session",
                return_value=_mock_result,
            ):
                from plugins.workforce.crews_tools import spawn_crewmate
                for good_name in valid_names:
                    try:
                        spawn_crewmate(_resolved(), "alpha", "prompt", good_name)
                        # Spawn succeeds (mocked) — format check passed
                    except RejectError as exc:
                        assert exc.reason != "crewmate_name_invalid", (
                            f"Valid name {good_name!r} incorrectly raised crewmate_name_invalid"
                        )
                        # Any other reason (e.g. future validation) is acceptable

    print("PASS C3.6: valid names pass format check")


def main() -> int:
    test_collision_raises_reject_error()
    test_no_collision_for_distinct_name()
    test_revert_prove_spawn_path_reached()
    test_insert_crewmate_persists_name()
    test_killed_crewmate_does_not_block_name_reuse()
    test_invalid_name_raises_reject_error()
    test_valid_name_passes_format_check()
    print("\nPASS: all spawn_crewmate_collision tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
