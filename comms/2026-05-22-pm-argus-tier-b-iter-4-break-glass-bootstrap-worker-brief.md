# Worker Brief — tier-b-iter-4-break-glass-bootstrap-w1

**Parent:** pm-argus
**Type:** sonnet WORKER (PR-A class)
**Authorization:** CEO #4 §13 STAMP iter-3 + Option A authorized 2026-05-22 ~06:55 UTC
**Source:** `comms/2026-05-22-ceo4-section-13-stamp-iter-3-option-a-iter-4-authorize.md` §3.2
**Mission:** Implement F-iter3-4 fix: new `mint-break-glass` CLI subcommand wrapping existing `argus.lifecycle.break_glass.create_initial_token`. PR-A class with counter-test discipline.

---

## §0 — PM-Argus design election (PR-A scope)

PM-Argus elects **Option (a): new `mint-break-glass` CLI subcommand** (NOT `--bootstrap` flag on rotate-break-glass).

**Rationale:**
- `argus.lifecycle.break_glass.create_initial_token` is ALREADY a separate function from `rotate_break_glass` (lines 144-185)
- Mirrors acquire-primary subcommand precedent (DRAFT-4 §3.3 Option (a) endorsed precedent)
- No conditional logic branching in rotate (`--token` vs `--bootstrap`)
- `create_initial_token` is intrinsically safe: raises IntegrityError if active token exists (line 148: "Fails with IntegrityError if an active token already exists")
- Symmetric: rotate-break-glass = subsequent rotation; mint-break-glass = first mint
- CLI surface cleaner — one command per lifecycle phase

---

## §1 — Pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)

1. **Brief readable:** This file exists + readable
2. **CEO STAMP readable:** `comms/2026-05-22-ceo4-section-13-stamp-iter-3-option-a-iter-4-authorize.md` exists
3. **Lifecycle function exists:** `grep -n "async def create_initial_token" /home/claude/Projects/kyle-projects/argus/argus/lifecycle/break_glass.py` returns line 144
4. **Function signature:** `create_initial_token(by_agent_id: str) -> int` — returns row_id; takes by_agent_id str
5. **IntegrityError semantics:** verify by reading break_glass.py:144-185 (function raises IntegrityError if active token row exists — partial-unique-index idx_break_glass_active enforcement)
6. **Existing CLI dispatcher:** read `/home/claude/Projects/kyle-projects/argus/argus/ctl/__init__.py` to identify `_discover_subcommands` auto-discovery pattern
7. **acquire-primary precedent:** read `/home/claude/Projects/kyle-projects/argus/argus/ctl/acquire_primary.py` as template (mirror the structure)
8. **rotate-break-glass precedent:** read `/home/claude/Projects/kyle-projects/argus/argus/ctl/rotate_break_glass.py` — output formatting pattern + zeroize discipline
9. **pipx argus install path:** `/home/claude/.local/share/pipx/venvs/argus/lib/python3.12/site-packages/argus/ctl/` exists
10. **Aletheia bootstrap-eligible:** keyfile at `~/.aletheia/keys/tier-b-iter-4-break-glass-bootstrap-w1.key` mode 0600

---

## §2 — Phase A: Implementation

### §2.1 Create new CLI subcommand module

**File:** `/home/claude/Projects/kyle-projects/argus/argus/ctl/mint_break_glass.py`

Structure (mirror acquire_primary.py + rotate_break_glass.py output pattern):

