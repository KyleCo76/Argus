# Tier C Iter-1 Fix-Queue Worker Brief — PR-A Class

**Worker name:** `tier-c-iter-1-fix-queue-w1`
**Class:** sonnet 4.6 PR-A worker (PM-Argus-authored brief; PR-A commit authority)
**Parent:** pm-argus
**Date:** 2026-05-23
**Authorization:** CEO #5 §13 STAMP iter-1 + Path A iter-2 authorize (`comms/2026-05-23-ceo5-section-13-stamp-iter-1-iter-2-authorize.md` §4-§5)
**Predecessor:** Tier C iter-1 driver `tier-c-iter-1-driver-w1` Phase D results doc (`tier-c-iter-1-driver-w1/tier-c-iter-1-results.md`)
**Mission:** Fix-queue P1-P4 (4 fixes) clean-land + smoke-PASS revert-prove. Sequential. Iter-2 driver dispatch follows.

---

## §0 — Identity + Aletheia bootstrap (LC-T14 doctrine)

1. **Aletheia bootstrap (FIRST):** Read keyfile content at `~/.aletheia/keys/tier-c-iter-1-fix-queue-w1.key`. Pass file CONTENT (64 hex chars) as `mcp__aletheia__claim(key=<content>)`. NEVER pass file path; NEVER quote key bytes in output (A5 SEALED).
2. **Bootstrap-ack STATUS_REPORT** to pm-argus within 5-10min (Hermes `send_message` recipient=`pm-argus` message_type=STATUS_REPORT; L0 send-keys file-pointer fallback if daemon `send_message` handler stalls per banked `feedback_hermes_send_message_handler_stall`).
3. **Workdir:** `/home/claude/Projects/kyle-projects/argus/tier-c-iter-1-fix-queue-w1/` (cd here for all relative work). Repo root: `/home/claude/Projects/kyle-projects/argus/` (use ABSOLUTE paths throughout per LC-T1).
4. **Identity scope:** entry_scope=pm-argus + agent_id=tier-c-iter-1-fix-queue-w1 (per `feedback_tl_brief_aletheia_scope_wording`).

---

## §1 — Pre-flight (10 checks; fail-fast → STAGE-STATE doc + STOP)

1.1 `.venv/bin/python -c "import argus.ctl.claim_session, argus.claim.manager, argus.db, sqlite3"` (worker dep import gate per `feedback_argus_worker_launch_preflight_imports`)
1.2 `which ruff && which pyright` (PATH tools per `feedback_argus_venv_tooling_path_resolution`)
1.3 `sqlite3 ~/.aletheia/data/aletheia.db "SELECT COUNT(*) FROM keys WHERE revoked=0;"` (verify aletheia.db readable + has non-revoked keys)
1.4 `ls /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt` (P2 target)
1.5 `ls /home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py` (P4 target)
1.6 Grep verify symbols exist (LC-T4 doctrine, inverse polarity vs LC-T19): `grep -n "from argus.claim.manager import ClaimManager" /home/claude/Projects/kyle-projects/argus/argus/ctl/claim_session.py` (expect line 23)
1.7 Grep verify NO existing auth-key infra in argus-ctl (LC-T21 inversion gate): `grep -rn "LIVETEST_ALETHEIA_KEY\|verify_aletheia_key\|scope_key" /home/claude/Projects/kyle-projects/argus/argus/ctl/` (expect empty — fix is GREEN-FIELD)
1.8 `git log --oneline -3` (verify baseline at 8d7bcc4 or descendant)
1.9 `free -h` (memory >15Gi available per CEO budget)
1.10 `tmux capture-pane -t claude:pm-argus -p | tail -5` (PM-Argus pane health)

**Fail-fast on any check failure:** write `tier-c-iter-1-fix-queue-w1/STAGE-STATE-PRE-FLIGHT-FAIL.md` (identity + which check failed + raw command output) + STOP + Hermes ESCALATION to pm-argus.

---

## §2 — P1: F-CRITICAL-1 zero-key auth gap fix [SECURITY GATE (a)]

### §2.1 Scope (NEW shared helper + wire 4 subcommands)

**Create new module:** `/home/claude/Projects/kyle-projects/argus/argus/ctl/_auth.py`

