"""LC-T21 zero-key-bypass test (EXECUTED).

CEO doctrine 2026-05-23 §6.2: auth gates MUST DB-validate keys; syntactic
length-check alone is auth-gate bypass.

Cell 1 (zero-key REJECT): all-zeros key → AuthKeyError (not in DB).
Cell 2 (valid-key PASS):  seeded key   → no raise (revert-prove).

Strategy: monkeypatch artemis.ctl._auth._ALETHEIA_DB to a temp sqlite3
DB we control with a real 64-hex key row seeded.

A5 SEALED: no key bytes printed or asserted on content.

Run: .venv/bin/python artemis/ctl/lct21_zero_key_test.py
"""
from __future__ import annotations

import os
import secrets
import sqlite3
import sys
import tempfile
from pathlib import Path

import artemis.ctl._auth as _auth_mod
from artemis.ctl._auth import AuthKeyError, verify_aletheia_key_from_env


def _seed_aletheia_db(db_path: Path) -> str:
    """Create a minimal aletheia-shaped DB with one active 64-hex key row.

    Returns the seeded key_value (64 hex chars).
    The DB must have a real row so that Cell 1 tests rejection by value,
    not by the absence of any matching row for any key (tautology guard).
    """
    key_value = secrets.token_hex(32)  # 64 hex chars
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE keys"
        " (key_value TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)"
    )
    conn.execute("INSERT INTO keys (key_value, revoked) VALUES (?, 0)", (key_value,))
    conn.commit()
    conn.close()
    return key_value


def _set_env_key(keyfile: Path) -> None:
    os.environ["LIVETEST_ALETHEIA_KEY"] = str(keyfile)


def _clear_env_key(orig: str | None) -> None:
    if orig is not None:
        os.environ["LIVETEST_ALETHEIA_KEY"] = orig
    else:
        os.environ.pop("LIVETEST_ALETHEIA_KEY", None)


def cell_1_zero_key_reject() -> None:
    """All-zeros key is rejected: not in DB even though length is valid."""
    with tempfile.TemporaryDirectory(prefix="lct21-c1-") as td:
        db_path = Path(td) / "aletheia.db"
        _seed_aletheia_db(db_path)  # DB has a real key row — NOT zeros

        zero_key = "0" * 64
        keyfile = Path(td) / "keyfile.txt"
        keyfile.write_text(zero_key)

        orig_db = _auth_mod._ALETHEIA_DB
        orig_env = os.environ.pop("LIVETEST_ALETHEIA_KEY", None)
        try:
            _auth_mod._ALETHEIA_DB = db_path  # type: ignore[assignment]
            _set_env_key(keyfile)
            raised = False
            try:
                verify_aletheia_key_from_env()
            except AuthKeyError:
                raised = True
            assert raised, "FAIL Cell 1: AuthKeyError NOT raised for all-zeros key"
        finally:
            _auth_mod._ALETHEIA_DB = orig_db
            _clear_env_key(orig_env)

    print("Cell 1 PASS: zero-key correctly rejected (AuthKeyError raised)")


def cell_2_valid_key_pass() -> None:
    """Seeded valid key is accepted — proves gate is not rejecting everything."""
    with tempfile.TemporaryDirectory(prefix="lct21-c2-") as td:
        db_path = Path(td) / "aletheia.db"
        real_key = _seed_aletheia_db(db_path)

        keyfile = Path(td) / "keyfile.txt"
        keyfile.write_text(real_key)

        orig_db = _auth_mod._ALETHEIA_DB
        orig_env = os.environ.pop("LIVETEST_ALETHEIA_KEY", None)
        try:
            _auth_mod._ALETHEIA_DB = db_path  # type: ignore[assignment]
            _set_env_key(keyfile)
            verify_aletheia_key_from_env()  # must NOT raise
        finally:
            _auth_mod._ALETHEIA_DB = orig_db
            _clear_env_key(orig_env)

    print("Cell 2 PASS: valid seeded key accepted (no AuthKeyError)")


if __name__ == "__main__":
    cell_1_zero_key_reject()
    cell_2_valid_key_pass()
    sys.exit(0)
