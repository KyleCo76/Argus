"""Counter-test for artemis-ctl init subcommand (Phase 10 Track B).

Cell 1: config tree created; _migrations table populated; exit 0.
Cell 2: idempotent re-run; same env; exit 0; no duplicate rows.
Cell 3: token mint printed with correct hex shape.
Cell 4: V2→V3 migration with un-checkpointed WAL — row survives.
Cell 5: V2→V3 non-destructive guard — existing V3 DB not overwritten.

Run: .venv/bin/python /home/claude/Projects/kyle-projects/argus/artemis/ctl/init_test.py
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import tempfile

CTL = "/home/claude/Projects/kyle-projects/argus/.venv/bin/artemis-ctl"

_EXPECTED_SUBDIRS = (
    "backups",
    "bash-handoffs",
    "filters",
    "handoffs",
    "plugins/workforce",
    "sessions",
    "state",
)


def _make_env(config_dir: str, data_dir: str) -> dict[str, str]:
    return {
        **os.environ,
        "ARTEMIS_CONFIG_DIR": config_dir,
        "ARTEMIS_DATA_DIR": data_dir,
    }


def cell_1_happy_path() -> None:
    """Config tree + DB created; exit 0."""
    config_dir = tempfile.mkdtemp(prefix="init-test-c1-cfg-")
    data_dir = tempfile.mkdtemp(prefix="init-test-c1-data-")
    try:
        result = subprocess.run(
            [CTL, "init", "--skip-statusline", "--skip-v2-migrate"],
            env=_make_env(config_dir, data_dir),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, (
            f"FAIL cell 1: RC={result.returncode}\n"
            f"stdout={result.stdout!r}\nstderr={result.stderr!r}"
        )

        # Config subdirs created
        for sub in _EXPECTED_SUBDIRS:
            p = os.path.join(config_dir, sub)
            assert os.path.isdir(p), f"FAIL cell 1: subdir missing: {p}"

        # DB created + _migrations table populated
        db_path = os.path.join(data_dir, "artemis.db")
        assert os.path.exists(db_path), f"FAIL cell 1: DB not found at {db_path}"
        conn = sqlite3.connect(db_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM _migrations").fetchone()[0]
            assert count > 0, f"FAIL cell 1: _migrations table empty (count={count})"
        finally:
            conn.close()

        print(f"Cell 1 PASS: config tree ready; DB migrated ({count} migrations)")
    finally:
        shutil.rmtree(config_dir, ignore_errors=True)
        shutil.rmtree(data_dir, ignore_errors=True)


def cell_2_idempotent_rerun() -> None:
    """Re-run with same env; exit 0; no duplicate _migrations rows."""
    config_dir = tempfile.mkdtemp(prefix="init-test-c2-cfg-")
    data_dir = tempfile.mkdtemp(prefix="init-test-c2-data-")
    try:
        env = _make_env(config_dir, data_dir)
        base_args = [CTL, "init", "--skip-statusline", "--skip-v2-migrate"]

        first = subprocess.run(base_args, env=env, capture_output=True, text=True, timeout=30)
        assert first.returncode == 0, f"FAIL cell 2 setup: RC={first.returncode}"

        db_path = os.path.join(data_dir, "artemis.db")
        conn = sqlite3.connect(db_path)
        count_before = conn.execute("SELECT COUNT(*) FROM _migrations").fetchone()[0]
        conn.close()

        second = subprocess.run(base_args, env=env, capture_output=True, text=True, timeout=30)
        assert second.returncode == 0, (
            f"FAIL cell 2: idempotent RC={second.returncode}\nstderr={second.stderr!r}"
        )

        conn2 = sqlite3.connect(db_path)
        try:
            count_after = conn2.execute("SELECT COUNT(*) FROM _migrations").fetchone()[0]
            assert count_before == count_after, (
                f"FAIL cell 2: _migrations count changed {count_before} → {count_after}"
            )
        finally:
            conn2.close()

        print(f"Cell 2 PASS: idempotent re-run exit 0; _migrations count stable ({count_before})")
    finally:
        shutil.rmtree(config_dir, ignore_errors=True)
        shutil.rmtree(data_dir, ignore_errors=True)


def cell_3_token_mint() -> None:
    """--by-agent-id mints token; hex shape verified (len=64, all hex chars)."""
    config_dir = tempfile.mkdtemp(prefix="init-test-c3-cfg-")
    data_dir = tempfile.mkdtemp(prefix="init-test-c3-data-")
    try:
        env = _make_env(config_dir, data_dir)

        result = subprocess.run(
            [CTL, "init", "--skip-statusline", "--skip-v2-migrate", "--by-agent-id", "test-agent"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, (
            f"FAIL cell 3: RC={result.returncode}\nstderr={result.stderr!r}"
        )
        assert "primary-bootstrap token" in result.stdout, (
            f"FAIL cell 3: token not printed: {result.stdout!r}"
        )

        # Extract hex token from stdout (last non-empty line after the header)
        lines = [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]
        token_line = lines[-1]
        assert len(token_line) == 64, (
            f"FAIL cell 3: token line len={len(token_line)!r} (expected 64)"
        )
        assert all(c in "0123456789abcdef" for c in token_line), (
            f"FAIL cell 3: token not hex: {token_line!r}"
        )

        print(f"Cell 3 PASS: token minted; hex shape verified (len={len(token_line)})")

        # Re-run with live session → NOTE printed, exit 0
        # (no active session in DB yet — skip the live-primary edge case;
        # mint_bootstrap_token only rejects when is_primary=1 active session exists)
        print("Cell 3 PASS (token shape only; live-primary rejection tested by primary_bootstrap)")
    finally:
        shutil.rmtree(config_dir, ignore_errors=True)
        shutil.rmtree(data_dir, ignore_errors=True)


def cell_4_v2_migration_wal_survives() -> None:
    """V2→V3 migration: un-checkpointed WAL data survives the copy.

    Simulates kill-9 on V2 daemon: data committed to WAL but never
    checkpointed into main .db. Both -wal and -shm are copied alongside
    .db; SQLite replays the WAL on first V3 open, recovering all rows.

    init uses a sentinel file (.v2-migrated in config root) to detect first
    run because the ctl dispatcher always creates the V3 DB before run()
    executes — file-existence alone cannot identify a fresh install.
    """
    v2_dir = tempfile.mkdtemp(prefix="init-test-c4-v2-")
    v3_dir = tempfile.mkdtemp(prefix="init-test-c4-v3-")
    cfg_dir = tempfile.mkdtemp(prefix="init-test-c4-cfg-")
    v2_db = os.path.join(v2_dir, "argus.db")

    # Seed V2 DB: WAL mode, autocheckpoint disabled, data committed to WAL only.
    # Keep conn open to hold the WAL alive (passive checkpoint only fires without readers).
    conn = sqlite3.connect(v2_db)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("CREATE TABLE wal_test (val INTEGER)")
        conn.execute("INSERT INTO wal_test VALUES (42)")
        conn.commit()

        wal_path = v2_db + "-wal"
        assert os.path.exists(wal_path), (
            f"FAIL cell 4 setup: -wal not present after commit "
            f"(wal_autocheckpoint=0 should prevent checkpoint): {wal_path}"
        )

        # Fresh cfg_dir has no sentinel → migration runs; V2 conn still open, WAL present.
        env = {
            **os.environ,
            "ARTEMIS_CONFIG_DIR": cfg_dir,
            "ARTEMIS_DATA_DIR": v3_dir,
            "ARGUS_DATA_DIR": v2_dir,
        }
        result = subprocess.run(
            [CTL, "init", "--skip-statusline"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, (
            f"FAIL cell 4: RC={result.returncode}\nstderr={result.stderr!r}"
        )
        assert "V2→V3 migration" in result.stdout, (
            f"FAIL cell 4: migration not reported in stdout: {result.stdout!r}"
        )
        assert os.path.exists(os.path.join(cfg_dir, ".v2-migrated")), (
            "FAIL cell 4: sentinel file .v2-migrated not written to config root"
        )
    finally:
        conn.close()

    # After conn close, check V3 DB for the WAL row.
    v3_db = os.path.join(v3_dir, "artemis.db")
    assert os.path.exists(v3_db), f"FAIL cell 4: V3 DB not created at {v3_db}"
    conn2 = sqlite3.connect(v3_db)
    try:
        rows = conn2.execute("SELECT val FROM wal_test").fetchall()
        assert rows == [(42,)], (
            f"FAIL cell 4: WAL data lost in V3 (un-checkpointed row missing); got {rows!r}"
        )
    finally:
        conn2.close()

    print("Cell 4 PASS: V2→V3 migration; un-checkpointed WAL row recovered in V3; sentinel written")
    shutil.rmtree(v2_dir, ignore_errors=True)
    shutil.rmtree(v3_dir, ignore_errors=True)
    shutil.rmtree(cfg_dir, ignore_errors=True)


def cell_5_v2_migration_non_destructive() -> None:
    """Sentinel present → copy skipped; established V3 DB unchanged.

    The sentinel file (.v2-migrated in config root) protects established V3
    installs from being overwritten on subsequent init runs. Pre-writing the
    sentinel simulates a V3 install that has already completed migration.
    """
    v2_dir = tempfile.mkdtemp(prefix="init-test-c5-v2-")
    v3_dir = tempfile.mkdtemp(prefix="init-test-c5-v3-")
    cfg_dir = tempfile.mkdtemp(prefix="init-test-c5-cfg-")
    v2_db = os.path.join(v2_dir, "argus.db")

    # Seed V2 DB with a canary row.
    conn_v2 = sqlite3.connect(v2_db)
    conn_v2.execute("CREATE TABLE canary (val TEXT)")
    conn_v2.execute("INSERT INTO canary VALUES ('v2-canary')")
    conn_v2.commit()
    conn_v2.close()

    # Pre-write the sentinel file to config root → simulates established V3 install.
    # init must create the config root first; we create it manually here.
    os.makedirs(cfg_dir, exist_ok=True)
    open(os.path.join(cfg_dir, ".v2-migrated"), "w").close()

    env = {
        **os.environ,
        "ARTEMIS_CONFIG_DIR": cfg_dir,
        "ARTEMIS_DATA_DIR": v3_dir,
        "ARGUS_DATA_DIR": v2_dir,
    }
    result = subprocess.run(
        [CTL, "init", "--skip-statusline"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, (
        f"FAIL cell 5: RC={result.returncode}\nstderr={result.stderr!r}"
    )
    assert "V2→V3 migration" not in result.stdout, (
        f"FAIL cell 5: migration copy ran despite sentinel; stdout={result.stdout!r}"
    )

    # V2 canary table must NOT appear in V3 DB (copy was skipped).
    v3_db = os.path.join(v3_dir, "artemis.db")
    conn_check = sqlite3.connect(v3_db)
    try:
        tables = {
            r[0]
            for r in conn_check.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert "canary" not in tables, (
            f"FAIL cell 5: V2 'canary' table appeared in V3 (copy not skipped); tables={tables}"
        )
    finally:
        conn_check.close()

    print(
        f"Cell 5 PASS: sentinel present → copy skipped; V2 canary absent from V3; "
        f"init RC={result.returncode}"
    )
    shutil.rmtree(v2_dir, ignore_errors=True)
    shutil.rmtree(v3_dir, ignore_errors=True)
    shutil.rmtree(cfg_dir, ignore_errors=True)


def main() -> int:
    cell_1_happy_path()
    cell_2_idempotent_rerun()
    cell_3_token_mint()
    cell_4_v2_migration_wal_survives()
    cell_5_v2_migration_non_destructive()
    print("\nPASS: all 5 init cells")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