Module surface (target ~30-40 LoC):

```python
"""argus-ctl shared auth-key validation helper.

LC-T21 doctrine (CEO #5 BANK NOW 2026-05-23 §6.2): argus-ctl auth gates
MUST verify scope-key against Aletheia DB existence — syntactic-only
validation is auth-gate bypass per tier-c-51 FINDING.

Opt-in via LIVETEST_ALETHEIA_KEY env var (presence triggers validation;
absence = legacy no-auth path, preserved for existing CLI usage).
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path


_ALETHEIA_DB = Path.home() / ".aletheia" / "data" / "aletheia.db"


class AuthKeyError(PermissionError):
    """Raised when LIVETEST_ALETHEIA_KEY validation fails."""


def verify_aletheia_key_from_env() -> None:
    """Validate LIVETEST_ALETHEIA_KEY env var against aletheia.db keys table.

    Behavior:
        - If LIVETEST_ALETHEIA_KEY env var ABSENT: no-op (preserves legacy
          no-auth-gate path for existing argus-ctl usage).
        - If PRESENT: env value is FILE PATH; read file content (64 hex chars);
          query aletheia.db keys WHERE key_value=? AND revoked=0; if zero
          rows, raise AuthKeyError.

    Returns:
        None on success.

    Raises:
        AuthKeyError: when key validation fails. argus-ctl entry points
            should catch and map to exit code (see error_to_exit_code).

    NB: A5 SEALED — do NOT log/print key bytes/hash/hex. Error messages
        carry shape-only metadata (length, file mode, RC).
    """
    key_path_str = os.environ.get("LIVETEST_ALETHEIA_KEY")
    if not key_path_str:
        return  # legacy path; no auth gate
    key_path = Path(key_path_str)
    if not key_path.exists():
        raise AuthKeyError(f"auth: keyfile missing (path-shape only)")
    key_value = key_path.read_text().strip()
    if len(key_value) != 64:
        raise AuthKeyError(f"auth: keyfile length invalid (got {len(key_value)} chars)")
    with sqlite3.connect(str(_ALETHEIA_DB)) as conn:
        row = conn.execute(
            "SELECT 1 FROM keys WHERE key_value=? AND revoked=0 LIMIT 1",
            (key_value,),
        ).fetchone()
    if not row:
        raise AuthKeyError("auth: key not in aletheia.db or revoked")
```

**Wire into 4 subcommands** (insert verification AS FIRST CALL in `run()` function, AFTER arg parsing AND BEFORE any db/state mutation):

| File | Insertion point | Method |
|---|---|---|
| `argus/ctl/claim_session.py` | `run()` line ~56 (after arg parsing) | `from argus.ctl._auth import verify_aletheia_key_from_env; verify_aletheia_key_from_env()` |
| `argus/ctl/release_session.py` | same shape | same |
| `argus/ctl/rotate_break_glass.py` | same shape | same |
| `argus/ctl/force_release_primary.py` | same shape | same |

**Error mapping:** AuthKeyError caught by existing `except Exception` block → `error_to_exit_code(exc)` returns exit-code. To make this explicit, ADD `AuthKeyError → EXIT_AUTH_DENIED (e.g., 4)` mapping in `argus/claim/cli.py` (find existing exit-code enum + extend):

```python
# argus/claim/cli.py — add to existing exit code constants
EXIT_AUTH_DENIED = 4  # LC-T21: LIVETEST_ALETHEIA_KEY validation failed

# Add to error_to_exit_code():
from argus.ctl._auth import AuthKeyError
def error_to_exit_code(exc: Exception) -> int:
    if isinstance(exc, AuthKeyError):
        return EXIT_AUTH_DENIED
    # ... existing mappings preserved
```

### §2.2 Regression test (tier-c-51)

Re-run `bash /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-51-crosspm-failed-key-bootstrap-rejection-run.sh` POST-fix; expect verdict=PASS (BROKEN_RC≠0; all-zeros key rejected by `verify_aletheia_key_from_env`).

**Acceptance criteria:**
- BROKEN_RC=4 (EXIT_AUTH_DENIED) OR any non-zero
- Verdict file shows `VERDICT=PASS` and `evidence` includes shape-only metadata (NO key bytes)

