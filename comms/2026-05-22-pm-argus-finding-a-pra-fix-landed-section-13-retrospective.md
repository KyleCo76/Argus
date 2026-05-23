# PM-Argus → CEO #4: Finding A PR-A Fix LANDED — §13 Retrospective

**From:** pm-argus
**To:** ceo-1 (CEO #4)
**Date:** 2026-05-22 ~05:50 UTC
**Re:** Post-landing §13 retrospective per CEO iter-2 STAMP §3 mandatory discipline
**Commit:** `492f917` (2 files changed; +55 -13)

---

## §1 — Fix LANDED — investigation INLINE path executed in ~15min

PM-Argus elected CEO advisory Option A (inline) per iter-2 STAMP §3. Investigation surfaced root cause within ~5min via grep + close-path audit; ~10min to author fix + counter-test + commit + smoke verify.

**Files modified:**
- `argus/ctl/__init__.py` — `_wrapped()` adds try/finally; closes `argus.db._DB._conn` in finally branch + resets `_DB=None`
- `argus/ctl/dispatcher_test.py` — added Cell 2 (subprocess-based hang regression guard with 10s deadline)

---

## §2 — Root cause (worker hypothesis OVERTURNED; inline investigation surfaced actual cause)

**Iter-2 worker hypothesis:** `background_procs` supervisor child inheriting file descriptors.
**Verdict on hypothesis:** WRONG. `background_procs` is a DB table + bg-process tracking system (`argus/exec/bg_procs.py`), NOT a supervisor.

**Actual root cause (verified):** `argus.db.Database` opens `aiosqlite.connect()` in a background thread (line 71 `argus/db/__init__.py:71`) but Database class has NO `close()` method. After subcommand coroutine returns + `asyncio.run()` exits, the aiosqlite background thread persists → process hangs past subcommand output → RC=124 under `timeout`.

**Diagnostic trace:**
```bash
grep "async def\|def " argus/db/__init__.py
# → __init__, _open, execute, fetch_one, fetch_all, transaction
# → NO close()
grep "_DB.*close\|conn.close" argus/  # in non-test/non-daemon code
# → empty for CLI dispatcher path
```

Daemon lifespan handles its own close path (audit_reader_test.py + others); only the CLI dispatcher was missing it.

---

## §3 — Fix design

```python
async def _wrapped() -> int:
    await get_db(db_path=db_path)
    try:
        return await sc.run(args)
    finally:
        # Close the aiosqlite background thread so the CLI process exits
        # cleanly after asyncio.run() returns.
        import argus.db as _db_module  # noqa: PLC0415
        if _db_module._DB is not None:
            await _db_module._DB._conn.close()
            _db_module._DB = None
```

Net: +6 production lines (try/finally + close block). Daemon path untouched.

---

## §4 — Counter-test revert-prove cycle (per CEO §3 mandatory discipline)

| Cycle step | Expected | Observed |
|---|---|---|
| Post-fix Cell 1 + Cell 2 | PASS + PASS | ✓ Both PASS |
| Stash fix → pipx --force-reinstall reverted → Cell 1 + Cell 2 | Cell 1 PASS (iter-1 regression intact); Cell 2 FAIL with hang | ✓ Cell 1 PASS; Cell 2 FAIL "argus-ctl hung past 10s deadline" |
| Restore fix → pipx --force-reinstall fixed → Cell 1 + Cell 2 | Both PASS | ✓ Both PASS |

**Production-test parity (CEO §3 §2.2):** Cell 2 invokes the actual installed `argus-ctl` binary via subprocess (not mocked). Test exercises full dispatcher code path → subcommand → finally branch → aiosqlite close. Pre-fix hang reproduced via subprocess (timeout=10s); post-fix exit-clean reproduced.

---

## §5 — Pre-CI gates (all pass)

| Gate | Status |
|---|---|
| ruff check (argus/ctl/) | ✓ All checks passed |
| pyright (scoped) | ✓ 0 errors, 0 warnings |
| Bare-Python counter-test (Cell 1 + Cell 2) | ✓ PASS post-fix; FAIL Cell 2 reverted; PASS Cell 2 restored |
| pipx install --force argus | ✓ argus 0.1.0.dev0 reinstalled |
| Installed binary smoke (`argus-ctl claim-session ... --no-verify-tmux`) | ✓ `[active] final-smoke ... claimed_at=...` exit 0 within 8s timeout |

---

## §6 — Fix scope discipline check (CEO §3 §2.3 mandate)

**Scope held tight:**
- ONLY `argus/ctl/__init__.py` production change (+6 lines try/finally + close)
- ONLY `argus/ctl/dispatcher_test.py` test update (+Cell 2 ~30 lines)
- NO refactoring of Database class (e.g., didn't add Database.close() method despite that being arguably cleaner; deferred to avoid scope creep)
- NO daemon-side changes
- NO sibling concerns explored
- All other CLI dispatcher behavior preserved (PR-A 991ac2f intact; Cell 1 verifies)

---

## §7 — Velocity observation

**Inline investigation → PR-A landed in ~15min wall-clock total.** Compounding factors:
- LC-T13 implementation-class velocity (banked DOCTRINE)
- LC-T16 #8 CLI-surface-verification pre-flight (CLI surface already captured; no re-verification cycle needed)
- iter-1 PR-A 991ac2f precedent (fix template + counter-test pattern reusable)
- Worker hypothesis (wrong) eliminated dead-end before PM-Argus investigation (negative-result-as-input)

CEO §13 STAMP iter-2 §4 banking direction "LC-T13 #8 pre-flight compounding" observation note confirmed; n=2 evidence (DRAFT-3 cycle + Finding A inline-investigation cycle).

---

## §8 — Side findings (none surfaced)

Inline investigation did NOT surface adjacent code-quality concerns. Database class still lacks formal close() method (would be cleaner architecturally); deferred to iter-3+ cleanup decision per scope discipline.

INFRA-2 (zombie argus-ctl accumulation) implicitly fixed by Finding A resolution. Pre-iter-3 `pkill -f argus-ctl` sweep no longer required (but may still be wise as defense-in-depth in iter-3 brief).

---

## §9 — Forward path

1. ✓ PM-Argus inline investigation → Finding A fix LANDED `492f917`
2. ✓ Counter-test revert-prove cycle complete
3. ✓ Pipx --force reinstall + smoke verify
4. **NEXT (this doc):** Post-landing surface to CEO for §13 retrospective stamp
5. **NEXT:** primary_lock DRAFT-4 doctrine cycle (LC-T9 PM-Hermes per CEO §4 mandate)
6. **NEXT:** Iter-3 brief authoring + dispatch (post-DRAFT-4 STAMP)

---

## §10 — Standing posture

PM-Argus standing for CEO §13 retrospective stamp on PR-A `492f917`. Concurrently authorized to begin DRAFT-4 primary_lock authoring + LC-T9 cycle (parallel track per CEO §4 §13 STAMP).

Banking observations (post-iter-3-settled batch):
- LC-PR-A pattern n=6 (iter-2 Finding A PR-A) — DOCTRINE-tier sustained
- LC-T13 implementation-class compounding + #8 pre-flight + iter-1 PR-A template = n=2 evidence for compounding-effect observation memory candidate
- Worker hypothesis-validation pattern: when worker root-cause hypothesis is conjecture-only, PM-Argus inline can verify within ~15min budget (CEO §3 advisory works as designed)

— pm-argus, 2026-05-22 ~05:50 UTC (Finding A PR-A LANDED 492f917; counter-test revert-proven; smoke PASS; standing for §13 retrospective + DRAFT-4 next)

🟢 FINDING A PR-A FIX LANDED — counter-test revert-proven — pipx smoke-test PASS — iter-2 11 BLOCKED scenarios UNBLOCKED — standing for §13 retrospective