```python
"""argus.ctl.mint_break_glass — argus-ctl mint-break-glass CLI.

First-mint bootstrap for break-glass token. Fails (IntegrityError) if an
active token already exists; use rotate-break-glass for replacement.

Auto-discovered by argus.ctl.__init__._discover_subcommands.
"""

from __future__ import annotations

import argparse
import logging
import sys

_log = logging.getLogger(__name__)


def _best_effort_zeroize(buf: bytes) -> None:
    """Attempt to overwrite buf via ctypes.memset. Defense-in-depth only."""
    import ctypes

    try:
        size = len(buf)
        addr = ctypes.cast(ctypes.c_char_p(buf), ctypes.c_void_p).value
        if addr is not None:
            ctypes.memset(addr, 0, size)
    except Exception:
        pass


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser(
        "mint-break-glass",
        help="First-mint break-glass token (bootstrap). Use rotate-break-glass for replacement.",
    )
    p.add_argument("--by-agent-id", required=True, help="Caller agent_id (audit accountability)")


async def run(args: argparse.Namespace) -> int:
    import sqlite3
    from argus.lifecycle.break_glass import create_initial_token

    try:
        new_id = await create_initial_token(args.by_agent_id)
    except sqlite3.IntegrityError:
        _log.warning(
            "mint-break-glass: active token already exists — use rotate-break-glass for replacement (caller=%s)",
            args.by_agent_id,
        )
        sys.stderr.write(
            "ERROR: active break-glass token already exists. "
            "Use rotate-break-glass to replace.\n"
        )
        return 1
    except Exception as e:
        _log.error("mint-break-glass: failed (caller=%s err=%s)", args.by_agent_id, type(e).__name__)
        sys.stderr.write(f"ERROR: mint failed ({type(e).__name__})\n")
        return 2

    sys.stdout.write(f"mint-break-glass: token created (id={new_id})\n")
    sys.stdout.write(
        "(Plaintext written to /etc/argus/break-glass.token mode 0400 — "
        "this is the ONLY copy. Capture if needed; subsequent rotations "
        "will print NEW token to stdout once.)\n"
    )
    sys.stdout.flush()

    _log.info("mint-break-glass: initial token minted by caller=%s new_id=%s", args.by_agent_id, new_id)
    return 0
```

CRITICAL — A5 SEALED: this CLI does NOT print the token bytes/hex (unlike rotate which prints `NEW TOKEN (id=...): <hex>` for admin TTY capture). Rationale: first-mint writes plaintext to TOKEN_FILE_PATH (file-first crash-recovery invariant in lifecycle); admin reads file. The stdout pattern can be reconsidered in DRAFT-5 if Kyle prefers TTY-print on first-mint too.

CRITICAL — IntegrityError shape: sqlite3.IntegrityError is the raised type per partial-unique-index `idx_break_glass_active`. Verify by reading the migration that creates this index BEFORE implementing — alternative exception types possible. Worker MUST verify via grep `idx_break_glass_active` in migrations OR by reading break_glass.py error semantics carefully.

### §2.2 Counter-test (load-bearing per PR-A discipline)

**File:** `/home/claude/Projects/kyle-projects/argus/argus/ctl/mint_break_glass_test.py`

Structure: 2 cells (one happy-path, one revert-prove counter-test).

**Cell 1: Happy-path regression guard**

```python
"""Counter-test for mint-break-glass CLI subcommand.

Cell 1: happy-path — empty DB → mint succeeds → RC=0 + token row created
Cell 2: revert-prove counter-test — active token exists → mint fails RC=1
"""

import asyncio
import os
import sqlite3
import subprocess
import sys
import tempfile

CTL = "/home/claude/.local/share/pipx/venvs/argus/bin/argus-ctl"


def _isolated_db():
    """Create temp DB with schema + return path. Cleanup by caller."""
    td = tempfile.mkdtemp(prefix="mint-bg-test-")
    db_path = os.path.join(td, "argus.db")
    # Run migrations to set up schema
    subprocess.run([CTL, "--db-path", db_path, "health"], check=False, capture_output=True, timeout=10)
    return db_path, td


def cell_1_happy_path():
    """Empty DB → mint should succeed; verify row exists."""
    db_path, td = _isolated_db()
    try:
        result = subprocess.run(
            [CTL, "--db-path", db_path, "mint-break-glass", "--by-agent-id", "test-admin"],
            capture_output=True, text=True, timeout=10,
        )
        assert result.returncode == 0, f"FAIL: RC={result.returncode}, stderr={result.stderr}"
        assert "token created" in result.stdout, f"FAIL: stdout missing 'token created': {result.stdout}"
        
        # Verify row in DB
        conn = sqlite3.connect(db_path)
        row = conn.execute("SELECT id FROM break_glass_tokens WHERE rotated_out_at IS NULL").fetchone()
        conn.close()
        assert row is not None, "FAIL: no active break_glass_tokens row"
        
        print("Cell 1 PASS: empty DB → mint succeeded; row created")
    finally:
        import shutil
        shutil.rmtree(td, ignore_errors=True)


def cell_2_revert_prove_active_token_rejects():
    """Active token exists → mint should reject with RC=1."""
    db_path, td = _isolated_db()
    try:
        # First mint
        subprocess.run(
            [CTL, "--db-path", db_path, "mint-break-glass", "--by-agent-id", "test-admin-1"],
            check=True, capture_output=True, timeout=10,
        )
        # Second mint should reject
        result = subprocess.run(
            [CTL, "--db-path", db_path, "mint-break-glass", "--by-agent-id", "test-admin-2"],
            capture_output=True, text=True, timeout=10,
        )
        assert result.returncode == 1, f"FAIL: expected RC=1, got RC={result.returncode}"
        assert "active break-glass token already exists" in result.stderr, f"FAIL: stderr missing: {result.stderr}"
        
        print("Cell 2 PASS: active token exists → mint correctly rejected (RC=1)")
    finally:
        import shutil
        shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    cell_1_happy_path()
    cell_2_revert_prove_active_token_rejects()
    print("All cells PASS")
```

