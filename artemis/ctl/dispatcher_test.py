"""Bare-Python smoke for argus/ctl/__init__.py (dispatcher) — 2 cells, no pytest.

Run: .venv/bin/python -m artemis.ctl.dispatcher_test

Cell 1 — Regression guard for "First get_db() call must specify db_path"
RuntimeError (iter-1 CRITICAL-1; PR-A 991ac2f).

Cell 2 — Regression guard for artemis-ctl hang post-subcommand (iter-2 CRITICAL
Finding A; PR-A this commit). Verifies dispatcher closes aiosqlite background
thread so subprocess invocation exits cleanly within deadline.

Counter-test (PR-A revert-prove): remove the get_db prime / connection close
in argus/ctl/__init__.py:main → run this test → expect FAIL; restore → expect
PASS.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile


def main() -> int:
    rc = 0

    # ── Cell 1: dispatcher primes get_db() singleton ───────────────────────────
    tmpdir = tempfile.mkdtemp(prefix="artemis-ctl-dispatcher-smoke-")
    os.environ["ARTEMIS_DATA_DIR"] = tmpdir

    import artemis.db
    artemis.db._DB = None  # reset singleton in case earlier test runs primed it

    import artemis.ctl
    try:
        exit_code = artemis.ctl.main(
            [
                "claim-session", "smoke-test-session",
                "--no-verify-tmux", "--agent-id", "smoke",
            ]
        )
    except RuntimeError as exc:
        if "get_db" in str(exc) or "db_path" in str(exc):
            print(f"FAIL cell 1: dispatcher did not prime get_db: {exc}", flush=True)
            return 1
        raise
    print(
        f"PASS cell 1: dispatcher primed get_db; subcommand exit_code={exit_code}",
        flush=True,
    )

    # ── Cell 2: dispatcher closes aiosqlite thread → subprocess exits ──────────
    # artemis-ctl as installed binary must terminate cleanly within deadline.
    # Pre-fix: aiosqlite background thread persists → process hangs → SIGTERM.
    # Post-fix: connection close in _wrapped's finally → clean exit.
    tmpdir2 = tempfile.mkdtemp(prefix="artemis-ctl-hang-smoke-")
    env = {**os.environ, "ARTEMIS_DATA_DIR": tmpdir2}
    try:
        result = subprocess.run(
            ["artemis-ctl", "claim-session", "hang-smoke-test",
             "--no-verify-tmux", "--agent-id", "smoke"],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,  # deadline: 10s is generous; pre-fix hangs indefinitely
        )
    except subprocess.TimeoutExpired:
        print(
            "FAIL cell 2: artemis-ctl hung past 10s deadline (aiosqlite thread "
            "kept process alive post-subcommand)",
            flush=True,
        )
        return 1
    print(
        f"PASS cell 2: artemis-ctl exited cleanly within deadline; rc={result.returncode}",
        flush=True,
    )

    return rc


if __name__ == "__main__":
    sys.exit(main())