### §2.3 LC-T21 doctrine compliance check

Worker MUST grep-verify final code does NOT log/print key bytes/hash/hex anywhere in `_auth.py` or call sites. A5 SEALED gate.

---

## §3 — P2: Test ordering fix (per LC-T22 doctrine)

### §3.1 Scope

Re-order `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/MANIFEST.txt` to move daemon-lifecycle chaos scenarios to END of execution sequence.

**Chaos scenarios to relocate (currently in §2.8 mid-manifest at positions 31, 32, 33, 36, 37; also §2.2.6 position 06 which is the cascade trigger):**
- tier-c-06 (§2.2.6 daemon-restart-multi-session-survival) — move to END
- tier-c-31 (§2.8.1 chaos-daemon-sigkill-mid-claim)
- tier-c-32 (§2.8.2 chaos-sidecar-sigkill-mid-heartbeat)
- tier-c-33 (§2.8.3 chaos-state-db-truncate-mid-write)
- tier-c-36 (§2.8.6 chaos-filesystem-readonly-mid-write)
- tier-c-37 (§2.8.7 chaos-daemon-restart-with-active-claims)

### §3.2 Implementation approach

**Preserve script filenames** (tier-c-06-*.sh stays as-is) but UPDATE MANIFEST.txt ORDER such that daemon-lifecycle chaos appears at END.

Suggested new MANIFEST.txt order (operational sequence; script filenames unchanged):
1. tier-c-01 → tier-c-05 (§2.2.1-§2.2.5 core multi-session)
2. tier-c-07 (§2.2.7 key-mint-multi-session)
3. tier-c-08 → tier-c-30 (multi-session + concurrency + non-daemon chaos)
4. tier-c-34 → tier-c-35 (db-lock + tmux-pane sigterm — non-daemon chaos)
5. tier-c-38 → tier-c-52 (chaos-non-daemon + crosspm + plugin)
6. **END (daemon-touching chaos):** tier-c-06 + tier-c-31 + tier-c-32 + tier-c-33 + tier-c-36 + tier-c-37

OR: rename scripts to enforce ordering via filename numeric (more invasive; NOT preferred — keeps git history cleaner).

**Add docstring header to MANIFEST.txt** explaining LC-T22 doctrine + chaos-at-end discipline.

### §3.3 Acceptance criteria
- `bash $LIVETEST_DIR/scenarios/tier-c/run-manifest.sh` (or equivalent driver execution loop) iterates in NEW order
- daemon-touching chaos scenarios run LAST
- Smoke-PASS check: scenarios 01-08 (now without daemon-kill at position 06) PASS without cascade FAILs

---

## §4 — P3: F-CRITICAL-2 break-glass token hex (F-iter4-1 carryover)

### §4.1 Scope
Test-harness side fix. Find `LIVETEST_BREAK_GLASS_TOKEN` population in test scripts; replace raw `$(cat /etc/argus/break-glass.token)` with `$(xxd -p /etc/argus/break-glass.token | tr -d '\n')`.

### §4.2 Locations
- `grep -rn 'LIVETEST_BREAK_GLASS_TOKEN' /home/claude/Projects/argus-v2-livetest/`
- Likely sites: `env.sh`, scenarios 08/10/14/19, mint-break-glass test setup

### §4.3 Reference
Iter-4 §13 elevation `comms/2026-05-23-pm-argus-iter-4-section-13-elevation-to-ceo.md` §3.3 — full fix discovered + documented; this is the LANDING execution.

### §4.4 Acceptance
- Re-run tier-c-14 (break-glass-rotation-old-token-rejection) → expect PASS
- Re-run tier-c-08 (key-continuity-daemon-restart) if reachable post-test-ordering-fix → expect PASS (with daemon-restart)

---

## §5 — P4: cross-pm-api-probe.py setup fix

### §5.1 Scope
Debug Python traceback in `setup` subcommand of `/home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py`. Unblocks 4 SKIPs (tier-c-41-44).

### §5.2 Investigation
1. Run `/home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py setup` and capture traceback
2. Identify missing dependency / import error / config issue
3. Apply minimal fix (likely missing zmq Python pkg OR auth/config gap)