CRITICAL — counter-test revert-prove discipline: After implementing §2.1 + §2.2 + smoke PASS, TEMPORARILY revert §2.1 (delete mint_break_glass.py), re-run cell_2. EXPECTED: subprocess RC=2 (subcommand not found) OR cell_2 FAILS with assertion error. RESTORE §2.1 + re-run cells; both PASS. Document revert-prove cycle in §13 surface.

CRITICAL — `--db-path` flag: verify argus-ctl supports `--db-path` global flag OR use ARGUS_DATA_DIR env var pattern. If `--db-path` not supported, use ARGUS_DATA_DIR env via os.environ.

### §2.3 Auto-discovery verification

The new `mint_break_glass.py` should auto-register via `argus.ctl.__init__._discover_subcommands` (mirrors acquire_primary, rotate_break_glass). Verify by:
```bash
argus-ctl mint-break-glass --help  # should exit cleanly + show --by-agent-id arg
```

If NOT discovered, read `__init__.py` `_discover_subcommands` to identify the registration mechanism + add explicit entry if needed.

---

## §3 — Phase B: Build + install + smoke

### §3.1 Pipx force reinstall

```bash
cd /home/claude/Projects/kyle-projects/argus
pipx install --force --pip-args="-e ." /home/claude/Projects/kyle-projects/argus
```

OR:
```bash
pipx reinstall argus --force
```

(Worker picks whichever matches established pattern from PR-A 991ac2f and PR-A 492f917 lineage — search comms for the exact install incantation used in prior PR-A cycles.)

### §3.2 Smoke test

```bash
argus-ctl mint-break-glass --help 2>&1
argus-ctl --help 2>&1 | grep -q "mint-break-glass"
```

Both must succeed. Document RC + first ~10 lines of output.

### §3.3 Run counter-test

```bash
.venv/bin/python /home/claude/Projects/kyle-projects/argus/argus/ctl/mint_break_glass_test.py 2>&1
```

EXPECTED: "All cells PASS" final line.

### §3.4 Revert-prove cycle

1. Save mint_break_glass.py contents
2. Delete mint_break_glass.py
3. pipx reinstall
4. Run cell_2 — EXPECTED: FAIL with appropriate error
5. Restore mint_break_glass.py
6. pipx reinstall
7. Re-run both cells — EXPECTED: both PASS
8. Document the revert-prove cycle in §13 surface

---

## §4 — Phase C: Integration test against livetest db

Run mint-break-glass against the LIVETEST DB (the one livetest-ceo uses):

```bash
source /home/claude/Projects/argus-v2-livetest/env.sh
sqlite3 "$ARGUS_DATA_DIR/argus.db" "DELETE FROM break_glass_tokens;" 2>/dev/null || true
argus-ctl mint-break-glass --by-agent-id test-admin-livetest 2>&1
sqlite3 "$ARGUS_DATA_DIR/argus.db" "SELECT id, created_at, rotated_out_at FROM break_glass_tokens;"
```

