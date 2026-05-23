"""Bare-Python smoke for argus/ctl/__init__.py (dispatcher) — 1 cell, no pytest.

Run: .venv/bin/python -m argus.ctl.dispatcher_test

Verifies the CLI dispatcher primes the get_db() process-singleton with db_path
before running subcommand coroutines. Regression guard for the
"First get_db() call must specify db_path" RuntimeError surfaced by Tier B iter-1.

Counter-test (PR-A revert-prove): remove the get_db prime in
argus/ctl/__init__.py:main → run this test → expect FAIL with RuntimeError;
restore → expect PASS.
"""

from __future__ import annotations

import os
import sys
import tempfile


def main() -> int:
    # Cell 1: dispatcher primes get_db() singleton before subcommand coroutine.
    tmpdir = tempfile.mkdtemp(prefix="argus-ctl-dispatcher-smoke-")
    os.environ["ARGUS_DATA_DIR"] = tmpdir

    import argus.db
    argus.db._DB = None  # reset singleton in case earlier test runs primed it

    import argus.ctl
    try:
        exit_code = argus.ctl.main(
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

    # Subcommand exit_code may be any value (claim outcome varies in tmpdir env);
    # the contract under test is "no RuntimeError on the get_db prime path."
    print(
        f"PASS cell 1: dispatcher primed get_db; subcommand exit_code={exit_code}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