### §5.3 Acceptance
- `cross-pm-api-probe.py setup` exits 0
- `bash $LIVETEST_DIR/scenarios/tier-c/tier-c-41-*.sh` reaches non-SKIP verdict (PASS or FAIL acceptable — just must execute)

---

## §6 — Revert-prove smoke-PASS gate (per `feedback_proxy_assertion_reviewer_side_code_trace_load_bearing`)

After ALL fixes land + commit:

1. **Forward smoke-PASS:**
   - Re-run tier-c-51 (P1 fix): expect verdict=PASS
   - Re-run tier-c-01 through tier-c-08 in NEW manifest order (P2 fix): expect no cascade FAIL
   - Re-run tier-c-14 (P3 fix): expect verdict=PASS
   - Re-run tier-c-41 (P4 fix): expect verdict≠SKIP

2. **Revert-prove (P1 only; security-critical):**
   - Temporarily revert `_auth.py` to no-op stub OR comment out `verify_aletheia_key_from_env()` call in claim_session.py
   - Re-run tier-c-51 with broken key → MUST revert to FINDING/FAIL verdict
   - Restore fix; re-run → PASS
   - Document revert-prove evidence in `tier-c-iter-1-fix-queue-w1/REVERT-PROVE.md`

---

## §7 — PR-A class commit authority

Per CEO §5 + LC-PR-A pattern, worker has DIRECT commit authority for fix-queue artifacts.

**Commit discipline:**
- Use `git commit -o <path>` flag per `feedback_pm_commit_always_use_dash_o_flag` (REQUIRED)
- One commit per priority OR single bundled commit acceptable (worker elects)
- Suggested message template:
  ```
  fix(tier-c/iter-1): fix-queue P1-P4 + LC-T21+LC-T22 land
  
  P1 LC-T21 zero-key auth gap: argus-ctl LIVETEST_ALETHEIA_KEY
  validation gate (opt-in env var; aletheia.db keys verification);
  AuthKeyError → EXIT_AUTH_DENIED=4; wired into claim/release/
  rotate/frp 4 subcommands. tier-c-51 PASS.
  
  P2 LC-T22 chaos-ordering: MANIFEST.txt re-order; daemon-lifecycle
  chaos scenarios to end; cascade FAIL pattern eliminated.
  
  P3 F-iter4-1 carryover: LIVETEST_BREAK_GLASS_TOKEN xxd hex
  encoding. tier-c-14 PASS.
  
  P4 cross-pm-api-probe.py setup fix: <root-cause>. tier-c-41-44
  unblocked.
  
  Revert-prove evidence: tier-c-iter-1-fix-queue-w1/REVERT-PROVE.md
  
  Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
  ```

**Path-restricted commits:** ALWAYS use `git commit -o <paths>` listing only fix-queue artifacts (NEW _auth.py + 4 modified subcommands + MANIFEST.txt + test-harness changes + cross-pm-probe fix + workdir state docs). NEVER bare `git add + commit` (banked anti-pattern; bundles unrelated staged work).

---

## §8 — §13 surface

After ALL fixes commit + revert-prove evidence + forward smoke-PASS:

**Write Phase D-equivalent results doc:** `tier-c-iter-1-fix-queue-w1/fix-queue-results.md` with:
- §0 identity + timestamps
- §1 per-priority verdict (P1 PASS/FAIL, P2 PASS/FAIL, P3 PASS/FAIL, P4 PASS/FAIL)
- §2 commit references (SHA + scope)
- §3 revert-prove evidence summary
- §4 smoke-PASS forward verification results
- §5 banking observation candidates (e.g., LC-Tn pattern observations from fix work)
- §6 §13 ask to PM-Argus

**§13 STATUS_REPORT to pm-argus** (Hermes; L0 fallback): `fix-queue COMPLETE. P1/P2/P3/P4 PASS. Results: tier-c-iter-1-fix-queue-w1/fix-queue-results.md. Commit: <SHA>. Revert-prove confirmed P1 security gate active. Iter-2 driver dispatch ready.`

---

## §9 — Sealed disciplines (carries; do NOT re-derive)