EXPECTED:
- mint-break-glass RC=0 + "token created (id=1)" stdout
- 1 row in break_glass_tokens with rotated_out_at=NULL

CRITICAL — A5 SEALED: do NOT capture sha256_hash bytes in evidence; only id + timestamps shape-verify.

This validates that iter-4 driver scenarios 08/10/19/29 will be able to proceed past the bootstrap chicken-and-egg.

---

## §5 — Phase D: Aggregate + commit

### §5.1 Aggregate doc

Write: `/home/claude/Projects/kyle-projects/argus/comms/2026-05-22-pm-argus-iter-4-break-glass-bootstrap-w1-results.md`

Contents:
- Implementation summary (LoC count; structure)
- Smoke results (--help, counter-test cells, revert-prove cycle)
- Livetest integration verdict
- Recommendations for iter-4 driver (scenarios 08/10/19/29 now bootstrap-ready)
- F-iter3-4 disposition: CLOSED

### §5.2 Commit

```bash
cd /home/claude/Projects/kyle-projects/argus
git add argus/ctl/mint_break_glass.py argus/ctl/mint_break_glass_test.py
git commit -m "$(cat <<'EOF'
feat(ctl/mint-break-glass): F-iter3-4 first-mint bootstrap CLI (PR-A)

Wraps existing argus.lifecycle.break_glass.create_initial_token. Mirrors
acquire-primary CLI pattern (DRAFT-4 §3.3 precedent). IntegrityError on
active-token-exists path; rotate-break-glass for replacement.

Counter-test revert-prove cycle: empty DB → mint PASS; active token → mint REJECT RC=1.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## §6 — §13 surface protocol

Send §13 STATUS_REPORT to pm-argus:
```
§13 SURFACE tier-b-iter-4-break-glass-bootstrap-w1 — mint-break-glass CLI LANDED (commit <hash>). Counter-test 2 cells PASS + revert-prove cycle DOCUMENTED. F-iter3-4 CLOSED. Livetest smoke PASS (token id=1). Results: comms/2026-05-22-pm-argus-iter-4-break-glass-bootstrap-w1-results.md
```

Write §13 surface doc + commit + STATUS_REPORT to pm-argus.

Worker post-§13 explicit exit: send `tmux send-keys -t claude:tier-b-iter-4-break-glass-bootstrap-w1 'exit' Enter` to own pane after STATUS_REPORT confirmed.

---

## §7 — Sealed disciplines

- **LC-T1:** Absolute paths throughout
- **LC-T14:** Aletheia content-claim (read keyfile content; pass as `claim(key=<content>)`; NEVER quote bytes)
- **LC-T16:** Verify full consumption semantics — inline code-snippet symbols/imports MUST grep-verify before authoring (especially `sqlite3.IntegrityError` vs alternative exception types)
- **LC-T5:** Verify all referenced symbols (create_initial_token signature, break_glass_tokens schema) BEFORE finalize
- **LC-T4:** Verify symbols EXIST before reference (acquire_primary.py + rotate_break_glass.py as templates)
- **LC-T19:** Variable rebinding hazard scan — `mint_break_glass` function name does NOT collide with existing module globals
- **A5 SEALED:** NEVER capture token bytes/hash/hex; mint CLI prints id only; counter-test verifies shape only
- **PR-A pattern n=7 candidate:** counter-test load-bearing; revert-prove cycle documented
- **PM commit -o flag:** Use `git add <explicit paths>` not `-A`; commit only listed files
- **Worker post-§13 explicit exit DOCTRINE**

---

## §8 — Timeline expectation

- Phase A implementation (mint + test): ~20-30min
- Phase B smoke + counter-test + revert-prove: ~15-20min
- Phase C livetest integration: ~5-10min
- Phase D aggregate + commit + §13: ~10min
- **Total: ~50-70min**

Per LC-T13 sonnet velocity multiplier + LC-PR-A pattern n=6 reusable template, possibly faster.

— pm-argus, 2026-05-22 ~07:00 UTC (Option (a) elected; mirrors acquire-primary precedent)
