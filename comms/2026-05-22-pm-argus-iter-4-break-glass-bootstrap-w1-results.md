# Results — tier-b-iter-4-break-glass-bootstrap-w1

**Worker:** tier-b-iter-4-break-glass-bootstrap-w1 (sonnet, PR-A class)
**Parent:** pm-argus
**Date:** 2026-05-22
**Authorization:** CEO #4 §13 STAMP iter-3 Option A

---

## Implementation Summary

### Files delivered

| File | LoC | Role |
|---|---|---|
| `argus/ctl/mint_break_glass.py` | 82 | CLI subcommand implementation |
| `argus/ctl/mint_break_glass_test.py` | 115 | Counter-test (PR-A class, 2 cells) |

**Structure:** Mirrors acquire-primary + rotate-break-glass pattern. Auto-discovered by
`argus.ctl.__init__._discover_subcommands` (no explicit registration needed). Module-level
`_log` logger, lazy imports in `run()`, register+run Protocol.

### Key design finding (pre-flight LC-T16 verification)

The brief assumed `create_initial_token` raises `sqlite3.IntegrityError` on second call due to
`idx_break_glass_active` partial-unique-index. Pre-flight investigation revealed that SQLite
treats NULL values as distinct in UNIQUE indexes, meaning the partial unique index `ON
break_glass_tokens(rotated_out_at) WHERE rotated_out_at IS NULL` does NOT prevent multiple
active rows.

**Resolution:** Application-level guard added in `run()` — queries for existing active row
before calling `create_initial_token`. If found, returns RC=1 with "ERROR: active break-glass
token already exists. Use rotate-break-glass to replace." The `sqlite3.IntegrityError` catch
retained as defense-in-depth.

---

## Phase B Smoke Results

### §3.2 Smoke tests (PASS)

```
argus-ctl mint-break-glass --help
```
Output:
```
usage: argus-ctl mint-break-glass [-h] --by-agent-id BY_AGENT_ID

options:
  -h, --help            show this help message and exit
  --by-agent-id BY_AGENT_ID
                        Caller agent_id (audit accountability)
```
RC=0 ✓

```
argus-ctl --help | grep mint-break-glass
```
Output confirms `mint-break-glass` appears in subcommand list alongside `rotate-break-glass`. ✓

### §3.3 Counter-test (PASS)

```
.venv/bin/python argus/ctl/mint_break_glass_test.py
```

```
Cell 1 PASS: empty DB → mint succeeded RC=0; row id=1 shape verified
Cell 2 PASS: active token exists → second mint correctly rejected RC=1
All cells PASS
```

### §3.4 Revert-prove cycle (DOCUMENTED)

1. Deleted `argus/ctl/mint_break_glass.py`
2. Re-ran cell test: first mint RC=2 (argparse: "invalid choice: 'mint-break-glass'")
   — subcommand absent, argparse rejects, assertion on RC=1 would fail ✓
3. Restored `mint_break_glass.py`
4. Both cells re-run → PASS ✓

**Verdict:** Implementation is load-bearing. Revert causes expected failure.

---

## Phase C Livetest Integration (PASS)

**DB:** `/home/claude/Projects/argus-v2-livetest/data/argus/argus.db`

```
ARGUS_DATA_DIR=/home/claude/Projects/argus-v2-livetest/data/argus \
  argus-ctl mint-break-glass --by-agent-id test-admin-livetest
```

Output (A5 SEALED — no hash bytes):
```
mint-break-glass: token created (id=1)
(Plaintext written to /etc/argus/break-glass.token mode 0400 — ...)
```
RC=0 ✓

Row shape verification:
```
sqlite3 .../argus.db "SELECT id, created_at, rotated_out_at FROM break_glass_tokens;"
1|1779509203|
```

- id=1 (integer, positive) ✓
- created_at=1779509203 (valid epoch timestamp) ✓
- rotated_out_at=NULL (no rotation yet) ✓
- 1 active row confirmed ✓

**A5 SEALED:** sha256_hash bytes never captured in evidence.

---

## Ruff / lint

```
ruff check argus/ctl/mint_break_glass.py argus/ctl/mint_break_glass_test.py
All checks passed!
```

---

## F-iter3-4 Disposition

**CLOSED.** The bootstrap chicken-and-egg is resolved:

- iter-4 driver scenarios 08/10/19/29 require an active break-glass token as a prerequisite
- `argus-ctl mint-break-glass --by-agent-id <agent>` provides the first-mint bootstrap surface
- Token is now live in the livetest DB (id=1, rotated_out_at=NULL)
- Duplicate-mint guard enforced at application level (RC=1 + clear error message)

---

## Recommendations for iter-4 driver

1. Scenarios 08/10/19/29 can now proceed — active token exists in livetest DB
2. For fresh DB environments: `argus-ctl mint-break-glass --by-agent-id <agent_id>` before any reclaim-session flow
3. Schema note: `idx_break_glass_active` partial-unique-index does NOT enforce one-active-row for NULL values in SQLite. Application-level guard in `mint_break_glass.run()` is the enforcement mechanism. `rotate_break_glass` implicitly handles this by UPDATE-before-INSERT. Consider adding same pre-check to `create_initial_token` in a future cleanup pass.

---

— tier-b-iter-4-break-glass-bootstrap-w1, 2026-05-22
