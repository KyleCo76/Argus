# Tier C Iter-5 Fix-Queue Worker — Pre-Compact State Doc

**Worker:** tier-c-iter-5-fix-queue-w1
**Parent:** pm-argus
**Date:** 2026-05-23
**Ctx at write:** ~54%
**Written per:** CTX-MONITOR directive + LC-T10a (async-wait boundary)

---

## §0 Identity

Aletheia claimed: 45ad852e, scope: pm-argus, permissions: read-write

---

## §1 Pre-flight Results (all PASS)

| Check | Result |
|-------|--------|
| 2.1 .venv imports (sqlite3, argus.ctl._auth) | PASS (argus venv at kyle-projects/argus/.venv) |
| 2.2 iter-4 driver baseline readable | PASS |
| 2.3 ITER-4-SUMMARY.md F-P5 present | PASS |
| 2.4 stale livetest-* key count | PASS (99 confirmed) |
| 2.5 livetest DB + main DB architecture | PASS (main DB intentional; Node.js hardcoded) |
| 2.6 P5 guard in spawn.sh | PASS (lines 192-201) |
| 2.7 teardown no Aletheia revocation | PASS (confirmed gap; fix applied) |

---

## §2 Root Cause Verification

**P9 root cause (confirmed):** livetest-multi-spawn.sh P5 guard queries `~/.aletheia/data/aletheia.db` (intentional — aletheia Node.js server hardcodes this; ALETHEIA_DB_PATH env var is Python-only). Keys are prefixed `livetest-{name}`. The guard is CORRECT; the bug was teardown never revoking keys. 99 stale keys accumulated from iter-1/2/3.

**P10 root cause (confirmed, self-fixed by P9):** kill_rc=1 in iter-4 was because P5 blocked the Aletheia key mint for livetest-sidecar-test-32. Agent never bootstrapped → no hermes-sidecar process → pgrep finds nothing → RC=1. chaos-inject.sh `_cmd_sidecar_sigkill` uses `pgrep -f "hermes-sidecar.*--agent-id[[:space:]]${_AGENT_ID}"`. `.mcp.json` verified: `"command": "hermes-sidecar"` with `"--agent-id", "livetest-sidecar-test-32"`. After P9 fix, agent boots → sidecar starts → kill works.

**P11 root cause (confirmed):** tier-c-27 `trap cleanup EXIT` runs `UPDATE break_glass_tokens SET rotated_out_at=... WHERE rotated_out_at IS NULL`. tier-c-27 runs AFTER tier-c-14 in MANIFEST (row 27 vs row 12). After iter-N: file has iter-N's rotated-to token, DB has that token → revoked by tier-c-27 cleanup. iter-N+1 tier-c-14: env.sh sources file → BGT = iter-N token, TOKEN_COUNT=0 → mint fresh → new bytes written to file → BGT stale → `verify_break_glass_token(BGT)` fails → RC=1 → SKIP.

---

## §3 Fixes Applied

### P9 Fix 3.1 (DONE — SQL cleanup)
```sql
UPDATE keys SET revoked=1 WHERE name LIKE 'livetest-%' AND revoked=0;
-- rowcount: 99 (verified: 0 stale keys remain)
```

### P9 Fix 3.2b (DONE — coordinator teardown)
File: `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py`
- Added `import sqlite3` to imports
- Added `"aletheia_key_revoked": False` to step dict
- Added Step 3b in teardown(): revoke `livetest-{name}` from `~/.aletheia/data/aletheia.db` via `UPDATE keys SET revoked=1 WHERE name=? AND revoked=0`
- Syntax verified: PARSE OK

### P10 Fix
**NO CODE CHANGE REQUIRED.** P10 self-fixed by P9. Investigation documented above.

### P11 Fix (DONE — tier-c-14)
File: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-14-break-glass-rotation-old-token-rejection-run.sh`
- Replaced conditional TOKEN_COUNT check with always-fresh approach:
  1. Revoke existing DB tokens via direct SQL
  2. Mint fresh via `argus-ctl mint-break-glass`
  3. Re-read BGT from file after mint

---

## §4 Outstanding Actions (next steps post-compact)

1. **Revert-prove tier-c-02** (LC-T32 REQUIRED): run `source env.sh && ./scenarios/tier-c/tier-c-02-ceo-spawns-tls-via-pms-run.sh` → expect PASS; document in REVERT-PROVE-P9.md
2. **Commit** (`git commit -o` flag; paths: bin/livetest-multi-coordinator.py + scenarios/tier-c/tier-c-14-* + tier-c-iter-5-fix-queue-w1/REVERT-PROVE-P9.md)
3. **Smoke-PASS forward verification** (tier-c-02, -03, -09, -10, -14, -16, -32 where feasible)
4. **Write fix-queue-results.md**
5. **§13 STATUS_REPORT to pm-argus**
6. **Exit cleanly**

---

## §5 Key Paths

- Coordinator: `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py`
- Spawn script: `/home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh`
- Tear-down: `/home/claude/Projects/argus-v2-livetest/bin/livetest-teardown.sh`
- tier-c-14: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-14-break-glass-rotation-old-token-rejection-run.sh`
- Main Aletheia DB: `~/.aletheia/data/aletheia.db`
- Livetest env: `/home/claude/Projects/argus-v2-livetest/env.sh`
- ARGUS_DATA_DIR: `/home/claude/Projects/argus-v2-livetest/data/argus`
- Livetest daemon PID: 2136162 (alive at write time)

---

## §6 Post-compact Wake Prompt

> Read /home/claude/Projects/kyle-projects/argus/tier-c-iter-5-fix-queue-w1/STAGE-STATE-PRE-COMPACT.md. Claim Aletheia key: read /home/claude/.aletheia/keys/tier-c-iter-5-fix-queue-w1.key then call mcp__aletheia__claim(key=<content>). Resume at §4 outstanding actions: run revert-prove tier-c-02 → REVERT-PROVE-P9.md → commit (-o flag) → fix-queue-results.md → §13 STATUS_REPORT to pm-argus → exit.

---

— tier-c-iter-5-fix-queue-w1, 2026-05-23
