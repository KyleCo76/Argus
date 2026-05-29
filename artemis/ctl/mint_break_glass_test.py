"""Counter-test for mint-break-glass CLI subcommand (PR-A class).

Cell 1: happy-path — empty DB → mint succeeds → RC=0 + token row created
Cell 2: revert-prove counter-test — active token exists → mint fails RC=1

A5 SEALED: test verifies row id (integer) + timestamps shape only.
No sha256_hash bytes or plaintext token captured.

Run: .venv/bin/python /home/claude/Projects/kyle-projects/argus/argus/ctl/mint_break_glass_test.py
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

CTL = "/home/claude/.local/share/pipx/venvs/artemis/bin/artemis-ctl"


def _make_env(data_dir: str) -> dict[str, str]:
    """Build subprocess env with ARTEMIS_DATA_DIR pointed at isolated temp dir."""
    return {**os.environ, "ARTEMIS_DATA_DIR": data_dir}


def cell_1_happy_path() -> None:
    """Empty DB → mint should succeed; verify row exists (shape only)."""
    td = tempfile.mkdtemp(prefix="mint-bg-test-c1-")
    try:
        result = subprocess.run(
            [CTL, "mint-break-glass", "--by-agent-id", "test-admin"],
            env=_make_env(td),
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert result.returncode == 0, (
            f"FAIL cell 1: RC={result.returncode}, stderr={result.stderr!r}"
        )
        assert "token created" in result.stdout, (
            f"FAIL cell 1: stdout missing 'token created': {result.stdout!r}"
        )

        db_path = os.path.join(td, "artemis.db")
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT id, created_at FROM break_glass_tokens WHERE rotated_out_at IS NULL"
        ).fetchone()
        conn.close()
        assert row is not None, "FAIL cell 1: no active break_glass_tokens row found"
        row_id, created_at = row
        assert isinstance(row_id, int) and row_id > 0, (
            f"FAIL cell 1: unexpected row_id shape: {row_id!r}"
        )
        assert isinstance(created_at, int) and created_at > 0, (
            f"FAIL cell 1: unexpected created_at shape: {created_at!r}"
        )

        print(f"Cell 1 PASS: empty DB → mint succeeded RC=0; row id={row_id} shape verified")
    finally:
        shutil.rmtree(td, ignore_errors=True)


def cell_2_active_token_rejects() -> None:
    """Active token exists → second mint should reject with RC=1.

    Revert-prove: if mint_break_glass.py is deleted + pipx reinstalled,
    argparse rejects the subcommand (RC=2) and the assertion on RC=1 fails,
    proving the implementation is load-bearing.
    """
    td = tempfile.mkdtemp(prefix="mint-bg-test-c2-")
    try:
        env = _make_env(td)

        # First mint — must succeed to establish the active token
        first = subprocess.run(
            [CTL, "mint-break-glass", "--by-agent-id", "test-admin-1"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert first.returncode == 0, (
            f"FAIL cell 2 setup: first mint RC={first.returncode}, stderr={first.stderr!r}"
        )

        # Second mint — must be rejected (application-level guard enforces one active row)
        second = subprocess.run(
            [CTL, "mint-break-glass", "--by-agent-id", "test-admin-2"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert second.returncode == 1, (
            f"FAIL cell 2: expected RC=1 (active token exists), got RC={second.returncode}; "
            f"stderr={second.stderr!r}"
        )
        assert "active break-glass token already exists" in second.stderr, (
            f"FAIL cell 2: stderr missing expected message: {second.stderr!r}"
        )

        print("Cell 2 PASS: active token exists → second mint correctly rejected RC=1")
    finally:
        shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    cell_1_happy_path()
    cell_2_active_token_rejects()
    print("All cells PASS")
    sys.exit(0)
