"""Break-glass TOCTOU serialization test (EXECUTED).

Proves the BEGIN IMMEDIATE + in-transaction SELECT guard in
create_initial_token() serializes concurrent mint attempts correctly.

Cell 1 (concurrent mint race): asyncio.gather both racers → exactly one
        wins (int row_id); other raises; exactly one active DB row.
Cell 2 (old-token rejection): mint → rotate → old→False, new→True.
Cell 3 (unconfigured guard): _db_path=None → verify returns False, never raises.

Monkeypatches:
  - break_glass.TOKEN_FILE_PATH  → writable temp path (default is root-only)
  - artemis.db._DB singleton     → reset per cell via _setup/_teardown helpers

A5 SEALED: asserts on row_id shape (int > 0) + bool returns only.
No sha256 hashes, token bytes, or plaintext content asserted on.

Run: .venv/bin/python artemis/lifecycle/break_glass_toctou_test.py
"""
from __future__ import annotations

import asyncio
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import artemis.db as _db_mod
import artemis.lifecycle.break_glass as bg
from artemis.db.schema import apply_pending_migrations
from artemis.lifecycle.break_glass import (
    configure,
    create_initial_token,
    rotate_break_glass,
    verify_break_glass_token,
)


async def _setup_db(prefix: str) -> tuple[object, str, str]:
    """Reset singleton, create temp DB with all migrations applied.

    Returns (db, db_path_str, tmp_dir). Caller must _teardown in finally.
    """
    if _db_mod._DB is not None:
        try:
            await _db_mod._DB._conn.close()
        except Exception:
            pass
    _db_mod._DB = None

    td = tempfile.mkdtemp(prefix=prefix)
    db_path = str(Path(td) / "artemis.db")
    apply_pending_migrations(db_path)
    from artemis.db import get_db
    db = await get_db(db_path=db_path)
    return db, db_path, td


async def _teardown_db(td: str) -> None:
    """Close aiosqlite connection, reset singleton, remove temp dir."""
    if _db_mod._DB is not None:
        try:
            await _db_mod._DB._conn.close()
        except Exception:
            pass
    _db_mod._DB = None
    shutil.rmtree(td, ignore_errors=True)


def cell_1_concurrent_mint_race() -> None:
    """asyncio.gather racers → exactly one int winner; exactly one active row."""
    token_dir = tempfile.mkdtemp(prefix="bg-toctou-tok-c1-")
    orig_token_path = bg.TOKEN_FILE_PATH
    bg.TOKEN_FILE_PATH = str(Path(token_dir) / "break-glass.token")

    async def run() -> None:
        _, db_path, td = await _setup_db("bg-toctou-c1-")
        try:
            results = await asyncio.gather(
                create_initial_token("racer-A"),
                create_initial_token("racer-B"),
                return_exceptions=True,
            )
            winners = [r for r in results if isinstance(r, int)]
            losers = [r for r in results if isinstance(r, Exception)]

            assert len(winners) == 1, (
                f"FAIL Cell 1: expected 1 winner, got {len(winners)}; results={results!r}"
            )
            assert len(losers) == 1, (
                f"FAIL Cell 1: expected 1 loser, got {len(losers)}; results={results!r}"
            )
            assert isinstance(winners[0], int) and winners[0] > 0, (
                f"FAIL Cell 1: winner row_id shape fail: {winners[0]!r}"
            )

            # Verify exactly one active row in the DB (shape-only check)
            conn = sqlite3.connect(db_path)
            try:
                active = conn.execute(
                    "SELECT id FROM break_glass_tokens WHERE rotated_out_at IS NULL"
                ).fetchall()
            finally:
                conn.close()
            assert len(active) == 1, (
                f"FAIL Cell 1: expected exactly 1 active row, got {len(active)}"
            )
        finally:
            await _teardown_db(td)

    try:
        asyncio.run(run())
        print("Cell 1 PASS: concurrent mint race — exactly one winner; one active row")
    finally:
        bg.TOKEN_FILE_PATH = orig_token_path
        shutil.rmtree(token_dir, ignore_errors=True)


def cell_2_old_token_rejection() -> None:
    """Mint, rotate, verify old→False and new→True."""
    token_dir = tempfile.mkdtemp(prefix="bg-toctou-tok-c2-")
    token_path = Path(token_dir) / "break-glass.token"
    orig_token_path = bg.TOKEN_FILE_PATH
    bg.TOKEN_FILE_PATH = str(token_path)

    async def run() -> None:
        _, db_path, td = await _setup_db("bg-toctou-c2-")
        try:
            # Mint initial — capture row_id shape only, NOT bytes
            row_id = await create_initial_token("test-admin")
            assert isinstance(row_id, int) and row_id > 0, (
                f"FAIL Cell 2: create_initial_token row_id shape: {row_id!r}"
            )

            # Read raw bytes from token file (32-byte binary; admin transports as hex)
            old_token_bytes = token_path.read_bytes()
            assert len(old_token_bytes) == 32, (
                f"FAIL Cell 2: token file length should be 32 bytes, got {len(old_token_bytes)}"
            )

            # Configure sync verifier with the temp DB path
            configure(db_path)

            # Pre-rotation verify — old token must be True before rotation
            assert verify_break_glass_token(old_token_bytes) is True, (
                "FAIL Cell 2: old token should verify True before rotation"
            )

            # Rotate — capture new_row_id shape only; use bytes only for verify
            new_row_id, new_token_bytes = await rotate_break_glass("test-admin")
            assert isinstance(new_row_id, int) and new_row_id > 0, (
                f"FAIL Cell 2: rotate_break_glass new_row_id shape: {new_row_id!r}"
            )

            # Old token must now be rejected (rotated_out_at IS NOT NULL)
            assert verify_break_glass_token(old_token_bytes) is False, (
                "FAIL Cell 2: old token must return False after rotation"
            )

            # New token must be accepted
            assert verify_break_glass_token(new_token_bytes) is True, (
                "FAIL Cell 2: new token must return True after rotation"
            )
        finally:
            await _teardown_db(td)

    try:
        asyncio.run(run())
        print("Cell 2 PASS: old token rejected; new token accepted after rotation")
    finally:
        bg.TOKEN_FILE_PATH = orig_token_path
        shutil.rmtree(token_dir, ignore_errors=True)


def cell_3_unconfigured_guard() -> None:
    """_db_path=None → verify_break_glass_token returns False, never raises."""
    orig_db_path = bg._db_path
    try:
        bg._db_path = None
        result = verify_break_glass_token("any-string-here")
        assert result is False, (
            f"FAIL Cell 3: expected False for unconfigured verify, got {result!r}"
        )
    finally:
        bg._db_path = orig_db_path

    print("Cell 3 PASS: unconfigured _db_path → False (not raise)")


if __name__ == "__main__":
    cell_1_concurrent_mint_race()
    cell_2_old_token_rejection()
    cell_3_unconfigured_guard()
    print("All 3 PASS")
    sys.exit(0)