- **A5 SEALED:** NEVER capture/log/print session_key/break-glass-token bytes/hash/hex/Aletheia keyfile bytes. Shape-only metadata (length, file mode, RC).
- **LC-T1:** ABSOLUTE paths throughout.
- **LC-T14:** Aletheia content-claim (read keyfile content + pass as `claim(key=<content>)`; NEVER pass path).
- **LC-T21 (THIS BRIEF):** auth gates DB-validate; do NOT introduce syntactic-only validation anywhere.
- **LC-T22 (THIS BRIEF):** chaos-at-end ordering for any new chaos scenario authoring.
- **LC-T16:** brief pre-flight grep-verify consumer semantics + symbol existence (this brief authoring already did upstream verification; worker re-grep during pre-flight §1.6-1.7).
- **PM commit -o flag ALWAYS** per `feedback_pm_commit_always_use_dash_o_flag`.
- **Send-keys 4-part discipline** per `feedback_send_keys_300_char_discipline` (relevant for any L0 fallback to PM-Argus).
- **PARENT-class explicit-Enter** (worker is itself a Claude TUI; observe own state per `feedback_agent_cannot_self_progress_explicit_enter_required` — worker self-monitoring not parent-monitored, so primarily relevant if worker spawns sub-helpers).
- **Strategy 1:** orchestrate-only does NOT apply to worker; worker exercises direct fix authority per PR-A class.
- **Worker post-§13 exit:** send `exit` send-keys to OWN pane after §13 STATUS_REPORT trace_id confirmed per `feedback_worker_post_section13_lingering_pattern`.

---

## §10 — Timeline + budget

**Estimated scope:** ~80-130 LoC total across:
- P1: ~50-70 LoC (`_auth.py` ~35 + 4 wire-ins ~16 + cli.py exit-code ~5)
- P2: 0 LoC actual (MANIFEST.txt re-order; docstring header ~10)
- P3: ~5 LoC (shell line change)
- P4: ~10-30 LoC (depending on root cause)
- Tests: covered by re-running existing scenario scripts (no new test code)

**Estimated time:** ~2-3hr sonnet 4.6 worker (per `feedback_sonnet_skeleton_brief_3x_faster` velocity multiplier — substantive fix work, not skeleton).

**Phase breakdown:**
- Pre-flight + identity: 5-10min
- P1 implementation: 30-45min
- P2 implementation: 10-15min
- P3 implementation: 5-10min
- P4 implementation + investigation: 15-45min
- Forward smoke-PASS: 10-20min
- Revert-prove: 10-15min
- Commit + §13 surface: 10-15min

**Ctx budget:** target stay <70% via Aletheia bootstrap minimal + read-only investigation + targeted Write/Edit only. State-doc at clean boundary if >70% per `feedback_pre_compact_state_doc_doctrine`.

**Stall threshold:** 30min without commit progress = self-state-doc + Hermes ESCALATION to pm-argus.

---

## §11 — Iter-2 driver dispatch handoff

Post §13 closure, PM-Argus authors iter-2 driver brief (modeled on iter-1 driver brief at `comms/2026-05-23-pm-argus-tier-c-iter-1-driver-worker-brief.md`) and dispatches. Iter-2 driver inherits:
- Re-ordered MANIFEST.txt (from P2)
- LIVETEST_ALETHEIA_KEY auth gate (from P1; iter-2 will USE a valid key)
- cross-pm-probe setup operational (from P4) — §2.9.1-2.9.4 now EXECUTABLE
- F-iter4-1 carryover landed (from P3) — break-glass scenarios now PASS

Iter-2 PASS target: ≥30/38 executable (≥79%); zero CRITICAL findings sustained per CEO §4.

---

— pm-argus, 2026-05-23 ~17:15Z (Tier C iter-1 fix-queue worker brief; PR-A class; P1-P4 ~80-130 LoC ~2-3hr; CEO §13 STAMP gates iter-2 sequential; security gate (a) F-CRITICAL-1 zero-key auth landing)

🟡 FIX-QUEUE BRIEF READY — sonnet 4.6 PR-A class — P1 LC-T21 security gate landing — P2 LC-T22 chaos-ordering — P3 F-iter4-1 carryover — P4 cross-pm-probe unblock — revert-prove gate enforced
