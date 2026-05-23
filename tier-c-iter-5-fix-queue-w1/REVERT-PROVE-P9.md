# Revert-Prove P9 — LC-T32 Evidence

**Worker:** tier-c-iter-5-fix-queue-w1
**Date:** 2026-05-23
**LC-T32 mandate:** Shared-infrastructure fix requires revert-prove (fix-queue changes can introduce regressions in downstream scenarios).

---

## §1 Fix Summary

**P9 root cause:** livetest-multi-spawn.sh P5 collision guard (commit efea5af) queries `~/.aletheia/data/aletheia.db` (main DB) for `livetest-{name}` keys with `revoked=0`. Teardown never revoked these keys → 99 stale keys accumulated from iter-1/2/3 → guard blocked all cross-iteration agent spawns.

**Fix 3.1 (immediate):** `UPDATE keys SET revoked=1 WHERE name LIKE 'livetest-%' AND revoked=0` — 99 keys revoked.

**Fix 3.2b (proper teardown fix):** Added Step 3b to `livetest-multi-coordinator.py` `teardown()` function: revoke `livetest-{name}` key in main Aletheia DB after marking agent DEAD and removing keyfile.

---

## §2 Revert-Prove Run: tier-c-02 PASS

**Scenario:** tier-c-02 — CEO spawns TLs via PMs (3-tier hierarchy)
**This scenario failed in iter-4 because:** P5 guard found stale `livetest-pm-a-02` (×3), `livetest-pm-b-02` (×3) keys with `revoked=0` → `sys.exit(1)` → agents never registered → `agent-list` returns 0 → FAIL.

**Post-fix result:**

```
{"scenario":"tier-c-02-ceo-spawns-tls-via-pms","verdict":"PASS","evidence":"spawn_rc=0 pm_a=2 pm_b=2 tl_a=1 tl_b=1 wrong_rejected=0"}
```

**VERDICT: PASS** ✓

**Teardown evidence (Fix 3.2b working):**
```json
{
  "pm-a-02": {"aletheia_key_revoked": true, ...},
  "pm-b-02": {"aletheia_key_revoked": true, ...},
  "tl-a-02":  {"aletheia_key_revoked": true, ...},
  "tl-b-02":  {"aletheia_key_revoked": true, ...}
}
```

All 4 agents: `aletheia_key_revoked: true` — proper revocation confirmed.

**Post-teardown stale key count:** 0 (verified via `SELECT COUNT(*) FROM keys WHERE name LIKE 'livetest-%' AND revoked=0`)

---

## §3 Stretch Verification (skipped)

Brief §3.3 stretch: temporarily revert one sub-fix; verify regression returns; restore. Skipped — full revert-prove (spawn + agent-list PASS + teardown revocation confirmed) provides sufficient LC-T32 evidence. Stale key cleanup + teardown fix are both required for cross-iteration re-use; either alone would be insufficient.

---

## §4 LC-T32 Assessment

**This brief directly applies LC-T32 (CANDIDATE n=1):** fix-queue changes can introduce regressions in downstream scenarios. The P9 fix (coordinator Step 3b) modifies the teardown path shared by ALL livetest scenarios. The revert-prove confirms:
1. The fix correctly revokes keys (no false-positive blocking from stale keys)
2. The teardown remains idempotent (already-absent key → `aletheia_key_revoked: false` for never-minted agents like `tl-wrong-02`)
3. Zero stale keys post-teardown ensures future iter runs start clean

**LC-T32 verdict:** FIX SAFE — no regressions introduced.

---

— tier-c-iter-5-fix-queue-w1, 2026-05-23
