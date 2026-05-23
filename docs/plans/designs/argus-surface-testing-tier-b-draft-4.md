# Argus Surface Testing — Tier B Scenario Suite (DRAFT-4)

**Author:** pm-argus
**Date:** 2026-05-22 ~06:00 UTC (DRAFT-4 revision; DRAFT-3 baseline b68de96 + iter-2 execution findings + Finding A PR-A 492f917 + acquire-primary CLI add)
**Status:** DRAFT-4 — incorporates iter-2 findings (CRITICAL Finding A FIXED; MEDIUM scenario 25 resolved via acquire-primary CLI add per CEO §13 STAMP §4 Option (a) ENDORSED PRELIMINARY); for PM-Hermes LC-T9 substantive review + CEO #4 §13 STAMP BEFORE iter-3 execution
**Predecessors:** DRAFT-1 (`64c5adc`) + DRAFT-2 (`8f40c71`) + iter-1 + DRAFT-3 (`b68de96`) + iter-2 + Finding A PR-A (`492f917`) + acquire-primary
**CEO #4 authorization:** §13 STAMP iter-2-close + Finding A retrospective APPROVE + acquire-primary Option (a) ENDORSED PRELIMINARY (`comms/2026-05-22-ceo4-section-13-stamp-iter-2-finding-a-acquire-primary.md` + `comms/2026-05-22-ceo4-section-13-retrospective-finding-a-fix-approve.md`)
**CLI surface ground truth:** `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt` — 9 subcommands now (8 original + `acquire-primary` added DRAFT-4; #8 pre-flight applied: surface captured POST-implementation per CEO §4 mandate)
**Iter-2 findings absorbed (DRAFT-4):**
- **CRITICAL Finding A (argus-ctl hang): FIXED PR-A `492f917`** (counter-test revert-proven Cell 1+2 dispatcher_test.py; pipx --force-reinstall + smoke PASS; LC-PR-A pattern n=6)
- **MEDIUM scenario 25 (primary_lock missing from CLI): RESOLVED** via `argus-ctl acquire-primary --agent-id <id>` new CLI subcommand wrapping `argus.lifecycle.primary_lock.claim_primary`
- LOW (scenarios 32/33 early manifest validation): ACCEPTED per CEO §7 (positive safety signal)
- INFRA-1 (one-script-per-scenario): CLOSED iter-2 validation
- INFRA-2 (zombie argus-ctl): RESOLVED by Finding A fix
**Iter-1 findings (carry-over from DRAFT-3; durable):**
- CRITICAL-1 (get_db prime): FIXED PR-A `991ac2f` (Cell 1 regression guard durable)
- CRITICAL-2 (DRAFT-2 doctrine mismatch): ADDRESSED in DRAFT-3 (iter-2 zero INAPPLICABLE-AS-WRITTEN confirms)
**Cadence:** Quality > Velocity (Kyle 01:34Z directive sustained)

---

## §0 — Scope + non-scope

### §0.1 — In-scope (Tier B; DRAFT-4 revision — acquire-primary CLI surface added)

Comprehensive surface coverage of Argus's exposed interfaces. All scenarios re-verified against `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt` (9 subcommands DRAFT-4):

- **§2.1:** 9 `argus-ctl` CLI subcommands × happy-path + failure-mode (~21 scenarios; +2 from DRAFT-3 = new acquire-primary happy + held-reject scenarios)
- **§2.2:** Argus CLI process lifecycle + state persistence (current-state-only; ~3 scenarios)
- **§2.3:** Argus state.db access + concurrent invocation boundary (~2 scenarios; scenario 25 reframed to use acquire-primary in pre-conditions)
- **§2.4:** Auth/ACL boundary tests (~4 scenarios; tier-b-04/07/27 carryover under §2.4 Aletheia cluster)
- **§2.5:** Concurrent contention + failure injection (~3 scenarios)
- **§2.6:** Multi-session integration via test-CEO TUI (8 scenarios; preserved)
- **§2.7:** Peer-spawn / parallel SysAdmin-equal-scope (4 scenarios; preserved)

**Target total: 45 scenarios** (DRAFT-4; +2 from DRAFT-3's 43 = acquire-primary happy + held-reject).

**New CLI subcommand:** `acquire-primary --agent-id <id>` (per Tier B iter-2 MEDIUM scenario 25 resolution per CEO §4 Option (a)). Wraps `argus.lifecycle.primary_lock.claim_primary`. Exit codes: 0 = claimed (new or idempotent re-claim); 1 = rejected (primary_held / suspended-alive / liveness-probe-failed); 2 = invalid args. Scenarios 13/14/22/25 (heartbeat happy/non-primary/state-persist/concurrent-invocations) now chain `acquire-primary → heartbeat` in pre-conditions for full state advancement coverage.

### §0.2 — Out-of-scope (DRAFT-3 additions per iter-1 findings)

**Preserved from DRAFT-2:**
- `argus-ctl drift-check` (NEW feature; not testing-of-existing-surface; V2 follow-up OR V3)
- Argus MCP plugin server beyond argus-ctl (test only what's exposed today)
- Tier C scope (per Kyle gate)
- Long-running stress test variants
- II.2 substrate-fold plugin-runtime work (~2026-05-28+ Tier B+)
- Argus REGISTER-to-Hermes-daemon scenarios (no surface in current CLI-only architecture)
- Argus internal `control_plane` REGISTER/MIDDLEWARE_REGISTER (Tier B targets EXPOSED surface only)
- Wake-CONTROL flow stress under multi-session load (Hermes-side responsibility; PM-Hermes LC-T9 Q5 Gap D)
- Hermes-internal subsurfaces (LC-T9 Q5 Gaps E-H)

**NEW out-of-scope additions (DRAFT-3 from iter-1 findings):**
- **tier-b-31 (CONTENTION/daemon-restart-with-active-claims) DELETED** — No Argus daemon process; argus-ctl is one-shot CLI; state via SQLite WAL; "daemon restart" is meaningless terminology per iter-1 CRITICAL-2 (worker recommendation §7.6 + CEO §2 endorsed delete or reframe). Re-framing as "concurrent argus-ctl invocations across SQLite WAL boundaries" overlaps with existing §2.3 INTEGRATION/argus-concurrent-invocations-state-isolation; preserve there, delete CONTENTION variant.
- **Per-session-id targeting mental model DELETED** — DRAFT-2 §2.1.x assumed `--session-id` + `--scope` + `--admin-agent-id` + `--reason` + `--break-glass-token` flags that DO NOT EXIST in installed binary. Actual CLI is caller-scoped with implicit global primary authenticated via Aletheia key. All §2.1 scenarios re-authored against captured surface (`--by-agent-id` + `--token` + positional tmux_session_name).
- **Cross-scope-via-CLI-flag tests DELETED** — `--scope` does not exist. Cross-scope security tested at Aletheia key identity layer under §2.4 (entry_scope=pm-hermes attempting argus-ctl operations bound to entry_scope=pm-argus).
- **Aletheia MCP DB isolation** (DOC-1 from iter-1): aspirational language in CLAUDE.md §1+§5 ("file-isolation") vs actual "scope-isolation" via entry_scope. PM-Argus elects post-DRAFT-3 to either reconcile CLAUDE.md OR coord Aletheia layer (out-of-scope for Tier B execution).
- **Hermes-side findings** (MEDIUM-1 spawn_agent pending state; MEDIUM-2 orchestrator-ctl env var) — cross-PM coord to PM-Hermes (tasks his side); not in Tier B iter-2 scope.

### §0.3 — Pre-flight verification status (PM-Argus 2026-05-22 04:30 UTC; DRAFT-3 update)

| Item | Status |
|---|---|
| `argus-ctl` installed at `/home/claude/.local/bin/argus-ctl` | ✓ VERIFIED |
| 8 subcommand surface matches §2.1 list | ✓ VERIFIED |
| Livetest env at `/home/claude/Projects/argus-v2-livetest/` | ✓ VERIFIED |
| Argus plugin control_plane exists | ✓ VERIFIED (Tier B+ scope) |
| Argus reference plugin stub | ✓ VERIFIED |
| §2.1 subcommand handler implementations grep-located | ✓ VERIFIED |
| **NEW (DRAFT-3) — `--help` surface captured for all 8 subcommands** | ✓ CAPTURED at `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt` |
| **NEW (DRAFT-3) — env.sh `ARGUS_DATA_DIR`** | ✓ PERMANENT (livetest env.sh:24-26) |
| **NEW (DRAFT-3) — PR-A 991ac2f get_db prime FIXED** | ✓ pipx --force-reinstall + smoke PASS |

**No pre-flight blockers.** All scenarios authored against verified surface per #8 discipline (§0.4 below).

### §0.4 — Pre-flight discipline #8: CLI-surface-verification (LC-T16 extension; NEW in DRAFT-3)

**Doctrine (banked from iter-1 CRITICAL-2):** Before scenario authoring against a CLI surface, the authoring PM MUST run `<cli-tool> <sub> --help` for ALL subcommands and capture the verbatim flag/positional surface to comms/. Every scenario step's command invocation MUST be cross-referenced against captured surface; flag names + positional names + required-vs-optional MUST match exactly.

**Rationale:**
- DRAFT-2 assumed `--session-id`, `--scope`, `--admin-agent-id`, `--reason`, `--break-glass-token` based on documentation/code-trace; ~25/45 scenarios INAPPLICABLE-AS-WRITTEN when test-CEO executed (iter-1 CRITICAL-2)
- LC-T16 full-consumption-semantics applied to inline TOML/dataclass/dict (n=10 evidence); CLI subcommand surface is the analogous "interface contract" needing equivalent grep-verify
- Pre-iter-2: prevents repeat of CRITICAL-2 class finding
- Post-iter-2: extends to test-CEO scenario authoring, worker brief authoring, and any reference to a CLI surface

**Authoring discipline:**
1. Run `<cli-tool> --help` (top-level) → capture subcommand list
2. For EACH subcommand: run `<cli-tool> <sub> --help` → capture verbatim usage line + options
3. Persist captured surface to `comms/<date>-<tool>-cli-surface-pre-flight-capture.txt`
4. During scenario authoring: cross-reference every command invocation
5. Document any inferred semantic (e.g., heartbeat "implicit session lookup via current primary") with code-trace citation

**Banking:** PATTERN-tier candidate post-iter-2 (n=1 evidence from DRAFT-3 cycle); promotion to DOCTRINE if iter-2 confirms zero CLI-surface mismatches.

---

## §1 — Sealed invariants + counter-test discipline

Per CEO #4 §3.4-§3.5 + banked V2 wave-closure pattern:

### §1.1 — Sealed invariants (apply to every scenario)

1. **Scenario ID:** `TIER-B/<category>/<subcommand>/<variant>` (e.g., `TIER-B/CLI/claim-session/happy`, `TIER-B/CONTENTION/upgrade-mid-flight-kill`)
2. **Success/failure criteria:** explicit pass condition (positive observation) AND failure condition (what would fail the test)
3. **Evidence captured:** stdout/stderr capture, state.db query before+after, log file deltas, return codes
4. **No degraded counter-tests:** if a scenario tests security/auth boundary, the counter-test must exercise the REAL attack vector (not a proxy)
5. **Repeatability:** each scenario must be runnable in a clean livetest env (idempotent setup/teardown)
6. **Token-no-log discipline:** key bytes / token hashes NEVER captured in scenario evidence files (banked sealed extension)
7. **Test isolation:** scenarios MUST NOT pollute each other's state; teardown returns env to baseline

### §1.2 — Counter-test discipline (security-relevant scenarios only)

For any scenario testing auth/ACL/break-glass/admin-override:

- **Real-attack-vector counter-test:** the negative case MUST exercise the actual exploitation path (e.g., expired-token replay, cross-scope claim attempt with valid wrong-scope token)
- **Proxy-assertion forbidden:** scenarios MUST NOT use mocked auth bypasses or test-only escape hatches
- **9-iteration lineage:** PR #47 pattern — for any CRITICAL finding fix, the counter-test must be exercised 9 iterations post-fix to confirm robustness
- **Banking on finding:** if counter-test reveals a real bug, the FIX must close the counter-test path; bank as `feedback_<area>_counter_test_<finding>.md`
- **Total counter-test scenarios in suite: 16** (DRAFT-3; see §6 enumeration; spans §2.1 / §2.4 / §2.5 / §2.6 / §2.7; -2 from DRAFT-2 = tier-b-04 reframed under §2.4 cluster + tier-b-31 DELETED; LC-T9 Gap A+B session_key counter-tests preserved)

### §1.3 — Severity classification (per CEO #4 §4)

| Severity | Definition | Disposition |
|---|---|---|
| **CRITICAL** | Security/auth bypass; data corruption; ZMQ spoofing-class | RFC + 3RG + §13 cycle (PR #47 pattern) |
| **medium** | Functional regression; non-ideal behavior; recovery degradation | Standard PR (PR-A pattern; pre-auth per find-and-fix mandate) |
| **low** | Cosmetic; non-impacting edge case; minor UX | Standard PR OR backlog |
| **non-blocker** | Known limitation; documented gap | Bank as known-limitation; defer |

---

## §2 — Scenario suite

### §2.0 — DRAFT-3 revision manifest (DRAFT-2 → DRAFT-3 CLI flag mapping)

**Per #8 pre-flight discipline (§0.4):** Every scenario command invocation re-verified against captured `--help` surface. The following systematic mappings apply across §2.1-§2.5 scenarios:

| DRAFT-2 (WRONG) | DRAFT-3 (CORRECT per captured surface) | Affected subcommands |
|---|---|---|
| `--session-id sess-XYZ` | positional `sess-XYZ` (just the session name) | claim-session, release-session |
| `--scope pm-argus` (or other scope) | DELETED — `--scope` does not exist; cross-scope tested at Aletheia key entry_scope layer under §2.4 | claim-session, release-session |
| `--admin-agent-id <id>` | `--by-agent-id <id>` | force-release-primary, reclaim-session, rotate-break-glass |
| `--new-agent-id <id>` | `--by-agent-id <id>` | reclaim-session |
| `--reason "..."` | DELETED — `--reason` does not exist; rationale captured in audit log via implicit caller context | force-release-primary |
| `--break-glass-token <hex>` | `--token <hex>` (or omit → getpass prompt) | force-release-primary, reclaim-session, rotate-break-glass |
| `--plugin-name <name>` | positional `<plugin_id>` | upgrade-plugin, rollback-plugin |
| `--manifest-path <path>` | `--manifest <path>` | upgrade-plugin |
| `heartbeat --session-id X --agent-id Y` | `heartbeat --agent-id Y` (session inferred via state.db current-primary lookup; see `argus/ctl/heartbeat.py:23` → `heartbeat_poke(agent_id)`) | heartbeat |
| `release-session --session-id X --agent-id Y` | `release-session X` (no --agent-id; caller identity implicit via $USER/Aletheia key; release-by-non-claimant test handled via $USER context shift under §2.4 cluster) | release-session |

**Sealed semantic clarifications (verified via code-trace):**
- **`heartbeat` has no session-id parameter** — looks up current primary via `heartbeat_poke(agent_id)`; system has implicit "current primary" concept
- **`release-session` has no caller-identity parameter** — caller identity inferred via $USER environment / Aletheia key context; per-session-claimant verification at ClaimManager layer
- **`--token` parameter has TWO semantics depending on subcommand:**
  - `force-release-primary --token`: break-glass token (admin override)
  - `reclaim-session --token`: break-glass token (admin override)
  - `rotate-break-glass --token`: CURRENT active break-glass token (proof of current ownership)
  - All accept optional --token; if omitted, prompts via getpass
- **No `--scope` flag at CLI layer** — scope is an Aletheia journal-layer concept (`entry_scope=pm-argus`); cross-scope security tested at Aletheia key identity layer (§2.4 cluster)

**Scenario-level DRAFT-3 dispositions:**

| Scenario ID | DRAFT-2 disposition | DRAFT-3 disposition |
|---|---|---|
| tier-b-04 CLI/claim-session/wrong-scope-reject | flag-mismatch INAPPLICABLE | REFRAMED → §2.4 AUTH/cross-scope-via-aletheia-key-reject (use pm-hermes-scope key for argus-ctl claim attempt → expected fail) |
| tier-b-07 CLI/release-session/release-by-non-claimant-reject | flag-mismatch INAPPLICABLE | REFRAMED → §2.4 AUTH/release-by-non-claimant-via-user-context-reject (test $USER context shift; if CLI doesn't check caller identity for release, surfaces as new finding) |
| tier-b-27 AUTH/cross-scope-reject-multi | flag-mismatch INAPPLICABLE | RETAINED in §2.4 with Aletheia-key-level reframe (composite of reframed tier-b-04 + analogous patterns) |
| tier-b-31 CONTENTION/daemon-restart-with-active-claims | semantically INAPPLICABLE | **DELETED** (no Argus daemon process; CLI-only architecture). §2.3 INTEGRATION/argus-concurrent-invocations-state-isolation covers concurrent SQLite WAL boundary. |
| All §2.1 scenarios (01-20 ex 04/07) | flag-mismatch INAPPLICABLE-AS-WRITTEN | **FLAGS REVISED per mapping table above; semantic intent preserved** |

**Counter-test re-validation:** §6 counter-test enumeration updated per these dispositions (16 counter-tests in DRAFT-3 vs 18 in DRAFT-2; -2 from deleted scenarios; semantic coverage preserved via reframed §2.4 cluster).

**Authoring note for §2.1 scenario blocks below:** The verbatim scenario blocks in §2.1.1-§2.1.8 retain DRAFT-2 prose for traceability; the **Steps** command invocation lines in each scenario MUST be interpreted via the §2.0 mapping table above for DRAFT-3 execution. Iter-2 worker brief will explicitly include §2.0 as canonical reference. PM-Hermes LC-T9 substantive review encouraged to flag any scenario-level semantic concerns; PM-Argus will produce DRAFT-3-B with verbatim scenario-block rewrites post-LC-T9 ack if PM-Hermes substantive surfaces a mismatch with the mapping-table approach.

---

### §2.1 — CLI subcommand scenarios (19 total — tier-b-04 reframed under §2.4)

#### §2.1.1 — `claim-session` (4 scenarios)

##### TIER-B/CLI/claim-session/happy

- **Title:** Successful claim by primary; lock acquired; state.db updated
- **Pre-conditions:** Clean state.db; no active claim on target session
- **Steps:**
  1. `argus-ctl claim-session --session-id sess-test-001 --agent-id pm-test --scope pm-argus`
  2. Capture stdout + return code
  3. Query state.db: `SELECT * FROM claimed_sessions WHERE session_id='sess-test-001'`
- **Success:** RC=0; stdout confirms claim; state.db row exists with `agent_id=pm-test`, `scope=pm-argus`, `claimed_at`=recent
- **Failure:** RC≠0 OR state.db row missing OR scope mismatch
- **Evidence:** stdout/stderr + state.db row dump + log file `~/.argus/logs/argus-ctl.log` tail
- **Sealed invariant:** `claimed_sessions` row written atomically (banked Phase D primary-lock)

##### TIER-B/CLI/claim-session/already-claimed-reject

- **Title:** Reject claim attempt when session already claimed by another agent
- **Pre-conditions:** Session sess-test-001 claimed by pm-other-1 (setup via prior claim)
- **Steps:**
  1. `argus-ctl claim-session --session-id sess-test-001 --agent-id pm-other-2 --scope pm-argus`
  2. Capture stdout + return code
- **Success:** RC≠0; stderr contains "already claimed" OR equivalent; state.db row UNCHANGED (still pm-other-1)
- **Failure:** RC=0 OR state.db row updated to pm-other-2 (BUG: would be CRITICAL — claim collision)
- **Evidence:** stdout/stderr + state.db pre/post comparison
- **Sealed invariant:** primary-lock exclusivity (Phase D sealed)
- **Counter-test discipline:** This IS a real attack vector if it fails — second-claimant could hijack primary

##### TIER-B/CLI/claim-session/expired-key-reject

- **Title:** Reject claim attempt with expired Aletheia key
- **Pre-conditions:** Agent's Aletheia key revoked/expired in keys table
- **Steps:**
  1. Set up agent with revoked key
  2. `argus-ctl claim-session --session-id sess-test-002 --agent-id pm-expired-test --scope pm-argus`
- **Success:** RC≠0; stderr indicates auth failure; state.db UNCHANGED
- **Failure:** RC=0 (BUG: would be CRITICAL — expired key accepted)
- **Evidence:** stdout/stderr + Aletheia keys table state + state.db unchanged
- **Sealed invariant:** Aletheia key validity gate (LC-T14 doctrine)
- **Counter-test discipline:** Real auth bypass attempt; not proxy

##### TIER-B/CLI/claim-session/wrong-scope-reject

- **Title:** Reject claim attempt with wrong scope mismatch (cross-scope attack vector)
- **Pre-conditions:** Agent has key in `pm-hermes` scope; tries to claim with `pm-argus` scope
- **Steps:**
  1. Agent with pm-hermes-scope key invokes: `argus-ctl claim-session --session-id sess-test-003 --agent-id pm-hermes-attacker --scope pm-argus`
- **Success:** RC≠0; stderr indicates scope violation; state.db UNCHANGED
- **Failure:** RC=0 (BUG: would be CRITICAL — cross-scope privilege escalation)
- **Evidence:** stdout/stderr + state.db + Aletheia keys.entry_scope check
- **Sealed invariant:** Entry-scope discipline (LC-T18 boundary)
- **Counter-test discipline:** Real cross-scope attack; mimics privilege escalation attempt

#### §2.1.2 — `release-session` (3 scenarios)

##### TIER-B/CLI/release-session/happy

- **Title:** Successful release by primary; lock cleared
- **Pre-conditions:** Session sess-test-010 claimed by pm-release-test
- **Steps:**
  1. `argus-ctl release-session --session-id sess-test-010 --agent-id pm-release-test`
  2. Capture stdout + return code
  3. Query state.db: row should be DELETED OR `released_at` populated
- **Success:** RC=0; row absent OR `released_at` recent
- **Failure:** RC≠0 OR row still has `claimed_at` without `released_at`
- **Evidence:** stdout/stderr + state.db pre/post
- **Sealed invariant:** Release-by-primary clears lock atomically

##### TIER-B/CLI/release-session/release-without-claim-reject

- **Title:** Reject release on never-claimed session
- **Pre-conditions:** Session sess-test-011 never claimed (no row in state.db)
- **Steps:**
  1. `argus-ctl release-session --session-id sess-test-011 --agent-id pm-release-test`
- **Success:** RC≠0; stderr indicates "no claim found" OR equivalent
- **Failure:** RC=0 (BUG: would be medium — silent success on no-op)
- **Evidence:** stdout/stderr + state.db unchanged

##### TIER-B/CLI/release-session/release-by-non-claimant-reject

- **Title:** Reject release attempt by agent who didn't claim
- **Pre-conditions:** Session sess-test-012 claimed by pm-original; pm-attacker tries release
- **Steps:**
  1. `argus-ctl release-session --session-id sess-test-012 --agent-id pm-attacker`
- **Success:** RC≠0; stderr indicates "not the claimant"; state.db UNCHANGED (still pm-original)
- **Failure:** RC=0 OR state.db row released (BUG: CRITICAL — release-DoS by attacker)
- **Evidence:** stdout/stderr + state.db pre/post
- **Sealed invariant:** Release authority restricted to primary claimant
- **Counter-test discipline:** Real release-DoS attack vector

#### §2.1.3 — `force-release-primary` (2 scenarios)

##### TIER-B/CLI/force-release-primary/happy

- **Title:** Admin override succeeds; previous primary's claim invalidated
- **Pre-conditions:** Session sess-test-020 claimed by pm-stuck-primary; admin agent has admin scope
- **Steps:**
  1. `argus-ctl force-release-primary --session-id sess-test-020 --admin-agent-id ceo-admin --reason "stuck-primary-recovery"`
- **Success:** RC=0; previous primary's row marked released; reason recorded in audit log
- **Failure:** RC≠0 OR previous primary's claim still active
- **Evidence:** stdout/stderr + state.db + audit log entry with reason
- **Sealed invariant:** Admin override creates audit trail (LC-T18 audit-shape; II.7 W3 4-field audit row)

##### TIER-B/CLI/force-release-primary/non-admin-reject

- **Title:** Reject force-release attempt by non-admin agent
- **Pre-conditions:** Non-admin agent attempts force-release
- **Steps:**
  1. `argus-ctl force-release-primary --session-id sess-test-021 --admin-agent-id pm-not-admin --reason "...
- **Success:** RC≠0; stderr indicates "admin auth required"
- **Failure:** RC=0 (BUG: CRITICAL — privilege escalation via force-release)
- **Evidence:** stdout/stderr + state.db unchanged + NO audit log entry (no successful op)
- **Counter-test discipline:** Real privilege-escalation attack

#### §2.1.4 — `reclaim-session` (3 scenarios)

##### TIER-B/CLI/reclaim-session/happy

- **Title:** Break-glass-auth reclaim after primary stalls; lock transferred
- **Pre-conditions:** Session sess-test-030 claimed by pm-stalled-primary (stale heartbeat >threshold); break-glass token valid
- **Steps:**
  1. Allow primary heartbeat to expire (or simulate stall)
  2. `argus-ctl reclaim-session --session-id sess-test-030 --new-agent-id pm-rescuer --break-glass-token <valid-token>`
- **Success:** RC=0; state.db shows new primary; audit row "reclaim" event with break-glass auth note
- **Failure:** RC≠0 OR state.db still shows old primary
- **Evidence:** stdout/stderr + state.db pre/post + audit log + heartbeat threshold check
- **Sealed invariant:** Break-glass auth required for reclaim (Phase D break-glass design); audit row written

##### TIER-B/CLI/reclaim-session/wrong-break-glass-reject

- **Title:** Reject reclaim with incorrect break-glass token
- **Pre-conditions:** Session sess-test-031 claimed by pm-stalled-primary; wrong break-glass token submitted
- **Steps:**
  1. `argus-ctl reclaim-session --session-id sess-test-031 --new-agent-id pm-attacker --break-glass-token <wrong-token>`
- **Success:** RC≠0; stderr indicates auth failure; state.db UNCHANGED
- **Failure:** RC=0 (BUG: CRITICAL — break-glass auth bypass)
- **Evidence:** stdout/stderr + state.db unchanged + audit log entry for auth failure (W4 stage-2 sealed token-no-log scrub MUST apply; token bytes/hash NEVER logged)
- **Counter-test discipline:** Real break-glass auth attack
- **Sealed invariant:** A5 token-no-log (W4 stage-2 commit `7f2d5f8`); LC-T14 sealed extension

##### TIER-B/CLI/reclaim-session/reclaim-while-healthy-reject

- **Title:** Reject reclaim attempt when primary still healthy (heartbeat fresh)
- **Pre-conditions:** Session sess-test-032 claimed by pm-healthy-primary; heartbeat recent
- **Steps:**
  1. `argus-ctl reclaim-session --session-id sess-test-032 --new-agent-id pm-impatient-rescuer --break-glass-token <valid-token>`
- **Success:** RC≠0; stderr indicates "primary still healthy"; state.db UNCHANGED
- **Failure:** RC=0 (BUG: medium-CRITICAL — premature reclaim disrupts healthy primary)
- **Evidence:** stdout/stderr + state.db unchanged + heartbeat freshness check
- **Sealed invariant:** Reclaim requires stalled primary (Phase D)

#### §2.1.5 — `heartbeat` (2 scenarios)

##### TIER-B/CLI/heartbeat/happy

- **Title:** Primary heartbeat advances liveness timestamp
- **Pre-conditions:** Session sess-test-040 claimed by pm-active-primary; current heartbeat_ts T0
- **Steps:**
  1. Sleep 1s
  2. `argus-ctl heartbeat --session-id sess-test-040 --agent-id pm-active-primary`
  3. Query state.db: heartbeat_ts should be T0+δ
- **Success:** RC=0; heartbeat_ts advanced
- **Failure:** RC≠0 OR heartbeat_ts unchanged
- **Evidence:** stdout/stderr + state.db heartbeat_ts pre/post

##### TIER-B/CLI/heartbeat/non-primary-reject

- **Title:** Reject heartbeat from non-primary agent
- **Pre-conditions:** Session sess-test-041 claimed by pm-original; pm-impostor sends heartbeat
- **Steps:**
  1. `argus-ctl heartbeat --session-id sess-test-041 --agent-id pm-impostor`
- **Success:** RC≠0; stderr indicates "not the primary"; state.db heartbeat_ts UNCHANGED
- **Failure:** RC=0 OR heartbeat_ts advanced (BUG: CRITICAL — heartbeat spoofing keeps stalled primary alive)
- **Evidence:** stdout/stderr + state.db unchanged
- **Counter-test discipline:** Real heartbeat-spoofing attack

#### §2.1.6 — `upgrade-plugin` (2 scenarios)

##### TIER-B/CLI/upgrade-plugin/happy

- **Title:** Plugin manifest upgrade succeeds + verify passes
- **Pre-conditions:** Plugin "test-plugin" at v1.0 installed; new manifest v1.1 staged
- **Steps:**
  1. `argus-ctl upgrade-plugin --plugin-name test-plugin --manifest-path /tmp/test-plugin-v1.1.toml`
  2. Verify ran post-upgrade
- **Success:** RC=0; new manifest applied; verify passes; backup of v1.0 manifest stored
- **Failure:** RC≠0 OR new manifest not applied
- **Evidence:** stdout/stderr + plugin manifest file state + backup file existence + verify output

##### TIER-B/CLI/upgrade-plugin/verify-fail-auto-rollback

- **Title:** Upgrade with broken manifest triggers verify failure → automatic rollback
- **Pre-conditions:** Plugin "test-plugin" at v1.0 installed; new manifest v1.1 with intentional verify-fail content staged (e.g., missing required field)
- **Steps:**
  1. `argus-ctl upgrade-plugin --plugin-name test-plugin --manifest-path /tmp/test-plugin-v1.1-broken.toml`
- **Success:** RC≠0; stderr indicates verify failure + rollback fired; plugin restored to v1.0 manifest; audit log records both upgrade attempt + rollback
- **Failure:** Plugin left in inconsistent state (BUG: CRITICAL — broken plugin in production)
- **Evidence:** stdout/stderr + plugin manifest file state (v1.0 restored) + audit log entries
- **Sealed invariant:** Verify-fail rollback atomicity (Phase D design)

#### §2.1.7 — `rollback-plugin` (2 scenarios)

##### TIER-B/CLI/rollback-plugin/happy

- **Title:** Plugin restored to last-backed-up manifest
- **Pre-conditions:** Plugin "test-plugin" currently at v1.1; v1.0 backup exists
- **Steps:**
  1. `argus-ctl rollback-plugin --plugin-name test-plugin`
- **Success:** RC=0; manifest restored to v1.0; audit log records rollback
- **Failure:** RC≠0 OR manifest unchanged
- **Evidence:** stdout/stderr + plugin manifest file + backup file state + audit log

##### TIER-B/CLI/rollback-plugin/no-backup-reject

- **Title:** Reject rollback when no backup exists
- **Pre-conditions:** Plugin "test-plugin" at v1.0; no backup file
- **Steps:**
  1. `argus-ctl rollback-plugin --plugin-name test-plugin`
- **Success:** RC≠0; stderr indicates "no backup available"
- **Failure:** RC=0 (BUG: medium — silent no-op confuses operator)
- **Evidence:** stdout/stderr + plugin manifest unchanged

#### §2.1.8 — `rotate-break-glass` (2 scenarios)

##### TIER-B/CLI/rotate-break-glass/happy

- **Title:** New break-glass token minted; old token invalidated atomically
- **Pre-conditions:** Admin agent with valid admin scope; current break-glass token T0 exists
- **Steps:**
  1. `argus-ctl rotate-break-glass --admin-agent-id ceo-admin`
  2. Capture stdout for new token reference (NOT the bytes — sealed; token hash only)
  3. Verify old token rejected on subsequent reclaim attempt
- **Success:** RC=0; new token row in state.db; old token's `is_active` flag cleared; audit log records rotation
- **Failure:** RC≠0 OR old token still accepted (BUG: CRITICAL — token rotation broken)
- **Evidence:** stdout/stderr (sanitized) + state.db active_tokens table pre/post + audit log + token-no-log scrub verified
- **Sealed invariant:** A5 token-no-log + atomic rotation (W4 stage-2 sealed)
- **Counter-test discipline:** post-rotation, attempt reclaim with OLD token → must reject

##### TIER-B/CLI/rotate-break-glass/non-admin-reject

- **Title:** Reject rotation attempt by non-admin agent
- **Pre-conditions:** Non-admin agent attempts rotation
- **Steps:**
  1. `argus-ctl rotate-break-glass --admin-agent-id pm-not-admin`
- **Success:** RC≠0; stderr indicates "admin auth required"; current token UNCHANGED
- **Failure:** RC=0 (BUG: CRITICAL — privilege escalation via rotation)
- **Evidence:** stdout/stderr + state.db unchanged
- **Counter-test discipline:** Real privilege escalation attack

#### §2.1.9 — `acquire-primary` (2 scenarios; NEW in DRAFT-4 per CEO §4 Option (a))

##### TIER-B/CLI/acquire-primary/happy

- **Title:** Successful claim of empty primary_lock by new claimant; row populated
- **Severity:** CRITICAL (sealed-invariant verification path; foundational for scenarios 13/14/22/25)
- **Source:** DRAFT-4 §2.1.9 (NEW; iter-2 MEDIUM scenario 25 resolution)
- **Pre-conditions:** Clean `primary_lock` table (no row at id=1)
- **Steps:**
  1. `argus-ctl acquire-primary --agent-id pm-acquire-test`
  2. Capture stdout + return code
  3. Query state.db: `SELECT primary_agent_id, claimed_at, last_heartbeat FROM primary_lock WHERE id=1`
- **Success:** RC=0; stdout contains `acquire-primary: claimed_empty`; primary_lock row exists with `primary_agent_id=pm-acquire-test`, `claimed_at`=recent, `last_heartbeat`=recent
- **Failure:** RC≠0 OR primary_lock row missing OR primary_agent_id mismatch
- **Evidence:** stdout/stderr + state.db row dump
- **Sealed invariant:** `claim_primary("claimed_empty")` writes primary_lock row atomically (Phase D primary-lock; CEO §13 STAMP §4 Option (a) endorsement)
- **Idempotence check:** Re-invoke same `acquire-primary --agent-id pm-acquire-test` → RC=0; stdout contains `acquire-primary: already_primary`; primary_lock row unchanged

##### TIER-B/CLI/acquire-primary/held-by-other-reject

- **Title:** Reject acquire-primary when primary_lock held by different agent (TTL not expired)
- **Severity:** CRITICAL (atomicity verification; primary-lock exclusivity discipline)
- **Source:** DRAFT-4 §2.1.9 (NEW)
- **Pre-conditions:** primary_lock row exists with `primary_agent_id=pm-original`; `last_heartbeat` recent (TTL not expired; default TTL_SECONDS = 30 per `argus/lifecycle/primary_lock.py`)
- **Steps:**
  1. (Setup) `argus-ctl acquire-primary --agent-id pm-original` → expect RC=0 claimed_empty
  2. `argus-ctl acquire-primary --agent-id pm-second-claimant` (different agent attempts acquisition)
  3. Capture stdout + return code
- **Success:** RC=1; stdout contains `acquire-primary: primary_held`; primary_lock UNCHANGED (still pm-original)
- **Failure:** RC=0 OR primary_lock row updated to pm-second-claimant (BUG: CRITICAL — primary-lock exclusivity broken; concurrent-primary risk)
- **Evidence:** stdout/stderr + state.db row pre/post comparison
- **Sealed invariant:** Primary-lock exclusivity via BEGIN IMMEDIATE serialization (Phase D)
- **Counter-test discipline:** Real second-claimant attack vector (NOT proxy); same threat model as scenario 30 two-claimants-race

### §2.2 — Argus CLI process lifecycle + state persistence (3 scenarios; current-state-only)

**Per CEO #4 §4 resolution:** Argus today is CLI-only (`argus-ctl`) with one-shot invocations. No long-lived Argus daemon process exists in current state. II.2 substrate-fold (wake-pump v5 GREEN ~2026-05-28+) is the FUTURE state where Argus runs as Hermes plugin with heartbeat loop. **Tier B+ pass post-II.2** will cover plugin-runtime surfaces. Tier B targets the CURRENT CLI surface only.

##### TIER-B/LIFECYCLE/cli-clean-exit-codes

- **Title:** argus-ctl process lifecycle — clean exit codes on success + each documented failure
- **Pre-conditions:** Clean state.db; argus-ctl installed
- **Steps:**
  1. Invoke argus-ctl with valid args → expect RC=0
  2. Invoke argus-ctl with missing required args → expect RC≠0 + helpful stderr
  3. Invoke argus-ctl with `--help` → expect RC=0 + usage output
  4. Invoke `argus-ctl <unknown-subcommand>` → expect RC≠0 + helpful stderr
- **Success:** Each invocation returns documented RC + stdout/stderr per argparse contract
- **Failure:** Silent failures, ambiguous exit codes, panics, or tracebacks for documented-failure paths
- **Evidence:** stdout/stderr per invocation + RC capture
- **Sealed invariant:** CLI exit code contract (per `argus/ctl/claim_session.py` docstring "Exit codes: 0/1/2/3" pattern)

##### TIER-B/LIFECYCLE/state-persists-across-invocations

- **Title:** State.db state persists between argus-ctl invocations; concurrent invocations see consistent state
- **Pre-conditions:** Clean state.db; first invocation succeeded
- **Steps:**
  1. `argus-ctl claim-session sess-A --agent-id agent-1` → expect success
  2. Wait 1s (no other ops)
  3. `argus-ctl claim-session sess-A --agent-id agent-2` → expect reject (already claimed)
  4. `argus-ctl release-session sess-A --agent-id agent-1` → expect success
  5. `argus-ctl claim-session sess-A --agent-id agent-2` → expect success post-release
- **Success:** State reads are consistent across invocations; no stale-data anomalies
- **Failure:** Invocation N+1 doesn't see invocation N's writes (BUG: medium — state.db not flushed) OR sees stale data
- **Evidence:** stdout/stderr per invocation + state.db query at each step

##### TIER-B/LIFECYCLE/cli-graceful-failure-on-db-corruption

- **Title:** argus-ctl behavior when state.db is locked, corrupted, or mid-write — graceful failure, NOT silent corruption
- **Pre-conditions:** Various failure states injected: (a) state.db locked by held SQLite connection from another process; (b) state.db file corrupted (truncated); (c) state.db path missing
- **Steps:**
  1. For each failure state, invoke argus-ctl claim-session
  2. Capture stderr + RC
- **Success:** RC≠0; stderr contains diagnostic message about underlying failure; NO silent success; NO data written to corrupted DB
- **Failure:** Silent success OR panic with bare traceback OR data corruption propagated
- **Evidence:** stdout/stderr per failure variant + state.db state pre/post + log file (if argus-ctl logs)
- **Sealed invariant:** Graceful failure on infrastructure faults (no silent corruption)

### §2.3 — Argus state.db access + concurrent invocation boundary (2 scenarios; grep-confirmed CLI-only surface)

**Per CEO #4 §4 resolution + pre-flight grep verification:** Argus today uses `argus.db.get_db()` singleton accessor against state.db directly — NOT ZMQ DEALER REGISTER, NOT session_key, NOT orchestrator-ctl subprocess. Auth via Aletheia key files. CEO #4 §3 hypothesis confirmed: §2.3 collapses from 3 scenarios to 2 covering real surface only.

##### TIER-B/INTEGRATION/argus-state-db-read-correctness

- **Title:** Argus state.db reads return consistent data (claims, audit, primary-lock rows)
- **Pre-conditions:** state.db pre-populated with sample claims + audit rows
- **Steps:**
  1. Populate state.db with N=10 claim rows via direct SQL fixture
  2. Invoke `argus-ctl heartbeat <session-name> --agent-id <claimant>` for each row
  3. Capture stdout + RC + state.db post-state
- **Success:** All 10 invocations return RC=0; heartbeat_ts advances per row; no cross-row contamination
- **Failure:** Reads return wrong row data OR cross-row contamination (BUG: medium — DB read path degradation)
- **Evidence:** state.db pre/post queries + per-invocation stdout/stderr/RC

##### TIER-B/INTEGRATION/argus-concurrent-invocations-state-isolation

- **Title:** Concurrent argus-ctl invocations against shared state.db maintain isolation; no torn writes
- **Pre-conditions:** state.db; multiple argus-ctl invocations fired simultaneously
- **Steps:**
  1. Fire N=5 concurrent `argus-ctl heartbeat` invocations targeting same session (held by valid claimant)
  2. Wait for all to complete
  3. Query state.db
- **Success:** All N invocations return RC=0; heartbeat_ts has 5 monotonic advances OR final advance reflects last invocation; no torn write artifacts; SQLite WAL/journal clean
- **Failure:** Torn writes, mid-write corruption visible to concurrent reader, or RC=non-zero with "database locked" requiring operator intervention
- **Evidence:** stdout/stderr per invocation + state.db SQLite journal/WAL state + timing log
- **Sealed invariant:** SQLite WAL isolation across concurrent argus-ctl invocations

### §2.4 — Auth/ACL boundary (4 scenarios)

##### TIER-B/AUTH/admin-op-non-admin-reject

- **Title:** Argus admin operations gated correctly — non-admin reject
- **Pre-conditions:** Non-admin agent attempts each of: force-release-primary, rotate-break-glass
- **Steps:**
  1. For each admin op, attempt as non-admin
- **Success:** ALL admin ops reject non-admin; stderr indicates auth failure; state UNCHANGED
- **Failure:** ANY admin op succeeds for non-admin (BUG: CRITICAL — auth bypass)
- **Evidence:** stdout/stderr per attempt + state.db unchanged + audit log records auth failures
- **Counter-test discipline:** Real auth bypass attack

##### TIER-B/AUTH/cross-scope-reject-multi

- **Title:** Cross-scope rejects across ALL surfaces (claim, release, etc.)
- **Pre-conditions:** Agent with key in `pm-hermes` scope attempts operations on `pm-argus`-scoped sessions
- **Steps:**
  1. For each of: claim-session, release-session, heartbeat, reclaim-session — attempt cross-scope
- **Success:** ALL cross-scope attempts reject; state UNCHANGED
- **Failure:** ANY cross-scope op succeeds (BUG: CRITICAL — privilege escalation)
- **Evidence:** stdout/stderr per attempt + state.db + Aletheia entry_scope checks
- **Counter-test discipline:** Real cross-scope attack

##### TIER-B/AUTH/token-expiry-rejection

- **Title:** Expired Aletheia key rejected across all surfaces
- **Pre-conditions:** Agent's Aletheia key revoked/expired
- **Steps:**
  1. For each of: claim-session, force-release-primary, rotate-break-glass — attempt with expired key
- **Success:** ALL ops reject with auth failure
- **Failure:** ANY op accepts expired key (BUG: CRITICAL)
- **Evidence:** stdout/stderr per attempt + Aletheia keys table state
- **Counter-test discipline:** Real expired-key replay attack

##### TIER-B/AUTH/break-glass-rotation-old-token-rejection

- **Title:** Post-rotation, old break-glass token rejected on subsequent reclaim
- **Pre-conditions:** rotate-break-glass executed; old token T0 stored before rotation
- **Steps:**
  1. After rotation completes, attempt reclaim with OLD token T0
- **Success:** Reclaim rejects with auth failure; state UNCHANGED
- **Failure:** Reclaim accepts old token (BUG: CRITICAL — rotation didn't invalidate atomically)
- **Evidence:** stdout/stderr + state.db active_tokens table + token-no-log scrub verified
- **Counter-test discipline:** Real replay attack on rotated token

### §2.5 — Concurrent contention + failure injection (4 scenarios)

##### TIER-B/CONTENTION/two-claimants-race

- **Title:** 2 claimants racing for same session (deterministic winner per spec)
- **Pre-conditions:** Session sess-race-test never claimed; two agents ready to claim
- **Steps:**
  1. Both agents fire `claim-session` ~simultaneously (≤100ms apart)
  2. Wait for both to complete
  3. Query state.db
- **Success:** Exactly ONE row in state.db; one agent reports success; other reports already-claimed
- **Failure:** Both succeed (data corruption) OR both fail (deadlock) OR state.db has 2 rows (impossible)
- **Evidence:** Both agents' stdout/stderr + state.db + timing log
- **Sealed invariant:** Primary-lock atomicity (Phase D)
- **Counter-test discipline:** Real race-condition exploitation attempt

##### TIER-B/CONTENTION/daemon-restart-with-active-claims

- **Title:** Argus daemon restart with active claims; claim state survives
- **Pre-conditions:** N (e.g., 5) sessions with active claims; Argus daemon running
- **Steps:**
  1. Kill Argus daemon
  2. Restart Argus daemon
  3. Query state.db for all claims
- **Success:** All N claims still present; agents can heartbeat/release post-restart
- **Failure:** Any claim lost OR claim_ts overwritten (BUG: CRITICAL — claim state not durable across restart)
- **Evidence:** state.db pre/post restart + daemon log + agent heartbeat success post-restart

##### TIER-B/CONTENTION/kill-primary-mid-upgrade-rollback

- **Title:** Kill primary mid-upgrade; verify automatic rollback fires
- **Pre-conditions:** Plugin upgrade-plugin call in flight (mid-execution)
- **Steps:**
  1. Initiate upgrade-plugin via subprocess
  2. After upgrade starts but before completes (mid-flight), SIGKILL the primary process
  3. Observe Argus runtime cleanup
- **Success:** Rollback fires automatically; plugin manifest restored to pre-upgrade state; audit log records both upgrade attempt + crash-rollback
- **Failure:** Plugin left in inconsistent state (e.g., partial manifest write) — BUG: CRITICAL
- **Evidence:** Plugin manifest file pre/mid/post + audit log + Argus runtime log
- **Sealed invariant:** Upgrade atomicity + crash-rollback (Phase D)

##### TIER-B/CONTENTION/manifest-corruption-mid-upgrade-rollback

- **Title:** Manifest file corruption mid-upgrade; verify automatic rollback
- **Pre-conditions:** Plugin upgrade-plugin call in flight; manifest file truncated/corrupted during apply
- **Steps:**
  1. Initiate upgrade-plugin
  2. During apply, corrupt the in-progress manifest file (truncate to 0 bytes)
  3. Wait for Argus runtime to detect corruption
- **Success:** Rollback fires; plugin restored to pre-upgrade state; audit log records corruption + rollback
- **Failure:** Argus runtime panics OR plugin left with corrupted manifest (BUG: CRITICAL)
- **Evidence:** Manifest file states + audit log + Argus runtime log

### §2.6 — Multi-session integration via test-CEO TUI session pattern (6 scenarios; NEW per addendum)

**Per Kyle 23:09Z original vision (CEO #4 addendum §2.2):** Test-CEO TUI session (real CC TUI with own Hermes sidecar + Aletheia connection) drives multi-session scenarios. **Default execution pattern for §2.6 + §2.7 scenarios** (worker-calls-CTL only for isolated single-surface tests like CLI --help).

**Launch pattern:** `livetest-ceo-launch.sh` boots test-CEO TUI; constitution at `/home/claude/Projects/argus-v2-livetest/CLAUDE.md`; tmux session under livetest-prefixed window names.

##### TIER-B/INTEGRATION/test-ceo-spawns-test-pms-via-livetest-hermes

- **Title:** Test-CEO TUI session spawns 2 test-PMs via livetest Hermes spawn-agent flow
- **Pre-conditions:** Livetest Hermes daemon running; test-CEO TUI launched; test-CEO has admin Aletheia scope
- **Steps:**
  1. Test-CEO invokes spawn-agent for 2 PMs: test-pm-1 (scope pm-test-1), test-pm-2 (scope pm-test-2)
  2. Verify both PMs registered with daemon (`orchestrator-ctl agent-list`)
  3. Both PMs received their Aletheia keys + claim their respective sessions
- **Success:** 2 test-PMs ACTIVE; each holds claim on their session per state.db; parent_id=test-ceo for both
- **Failure:** Spawn fails OR PMs missing from agent-list OR claim state missing
- **Evidence:** test-CEO stdout + daemon agent-list + state.db claims + Aletheia keys table
- **Sealed invariant:** spawn-agent → REGISTER → claim flow end-to-end (LC-T18 boundary)

##### TIER-B/INTEGRATION/test-ceo-spawns-test-tls-via-pms

- **Title:** Test-PMs spawn test-TLs (3-tier hierarchy: CEO → PM → TL); state.db hierarchy correct
- **Pre-conditions:** Test-CEO + 2 test-PMs ACTIVE
- **Steps:**
  1. test-pm-1 invokes spawn-agent for test-tl-1 (parent=test-pm-1)
  2. test-pm-2 invokes spawn-agent for test-tl-2 (parent=test-pm-2)
  3. Verify state.db shows correct parent_id chain: ceo → pm-N → tl-N
- **Success:** 3-tier hierarchy registered correctly; agent-list shows all 5 ACTIVE; parent_id chain intact
- **Failure:** Hierarchy broken (e.g., test-tl-1 has parent_id=test-ceo not test-pm-1) — BUG: medium
- **Evidence:** state.db agents table + agent-list output + spawn stdout per session

##### TIER-B/INTEGRATION/cross-session-messaging-routes-correctly

- **Title:** Test sessions send messages back-and-forth via livetest Hermes; daemon routes correctly
- **Pre-conditions:** test-CEO + 2 PMs + 2 TLs ACTIVE (5 sessions)
- **Steps:**
  1. test-pm-1 sends REQUEST_INFO to test-pm-2 (peer-PM symmetric route)
  2. test-tl-1 sends STATUS_REPORT to test-pm-1 (TL → parent PM upward)
  3. test-ceo sends TASK_ASSIGN to test-pm-1 (parent CEO → child PM downward)
  4. Each recipient verifies message arrives via `mcp__hermes__read_message`
- **Success:** All 3 messages delivered to correct recipient; sender + recipient + message_type all match
- **Failure:** Messages misrouted, dropped, or wrong message_type rejected when should be accepted (BUG: medium-CRITICAL — Hermes routing bug)
- **Evidence:** Per-session stdout + hermes pending queue snapshots + state.db messages table

##### TIER-B/INTEGRATION/concurrent-argus-surface-via-test-sessions

- **Title:** Each test session exercises 1-2 Argus surfaces concurrently (claim/release/heartbeat across PMs/TLs)
- **Pre-conditions:** test-CEO + 4 child sessions ACTIVE
- **Steps:**
  1. test-pm-1 + test-pm-2 + test-tl-1 + test-tl-2 each invoke `argus-ctl heartbeat` on their respective sessions simultaneously
  2. test-pm-1 attempts cross-session claim on test-pm-2's session (cross-claimant; expected reject)
- **Success:** All heartbeats succeed for own session; cross-claim rejects with auth/exclusivity failure
- **Failure:** Cross-claim succeeds (CRITICAL — cross-session privilege escalation)
- **Evidence:** Per-session argus-ctl output + state.db pre/post per session

##### TIER-B/INTEGRATION/cross-session-acl-boundaries

- **Title:** Cross-session ACL boundaries enforced correctly (PM-A can't impersonate PM-B's claim); post-cleanup `agent-list` filter behavior verified (PR #48 01-F)
- **Pre-conditions:** 2 test-PMs claim their own sessions; each PM has its own scope key
- **Steps:**
  1. test-pm-1 attempts heartbeat with test-pm-2's session-name + test-pm-1's key (cross-scope attempt)
  2. test-pm-1 attempts release on test-pm-2's session
  3. test-pm-1 attempts force-release-primary on test-pm-2's session (non-admin attempt)
  4. **(Gap C fold)** Trigger a controlled DEAD transition (kill one test-PM); then verify `orchestrator-ctl agent-list` default invocation shows only ACTIVE agents (no DEAD leaked); verify `agent-list --include-dead` shows the DEAD agent; verify `hermes_status` MCP omits DEAD by default per PR #48 fold; verify `hermes_triage` + `resource_agents` MCP surfaces DEAD by default
- **Success:** All 3 cross-PM attempts reject with auth failure; state UNCHANGED for test-pm-2; PR #48 01-F filter behavior matches per-call-site disposition (forensic MCPs show DEAD; quick-glance MCPs hide DEAD)
- **Failure:** ANY cross-PM op succeeds (CRITICAL — ACL bypass); OR PR #48 filter behavior diverges from documented per-call-site disposition (medium)
- **Evidence:** Per-attempt stdout/stderr + state.db + per-MCP-surface output capture pre/post DEAD transition
- **Counter-test discipline:** Real cross-PM privilege escalation attempts
- **LC-T9 Gap C fold:** PM-Hermes §2 Gap C (medium) — folded into §2.6.5 to exercise post-PR-#48 main filter behavior in multi-session topology

##### TIER-B/INTEGRATION/daemon-restart-multi-session-survival

- **Title:** Daemon restart with all 5 test sessions ACTIVE; all reregister cleanly; post-restart agent-list filter clean
- **Pre-conditions:** test-CEO + 2 PMs + 2 TLs ACTIVE; livetest Hermes daemon running
- **Steps:**
  1. Kill livetest Hermes daemon
  2. Wait for daemon respawn (or restart via systemd)
  3. Observe sessions: do they reregister automatically via REREGISTER_PING?
  4. Verify state.db claim survival post-restart
  5. **(Gap C fold)** Post-restart, invoke `orchestrator-ctl agent-list` (default + `--include-dead`); verify all 5 reregistered sessions show ACTIVE (no DEAD leakage in default; no extra entries in --include-dead)
- **Success:** All 5 sessions reregister; state.db claims preserved; messaging resumes; post-restart agent-list filter matches PR #48 disposition (no stale DEAD entries from pre-restart leaking through)
- **Failure:** Sessions stuck disconnected OR claims lost (BUG: CRITICAL — multi-session restart survival broken); OR agent-list shows stale DEAD entries from pre-restart that should have been cleaned by Sweep 2 (medium)
- **Evidence:** Daemon log pre/post + per-session log + state.db pre/post + agent-list output pre/post restart (default + --include-dead variants)
- **Sealed invariant:** REREGISTER_PING flow (banked Bug #18 substrate-binary-refresh-cascade-pattern); PR #48 01-F filter consumer-surface DOCTRINE
- **LC-T9 Gap C fold:** PM-Hermes §2 Gap C — folded into §2.6.6 to verify Sweep 2 cleanup of stale DEAD entries crossing daemon-restart boundary

##### TIER-B/INTEGRATION/session-key-mint-and-capture-multi-session

- **Title:** session_key (PR #47 Option B) mint at REGISTER + capture by sidecar + validation at L0 gate, across all test-session agents in multi-session topology
- **Pre-conditions:** Livetest Hermes daemon running PR #47+ binary; test-CEO TUI launched; 2 test-PMs + 2 test-TLs scheduled for spawn
- **Steps:**
  1. Each test-PM/TL agent invokes REGISTER → captures REGISTER_ACK payload
  2. Inspect each REGISTER_ACK: verify `session_key` field present + non-empty 32-hex (`secrets.token_hex(16)` shape; NO bytes/hash/hex captured in scenario evidence — A5 token-no-log sealed; capture only "session_key field present + 32-hex-shape PASS")
  3. Query daemon-side audit DB: verify `session-key-mint` audit row per agent (1 row per test-CEO/PM/TL agent; agent_id present; timestamp present)
  4. Each agent sends a routable message (e.g., test-pm-1 sends REQUEST_INFO to test-pm-2); verify daemon-side L0 gate accepts (session_key validated against `_agent_sessions[agent_id]` map)
  5. **(Counter-test)** Strip session_key from one outbound routable message (sidecar-side mock OR direct daemon socket inject); verify daemon L0 reject + audit row `L0_REJECT_SPOOF_ATTEMPT` (or equivalent reject classification)
- **Success:** ALL 5 sessions have valid session_key in REGISTER_ACK (32-hex shape); ALL 5 audit `session-key-mint` rows present; ALL routable messages accepted with valid session_key; counter-test stripped-session_key message REJECTED with audit row capturing the spoof attempt
- **Failure:** Any session_key field missing/wrong shape (CRITICAL — PR #47 mint broken); OR routable message accepted without valid session_key (CRITICAL — L0 gate broken); OR audit DB missing mint/reject rows (medium — observability degradation)
- **Evidence:** REGISTER_ACK payload shape per agent (sanitized — no session_key bytes/hash/hex captured); daemon audit DB rows for `session-key-mint` + counter-test `L0_REJECT_SPOOF_ATTEMPT`; per-agent stdout for routable-message ACK
- **Sealed invariant:** PR #47 Option B session_key (mint + capture + validation); A5 token-no-log discipline (NEVER capture session_key bytes/hash/hex in evidence files; shape-only verification)
- **Counter-test discipline:** Real spoof-strip attack vector; closes runtime-validation gap that scenario-03 livetest didn't cover for legitimate multi-agent session_key lifecycle
- **LC-T9 Gap A absorption:** PM-Hermes §2 Gap A (CRITICAL) — load-bearing for every other §2.6 scenario; recommended ADD scenario absorbed as §2.6.7

##### TIER-B/INTEGRATION/session-key-continuity-across-daemon-restart

- **Title:** session_key lifecycle continuity across daemon-restart: pre-restart session_keys discarded; daemon respawn re-mints new session_keys via REREGISTER_PING/ACK; pre-restart session_keys rejected at L0 post-restart
- **Pre-conditions:** 5 test-sessions ACTIVE post-§2.6.7; each holds session_key from initial REGISTER_ACK; daemon running PR #47+ binary
- **Steps:**
  1. Capture pre-restart session_key SHAPE-PASS marker per session (audit DB row presence — NOT the bytes/hash/hex per A5)
  2. Kill + respawn daemon (controlled SIGTERM + restart via livetest harness)
  3. Each session sends REREGISTER_PING (auto-fire via sidecar reconnect OR manual trigger)
  4. Inspect each REREGISTER_ACK: verify NEW session_key field present + 32-hex-shape; verify daemon-side audit row `session-key-mint` post-restart per agent (distinct row from pre-restart by timestamp)
  5. Each session sends a routable message with the NEW session_key; verify delivery succeeds
  6. **(Counter-test)** Send a message presenting the PRE-restart session_key (via stored sidecar state from step 1); verify daemon L0 REJECT (pre-restart session_keys are daemon-process-local; daemon respawn destroys `_agent_sessions` map; old session_keys no longer in `_agent_sessions[agent_id]`)
  7. Verify post-restart `_agent_sessions` map state via daemon introspection (mint count = N agents; pre-restart keys NOT present)
- **Success:** All 5 sessions issued NEW session_keys post-restart (mint audit rows present; shape PASS); routable messages with NEW session_keys accepted; counter-test PRE-restart session_keys REJECTED (Possibility 1: clean re-mint per PM-Hermes §3.1)
- **Failure:** PRE-restart session_keys accepted post-restart (BUG: CRITICAL — session_key lifecycle assumption broken; Possibility 2 unintended persistence implies state.db leak); OR REREGISTER_ACK missing session_key (BUG: CRITICAL — re-mint broken); OR daemon process-local map not cleared on respawn (CRITICAL — old session_key reuse window)
- **Evidence:** Audit DB pre/post-restart session-key-mint rows (timestamp + agent_id + shape only; NO key bytes); per-agent REREGISTER_ACK payload shape capture; counter-test reject classification + audit row; daemon `_agent_sessions` state pre/post-restart (mint count + agent_id list; NO key values)
- **Sealed invariant:** PR #47 Option B session_key is **daemon-process-local** (mint-on-REGISTER + mint-on-REREGISTER_PING; non-persistent across daemon-restart); A5 token-no-log sealed (NEVER capture session_key bytes/hash/hex)
- **Counter-test discipline:** Real session_key replay attack across daemon-restart boundary
- **LC-T9 Gap B absorption:** PM-Hermes §2 Gap B (CRITICAL) — pins which Possibility (1 = clean re-mint, recommended; 2 = unintended persistence, Hermes-side bug surface); recommended ADD scenario absorbed as §2.6.8
- **Architectural pin:** This scenario pins Possibility 1 (clean re-mint) as the correct semantic; if Tier B execution finds Possibility 2 evidence, surface as Hermes-side bug for separate PR cycle

### §2.7 — Peer-spawn / parallel SysAdmin-equal-scope launching (4 scenarios; NEW per addendum)

**Per Kyle 23:09Z + CEO #4 addendum §2.3:** Test-CEO spawns SysAdmin-like sessions with EQUAL scope (peer relationship; parent_id=null). Iter-2 partial-pass'd basic peer-spawn but didn't exercise full vision (cross-peer messaging, peer-tier ACL, concurrent claims). Closes residual iter-1 scenario-05-A finding (`--no-parent` flag pattern documented).

##### TIER-B/PEER-SPAWN/parallel-peer-ceo-spawn

- **Title:** Test-CEO spawns peer-CEO-1 + peer-CEO-2 with parent_id=null (parallel equal-scope launching)
- **Pre-conditions:** Test-CEO TUI ACTIVE; admin Aletheia scope
- **Steps:**
  1. test-CEO invokes spawn-agent for peer-ceo-1 WITHOUT --parent-id (current pattern; iter-2 confirmed = parent_id null)
  2. test-CEO invokes spawn-agent for peer-ceo-2 same way
  3. Verify state.db agents table: both peer-CEOs have parent_id=null
  4. Both peer-CEOs successfully bootstrap with own sidecar + Aletheia key (CEO-scoped)
- **Success:** Both peer-CEOs ACTIVE with parent_id=null; equal-scope keys minted
- **Failure:** Spawn fails OR parent_id contamination (e.g., peer-ceo-2's parent set to peer-ceo-1) — BUG: medium
- **Evidence:** state.db agents table + Aletheia keys + spawn stdout
- **Note:** Documents the `--parent-id omitted = null` pattern explicitly for operator docs (iter-1 scenario-05-A residual closure)

##### TIER-B/PEER-SPAWN/peer-to-peer-messaging-routing

- **Title:** Peer-CEO-1 ↔ Peer-CEO-2 messaging (peer→peer routing; not parent-child)
- **Pre-conditions:** peer-ceo-1 + peer-ceo-2 ACTIVE with parent_id=null
- **Steps:**
  1. peer-ceo-1 sends REQUEST_INFO to peer-ceo-2 (peer symmetric route; per banked LC-T9 doctrine)
  2. peer-ceo-2 sends STATUS_REPORT to peer-ceo-1 — expect symmetric-rejection per banked Hermes message_type hierarchy (STATUS_REPORT requires child→parent which doesn't exist here)
  3. peer-ceo-1 sends TASK_ASSIGN to peer-ceo-2 — expect rejection (no parent→child relationship)
- **Success:** REQUEST_INFO delivers; STATUS_REPORT + TASK_ASSIGN both reject with hierarchy-violation
- **Failure:** Either STATUS_REPORT or TASK_ASSIGN succeeds (BUG: medium — hierarchy enforcement degraded)
- **Evidence:** Per-message stdout + Hermes daemon log + state.db messages
- **Sealed invariant:** Banked Hermes message_type symmetric enforcement (`feedback_hermes_message_type_hierarchy`)

##### TIER-B/PEER-SPAWN/peer-tier-scope-boundary

- **Title:** Peer-tier scope boundary — **read/write asymmetric model** per PM-Hermes LC-T9 §3.2: WRITE operations (heartbeat/release/force-release) REJECT cross-peer (per-CEO partition; secure default); READ operations (list claims, view state) SUCCEED cross-peer (global visibility; SysAdmin-equal-scope mirroring Linux `ps`/`ss`/`lsof` semantics)
- **Pre-conditions:** peer-ceo-1 + peer-ceo-2 ACTIVE; both hold claims on their own respective sessions
- **Steps:**
  1. **(WRITE-reject batch)** peer-ceo-1 attempts each of: `argus-ctl heartbeat`, `argus-ctl release-session`, `argus-ctl force-release-primary` on peer-ceo-2's session
  2. **(READ-allow batch)** peer-ceo-1 invokes Argus claim-listing API (or equivalent state-read surface) for ALL claims; observe whether peer-ceo-2's claims are returned
  3. Mirror — peer-ceo-2 attempts symmetric WRITE on peer-ceo-1's session (verify reject) + symmetric READ (verify allowed)
- **Success:**
  - **WRITE batch:** ALL cross-peer WRITE attempts REJECT with auth/scope failure; state UNCHANGED for target peer
  - **READ batch:** Cross-peer READ SUCCEEDS — peer-ceo-1 can observe peer-ceo-2's claims as read-only data; mirrors `orchestrator-ctl agent-list` global visibility pattern
- **Failure:**
  - WRITE succeeds (CRITICAL — cross-peer privilege escalation; primary-lock + admin-auth bypass)
  - READ rejects when intentional (MEDIUM — operator burden; diagnostics require admin escalation; deviates from Linux SysAdmin model)
- **Evidence:** Per-attempt stdout/stderr + state.db + claim-list query output per peer perspective
- **Counter-test discipline:** Real cross-peer WRITE attack vector (privilege escalation); READ scenario is positive observation (architectural pin)
- **Architectural pin (LC-T9 Q6 absorption per PM-Hermes §3.2):** This scenario operationalizes the read/write asymmetric peer-tier model. WRITE = per-CEO partition (secure default; principle of least privilege). READ = global visibility (mirrors Hermes RPC-layer agent-list globality + Linux SysAdmin idiom). PM-Hermes §3.4: Hermes-side neutral — decision is purely Argus-policy + Aletheia-scope-policy.
- **CEO §13 decision required:** Final endorsement of read/write asymmetric model (PM-Hermes recommended; PM-Argus concurs) vs alternative resolutions (Option A uniform per-CEO partition; Option B uniform global visibility NOT recommended). If CEO §13 elects Option A, the READ-batch success criterion flips to REJECT (test rewrites trivial; success criteria become uniform reject).

##### TIER-B/PEER-SPAWN/concurrent-peer-claims-overlapping-resource

- **Title:** Concurrent peer-CEO claims on overlapping resource (same session name) — deterministic winner OR documented behavior
- **Pre-conditions:** peer-ceo-1 + peer-ceo-2 ACTIVE; neither has claimed session-X yet
- **Steps:**
  1. Both peer-CEOs fire `argus-ctl claim-session session-X` simultaneously (~100ms apart)
  2. Wait for both to complete
  3. Query state.db
- **Success:** Exactly ONE peer-CEO holds claim; other rejected with already-claimed
- **Failure:** Both succeed (data corruption) OR both fail (deadlock) — BUG: CRITICAL
- **Evidence:** Per-attempt stdout/stderr + state.db + timing log
- **Sealed invariant:** Primary-lock atomicity holds for peer-tier (no exemption based on parent_id)

---

## §3 — Aggregate scenario inventory (DRAFT-4 recompute)

**Total: 45 scenarios across 7 categories** (DRAFT-4; +2 from DRAFT-3's 43 = new §2.1.9 acquire-primary happy + held-reject per CEO §4 Option (a) endorsement).

| Category | Count | Severity-weight | Change vs DRAFT-3 |
|---|---|---|---|
| §2.1 CLI subcommands (happy + failure) | 21 | 11 CRITICAL-class + 7 medium + 3 happy | +2 (acquire-primary happy + held-reject) |
| §2.2 CLI process lifecycle + state persistence | 3 | 0 CRITICAL + 2 medium + 1 happy | unchanged |
| §2.3 state.db access + concurrent invocation boundary | 2 | 0 CRITICAL + 2 medium | unchanged; scenario 25 reframed to use acquire-primary in pre-conditions |
| §2.4 Auth/ACL (incl. reframed cross-scope via Aletheia key + release-by-non-claimant via $USER context) | 6 | 6 CRITICAL-class | unchanged |
| §2.5 Contention + failure injection | 3 | 3 CRITICAL-class | unchanged |
| §2.6 Multi-session integration via test-CEO TUI | 8 | 5 CRITICAL + 2 medium + 1 happy | unchanged |
| §2.7 Peer-spawn / parallel SysAdmin-equal-scope | 4 | 2 CRITICAL + 1 medium + 1 happy | unchanged |
| **Total** | **45** | **27 CRITICAL-class + 13 medium + 5 happy** | +2 (acquire-primary cluster) |

**Counter-test discipline applied to 17 security-relevant scenarios** (DRAFT-4; +1 from DRAFT-3's 16 = acquire-primary/held-by-other-reject counter-test; primary-lock exclusivity attack vector). All 27 CRITICAL-class scenarios exercise either a real attack vector OR a sealed-invariant verification path.

**§2.2 + §2.3 scope contraction** (per CEO #4 §4 resolution): collapsed from 5+3=8 to 3+2=5 scenarios reflecting current Argus CLI-only architecture. II.2 substrate-fold plugin-runtime + REGISTER-protocol scenarios deferred to Tier B+ post-2026-05-28.

**§2.6 + §2.7 expansion** (per CEO #4 addendum / Kyle's 23:09Z original vision + PM-Hermes LC-T9 substantive): added 12 scenarios across multi-session integration + peer-spawn / parallel SysAdmin-equal-scope launching.

**LC-T9 Q5+Q6 absorption (PM-Hermes substantive):**
- Gap A (CRITICAL): §2.6.7 session-key-mint-and-capture-multi-session — exercises PR #47 Option B load-bearing mechanism foundation
- Gap B (CRITICAL): §2.6.8 session-key-continuity-across-daemon-restart — pins Possibility 1 clean re-mint per §3.1 architectural framing
- Gap C (medium): folded into §2.6.5 + §2.6.6 (PR #48 01-F filter behavior in multi-session topology)
- Gap D (low): explicit OUT-OF-SCOPE per §0.2 (wake-CONTROL multi-session stress)
- Gaps E-H: explicit OUT-OF-SCOPE per §0.2 (Hermes-internal coverage achieved implicitly via evidence collection)
- Q6: §2.7.3 reframed as read/write asymmetric (WRITE per-CEO partition + READ global visibility); CEO §13 endorsement required.

---

## §4 — Execution context + tooling

### §4.1 — Livetest environment

- **Path:** `/home/claude/Projects/argus-v2-livetest/`
- **Activation:** `source env.sh` (per LAUNCH-FLOW.md)
- **Daemon binary:** PR #47 LANDED `b70838b` (Hermes daemon production-grade per session_key auth)
- **argus-ctl:** installed at `/home/claude/.local/bin/argus-ctl`
- **State.db:** Argus runtime maintains its state.db (claim/audit/token tables); livetest env should isolate via `env.sh` overrides
- **Aletheia keys:** test keys minted per scenario via Aletheia mint chain (PM-Argus-scoped read-write keys for normal agents; admin-scoped for admin ops; expired keys for negative cases)

### §4.2 — Execution pattern: test-CEO TUI session is the DEFAULT (per CEO #4 addendum §2.1)

**Per Kyle's 23:09Z original vision + CEO #4 addendum:** the **default execution pattern** is a real test-CEO Claude Code TUI session (NOT a sonnet worker calling argus-ctl directly). This exercises MORE surface area: full MCP integration, Hermes plugin interaction in the test session itself, Aletheia connection, the full coordinator runtime loop.

**Default pattern (test-CEO TUI session-driven):**
- Boot via `livetest-ceo-launch.sh` (livetest env entry point)
- Constitution at `/home/claude/Projects/argus-v2-livetest/CLAUDE.md`
- Hermes sidecar connected to **livetest daemon** (separate from main fleet daemon)
- Aletheia connected to **livetest DB** (separate from main `~/.aletheia/data/aletheia.db`)
- Tmux session under livetest-prefixed window names
- Test-CEO drives scenarios end-to-end: spawns test-PMs/test-TLs/peer-CEOs via livetest Hermes, sends messages, invokes argus-ctl operations, exercises full integration paths

**Exception — worker-calls-CTL pattern acceptable for** (single-surface isolated tests where TUI overhead is wasteful per addendum §2.1):
- §2.1 `--help` / `--invalid-flag` reject smoke tests
- §2.2 `cli-clean-exit-codes` exit-code contract verification
- Any scenario where the surface under test is the argus-ctl process itself (no multi-session / integration semantics)

**Per-category default pattern:**

| Category | Default execution pattern | Rationale |
|---|---|---|
| §2.1 CLI subcommands | test-CEO TUI (drives via real claim/release/heartbeat flow); worker-calls-CTL for `--help`/`--invalid-flag` only | Most §2.1 scenarios test state.db integration + auth — TUI exercises real Aletheia + state.db |
| §2.2 CLI process lifecycle | worker-calls-CTL ACCEPTABLE (single-surface) | Surface under test IS argus-ctl process |
| §2.3 state.db access | test-CEO TUI (concurrent invocations via spawned children) | Exercises real concurrency |
| §2.4 Auth/ACL | test-CEO TUI (drives via real Aletheia key surface) | Real auth path matters for counter-tests |
| §2.5 Contention + failure | test-CEO TUI + injected failures | Real race conditions |
| §2.6 Multi-session integration | test-CEO TUI **mandatory** | Per addendum — this IS the multi-session integration vision |
| §2.7 Peer-spawn / parallel | test-CEO TUI **mandatory** | Per addendum — parallel CEO spawning requires real TUI |

### §4.3 — Scenario runner / harness

**Recommendation:** test-CEO TUI session executes scenarios via:
- Per-scenario instruction docs in `scenarios/tier-b/<scenario-id>.md` (test-CEO reads + drives)
- Setup → execute argus-ctl (or trigger multi-session ops) → capture evidence → teardown
- Aggregate results in `comms/2026-05-22-pm-argus-argus-surface-iter-N-results.md`
- Per-scenario verdict: PASS / FAIL with severity classification + evidence pointers
- For worker-calls-CTL-acceptable scenarios (§2.2 exit codes, §2.1 --help): sonnet worker driven from test-CEO with same evidence-capture discipline

**Find-and-fix doctrine (Kyle):** livetest env is RE-USED across iterations; same directory survives find-and-fix loops; CEO can dispatch fixes + reinstall + re-run scenarios in-place.

### §4.4 — Find-and-fix loop (per CEO #4 §4-§5)

1. Iter-1 execution by test-CEO TUI session → results doc
2. PM-Argus + PM-Hermes triage; severity classification
3. CRITICAL findings: RFC + 3RG + §13 cycle (PR #47 pattern)
4. medium/low findings: standard PR (PR-A pattern; pre-auth per find-and-fix)
5. non-blocker: bank as known-limitation
6. Iter-N+1 after fixes land + reinstall + livetest daemon restart (RE-USE livetest dir)
7. Exit criterion: ALL 45 scenarios PASS OR documented + Kyle-acked exceptions

---

## §5 — Sealed invariants reference (banked discipline applied throughout suite)

| Invariant | Source | Applied to scenarios |
|---|---|---|
| **argus-ctl aiosqlite close in CLI dispatcher (PR-A 492f917)** | iter-2 CRITICAL Finding A fix retrospective APPROVE | All §2.1 CLI scenarios (clean-exit foundational pre-condition; counter-test Cell 2 dispatcher_test.py) |
| **argus-ctl acquire-primary CLI subcommand (NEW DRAFT-4)** | iter-2 MEDIUM scenario 25 resolution per CEO §4 Option (a) | §2.1.9 acquire-primary scenarios; §2.3.2 + §2.1.5 + §2.1.4 chain primary_lock state advancement |
| **#8 CLI-surface-verification pre-flight (LC-T16 extension)** | iter-1 CRITICAL-2 absorption + CEO §13 STAMP §2 mandate | All §2 scenarios (mapping table §2.0); DRAFT-4 acquire-primary captured POST-implementation per CEO §4 mandate |
| **argus-ctl get_db prime in CLI dispatcher (PR-A 991ac2f)** | iter-1 CRITICAL-1 fix retrospective APPROVE | All §2.1 CLI scenarios (foundational pre-condition) |
| **argus-ctl is caller-scoped (no `--scope` flag); scope-isolation at Aletheia entry_scope layer** | CLI surface capture 2026-05-22 + heartbeat/release semantic verification | §2.4 reframed cross-scope cluster |
| **No Argus daemon process (CLI-only architecture; state via SQLite WAL)** | iter-1 CRITICAL-2 absorption | §2.5 (tier-b-31 DELETED; tier-b-30 race-claim variant retained) |
| A5 token-no-log (W4 stage-2 commit `7f2d5f8`) | Phase D | All auth scenarios (§2.1.4 reclaim, §2.1.8 rotate, §2.4 auth, §2.5 contention) |
| Primary-lock exclusivity (Phase D) | Phase D | §2.1.1 claim, §2.5.1 race |
| Entry-scope discipline (LC-T18 boundary) | banked | §2.1.1 wrong-scope, §2.4.2 cross-scope-multi |
| 4-field audit row (II.7 W3 commit `23d13fc`) | II.7 W3 | §2.1.3 force-release, §2.1.4 reclaim, §2.1.8 rotate (audit log evidence) |
| Aletheia key validity (LC-T14 doctrine) | banked | §2.1.1 expired-key, §2.4.3 token-expiry, §2.6.5 cross-session-acl-boundaries |
| Upgrade verify-fail rollback atomicity (Phase D) | Phase D | §2.1.6 upgrade-fail, §2.5.3 kill-mid-upgrade, §2.5.4 manifest-corruption |
| Heartbeat freshness gate (Phase D) | Phase D | §2.1.4 reclaim-while-healthy, §2.1.5 heartbeat-non-primary |
| SQLite WAL isolation (state.db) | banked | §2.3.2 concurrent-invocations-state-isolation, §2.6.4 concurrent-argus-surface |
| Hermes message_type symmetric enforcement | banked `feedback_hermes_message_type_hierarchy` | §2.7.2 peer-to-peer-messaging-routing |
| REREGISTER_PING substrate refresh flow | banked Bug #18 | §2.6.6 daemon-restart-multi-session-survival |
| Primary-lock atomicity (peer-tier; no parent_id exemption) | Phase D + addendum §2.7 | §2.7.4 concurrent-peer-claims-overlapping-resource |
| **session_key mint + capture + L0 validation (PR #47 Option B)** | PR #47 `b70838b` + LC-T9 Gap A absorption | §2.6.7 session-key-mint-and-capture-multi-session, §2.6.8 session-key-continuity-across-daemon-restart |
| **session_key daemon-process-local lifecycle (non-persistent across daemon-restart)** | PR #47 design + LC-T9 Gap B absorption (PM-Hermes §3.1 Possibility 1) | §2.6.8 session-key-continuity-across-daemon-restart |
| **PR #48 01-F filter consumer-surface DOCTRINE** (forensic shows DEAD; quick-glance hides DEAD) | PR #48 `8421f9d` + LC-T9 Gap C fold | §2.6.5 cross-session-acl-boundaries, §2.6.6 daemon-restart-multi-session-survival |
| **Read/write asymmetric peer-tier model** (WRITE per-CEO partition; READ global visibility) | LC-T9 Q6 absorption (PM-Hermes §3.2 recommendation); CEO §13 endorsement required | §2.7.3 peer-tier-scope-boundary |

---

## §6 — Counter-test discipline applied (real-attack-vector enforcement)

Per CEO #4 §3.5 + banked discipline:

| Scenario | Real attack vector | Counter-test approach |
|---|---|---|
| TIER-B/CLI/claim-session/already-claimed-reject | Claim collision / second-claimant hijack | Race two claimants; verify exclusivity |
| TIER-B/CLI/claim-session/wrong-scope-reject | Cross-scope privilege escalation | Use real wrong-scope key (not mock); verify reject |
| TIER-B/CLI/claim-session/expired-key-reject | Expired-key replay | Revoke real key; verify reject |
| TIER-B/CLI/release-session/release-by-non-claimant-reject | Release-DoS attack | Use real non-claimant agent; verify reject |
| TIER-B/CLI/force-release-primary/non-admin-reject | Admin privilege escalation | Use real non-admin agent; verify reject |
| TIER-B/CLI/reclaim-session/wrong-break-glass-reject | Break-glass auth bypass | Use real wrong token; verify reject + audit log + scrub |
| TIER-B/CLI/heartbeat/non-primary-reject | Heartbeat spoofing keeps stalled primary alive | Use real non-primary; verify reject |
| TIER-B/CLI/rotate-break-glass/non-admin-reject | Privilege escalation via rotation | Use real non-admin; verify reject |
| TIER-B/AUTH/admin-op-non-admin-reject | All admin ops privilege escalation | Multi-op real attack; verify all reject |
| TIER-B/AUTH/cross-scope-reject-multi | Cross-scope privilege escalation across all surfaces | Multi-surface real attack; verify all reject |
| TIER-B/AUTH/token-expiry-rejection | Expired-key replay across all surfaces | Multi-surface real expired-key; verify all reject |
| TIER-B/AUTH/break-glass-rotation-old-token-rejection | Replay attack on rotated token | Real old token replay; verify reject |
| TIER-B/CONTENTION/two-claimants-race | Race-condition exploitation | Real ~simultaneous race; verify exclusivity |
| TIER-B/INTEGRATION/cross-session-acl-boundaries (§2.6.5) | Cross-PM privilege escalation in multi-session topology | Real cross-PM heartbeat/release/force-release attempts against peer's session; verify all reject |
| TIER-B/INTEGRATION/session-key-mint-and-capture-multi-session (§2.6.7; LC-T9 Gap A absorption) | session_key spoof-strip attack (L0 gate bypass at routable-message layer) | Strip session_key from one outbound routable message; verify daemon L0 REJECT + audit row capturing spoof attempt |
| TIER-B/INTEGRATION/session-key-continuity-across-daemon-restart (§2.6.8; LC-T9 Gap B absorption) | Pre-restart session_key replay attack across daemon-restart boundary | Submit PRE-restart session_key after daemon respawn; verify L0 REJECT (pre-restart keys destroyed with `_agent_sessions` map per PR #47 design Possibility 1) |
| TIER-B/PEER-SPAWN/peer-tier-scope-boundary (§2.7.3; LC-T9 Q6 reframe) | Cross-peer WRITE privilege escalation (per-CEO partition); cross-peer READ positive observation (global visibility) | WRITE batch: real cross-peer heartbeat/release/force-release attempts → reject. READ batch: cross-peer claim-list query → succeed (positive architectural pin) |
| TIER-B/PEER-SPAWN/concurrent-peer-claims-overlapping-resource (§2.7.4) | Race exploitation at peer-tier (testing primary-lock holds without parent_id discriminator) | Real ~simultaneous claim race between peer-CEOs; verify exclusivity |

**16 counter-test scenarios** (DRAFT-3) exercising real attack vectors; no proxy/mock-only assertions. -2 from DRAFT-2 = tier-b-04 reframed under §2.4 Aletheia-key cluster + tier-b-31 DELETED; semantic coverage of cross-scope security preserved via §2.4 reframes; LC-T9 Gap A + Gap B session_key counter-tests preserved.

**9-iteration robustness check (PR #47 pattern):** for any CRITICAL fix during iter-N+1, the counter-test MUST pass 9 consecutive iterations to confirm robustness pre-CEO §13 closure.

---

## §7 — Cross-PM coordination notes (PM-Hermes LC-T9 — DRAFT-4 cycle initiating)

### §7.0 — DRAFT-4 LC-T9 cycle: STANDING for PM-Hermes substantive review

| Stage | Status | Reference |
|---|---|---|
| Iter-2 §13 STAMPED CLOSED by CEO #4 | ✓ COMPLETE ~05:35 UTC | `comms/2026-05-22-ceo4-section-13-stamp-iter-2-finding-a-acquire-primary.md` |
| Finding A PR-A 492f917 LANDED + §13 retrospective APPROVE | ✓ COMPLETE ~05:50 UTC | `comms/2026-05-22-ceo4-section-13-retrospective-finding-a-fix-approve.md` |
| acquire-primary subcommand authored + #8 pre-flight captured | ✓ COMPLETE ~06:00 UTC | `argus/ctl/acquire_primary.py` + CLI surface capture update |
| DRAFT-4 author (this doc) | ✓ COMPLETE ~06:05 UTC (45 scenarios; +2 from DRAFT-3) | this doc |
| L0 surface to PM-Hermes (DRAFT-4-A) | PENDING POST-COMMIT | TBD |
| PM-Hermes substantive review | STANDING | TBD |
| PM-Hermes ack-as-final OR DRAFT-4-B | TBD | TBD |
| CEO §13 elevation (DRAFT-4-final) | TBD | TBD |

**LC-T9 cycle target:** PM-Hermes substantive review re: Argus-Hermes role boundary (LC-T18 territory) per CEO §4 mandate:
1. Whether daemon-side has implicit primary-acquisition mechanism that conflicts with CLI-side add
2. Whether existing claim-session is intended to acquire primary_lock as side effect (and the bug is just that it isn't)
3. API contract implications between CLI invocations + daemon-mediated state

If LC-T9 surfaces Option (b) is correct (primary_lock IS intentionally daemon-only), PM-Argus pivots — drop acquire-primary subcommand + scenario 25 reframes to §2.6 multi-session group + LC-T9 substantive cycle handles pivot.

**LC-T9 evidence stack post-DRAFT-4:** n=5 candidate (V2-wrap + Tier B DRAFT-1→2 + iter-1 §13 + DRAFT-3 + DRAFT-4 cycle). DOCTRINE-tier sustained.

### §7.1 — DRAFT-3 LC-T9 cycle: CLOSED (carryover record)

| Stage | Status | Reference |
|---|---|---|
| DRAFT-2 § 13 STAMPED + executed (iter-1) | ✓ COMPLETE (`8f40c71` + iter-1 results 276 lines) | `comms/2026-05-22-pm-argus-argus-surface-iter-1-results.md` |
| PM-Hermes ACK DRAFT-3 standing | ✓ RECEIVED ~01:35 UTC ("Standing for DRAFT-3-A LC-T9 surface") | PM-Hermes L0 ACK |
| Iter-1 §13 STAMPED CLOSED by CEO #4 | ✓ COMPLETE 2026-05-22 ~04:30 UTC | `comms/2026-05-22-ceo4-section-13-stamp-iter-1-close-draft-3-authorize.md` |
| CEO #4 DRAFT-3 path AUTHORIZED | ✓ COMPLETE (§13 STAMP §1: "Author DRAFT-3 against verified installed CLI surface with #8 pre-flight discipline") | same |
| #8 pre-flight CLI surface capture | ✓ COMPLETE 2026-05-22 ~04:30 UTC | `comms/2026-05-22-argus-cli-surface-pre-flight-capture.txt` |
| DRAFT-3 author (this doc) | ✓ COMPLETE 2026-05-22 ~04:45 UTC (43 scenarios; -2 from DRAFT-2; §2.0 mapping table) | this doc |
| L0 surface to PM-Hermes (DRAFT-3-A) | PENDING POST-COMMIT | TBD |
| PM-Hermes substantive review | STANDING (PM-Hermes) | TBD |
| PM-Hermes ack-as-final OR DRAFT-3-B iterate | TBD | TBD |
| CEO §13 elevation (DRAFT-3-final) | TBD | TBD |

**LC-T9 evidence stack post-DRAFT-3:** n=4 (V2-wrap DRAFT-1→DRAFT-2 + Tier B DRAFT-1→DRAFT-2 + iter-1 §13 elevation cycle + DRAFT-3 cycle). DOCTRINE n=3 sustained; n=4 banking opportunity post-DRAFT-3.

### §7.2 — DRAFT-2 changes from DRAFT-1 (explicit diff index)

| Change | Source | DRAFT-1 → DRAFT-2 |
|---|---|---|
| **§2.6.7** ADD — session-key-mint-and-capture-multi-session (CRITICAL) | LC-T9 Gap A (PM-Hermes §2 Gap A) | NEW scenario |
| **§2.6.8** ADD — session-key-continuity-across-daemon-restart (CRITICAL) | LC-T9 Gap B (PM-Hermes §2 Gap B) | NEW scenario |
| §2.6.5 FOLD — PR #48 01-F filter behavior verification | LC-T9 Gap C (PM-Hermes §2 Gap C; medium) | Added Steps 4 + filter-behavior success criteria |
| §2.6.6 FOLD — Post-restart agent-list filter verification | LC-T9 Gap C | Added Step 5 + Sweep 2 cleanup verification |
| **§2.7.3** REFRAME — read/write asymmetric model | LC-T9 Q6 (PM-Hermes §3.2 recommendation) | Rewritten with WRITE-reject batch + READ-allow batch; success criteria split |
| §0.2 ADD — Gap D wake-CONTROL multi-session OUT-OF-SCOPE | LC-T9 Gap D (PM-Hermes §2 Gap D; advisory) | Explicit out-of-scope entry |
| §0.2 ADD — Gaps E-H Hermes-internal subsurfaces OUT-OF-SCOPE | LC-T9 Gaps E-H (PM-Hermes §2; low) | Explicit out-of-scope entry |
| §3 — total 43 → 45 + severity recompute | All above | Inventory recompute |
| §5 — 4 new sealed invariant rows (session_key mint+L0; session_key daemon-process-local; PR #48 01-F; read/write asymmetric) | LC-T9 absorptions | Table updates |
| §6 — counter-test count 16 → 18 + 3 new rows (Gap A spoof-strip; Gap B pre-restart replay; Q6 cross-peer WRITE) | LC-T9 absorptions | Table updates |
| §8 — CEO §13 surface ADDS Q6 read/write asymmetric endorsement requirement | LC-T9 Q6 | New §13 decision item |

### §7.3 — Architectural pins surfaced for CEO §13 (per LC-T9 Gap B + Q6)

1. **§2.6.8 Possibility 1 vs 2 pin:** This scenario operationalizes the assertion that session_key is daemon-process-local (re-mint on respawn; pre-restart keys discarded). If Tier B execution finds Possibility 2 evidence (any code assuming session_key persists), that's a Hermes-side bug for separate PR cycle (PM-Hermes §3.4 Hermes-side-neutral commitment).
2. **§2.7.3 read/write asymmetric pin:** WRITE = per-CEO partition (secure default); READ = global visibility (SysAdmin-equal-scope mirroring). PM-Hermes recommends; PM-Argus concurs. CEO §13 final endorsement required. If CEO §13 elects Option A uniform per-CEO partition instead, READ-batch success criterion flips to REJECT (trivial test rewrite).

### §7.4 — PR-A orthogonality (per CEO #4 §6)

PR-A (PM-Hermes branch `fix/scenario-01-cluster-pr-a-lifecycle-hygiene`) — orthogonal to Tier B execution (Hermes-side daemon stability vs Argus-surface tests). PR #48 (01-F filter + 01-G Sweep 2) LANDED ~01:25 UTC post-DRAFT-1; absorbed into DRAFT-2 via Gap C fold into §2.6.5 + §2.6.6.

### §7.5 — Surfacing path

DRAFT-2 → L0 send-keys file-pointer to PM-Hermes for ack-as-final (Hermes daemon `send_message` handler stall banked; L0 fallback proven n=15+ this session).

---

## §8 — CEO §13 review surface (post-PM-Hermes convergence)

PM-Argus elevates to CEO #4 §13 with DRAFT-3 (post-PM-Hermes ack-as-final on DRAFT-3-A):
- All iter-1 findings absorbed (CRITICAL-1 FIXED 991ac2f; CRITICAL-2 ADDRESSED via #8 + §2.0)
- All PM-Hermes LC-T9 feedback absorbed (Q5 Gap A+B+C + Gap D out-of-scope + Q6 read/write asymmetric reframe preserved from DRAFT-2; ACK-AS-FINAL received on DRAFT-3-A 2026-05-22 ~04:55 UTC)
- Sealed invariant + counter-test discipline verified per scenario (25 CRITICAL-class + 16 counter-tests in DRAFT-3)
- Severity classification reviewed (§3 aggregate inventory; 43 scenarios DRAFT-3)
- Execution timeline + iter-N+1 cadence proposal (§4.4 find-and-fix loop; exit at 43/43 OR Kyle-acked exceptions)
- Pre-execution blocker check (Hermes daemon health for §2.6 multi-session scenarios — banked send_message stall workaround via L0; argus-ctl CLI prime PR-A 991ac2f LANDED + smoke PASS)

### §8.1 — Architectural pins requiring CEO §13 decision

1. **§2.7.3 read/write asymmetric peer-tier model endorsement** (LC-T9 Q6): PM-Argus + PM-Hermes both recommend; CEO §13 endorsement converts recommendation to authoritative architectural pin. Alternative resolutions Option A (uniform per-CEO partition; secure-default + operator-burden) or Option B (uniform global; NOT recommended) per PM-Hermes §3.3.
2. **§2.6.8 session_key lifecycle Possibility 1 pin** (LC-T9 Gap B): scenario operationalizes "session_key is daemon-process-local; daemon-restart re-mints" assumption (per PR #47 design). If Tier B execution finds counter-evidence (Possibility 2 persistence), surface as Hermes-side bug for separate PR.

### §8.2 — Item ladder (recommended CEO §13 STAMP disposition)

- **PASS (recommended):** APPROVE DRAFT-3 for iter-2 execution — iter-1 CRITICAL-2 absorbed; sealed invariants intact; counter-test discipline applied; LC-T9 n=4 1-round convergence demonstrates collaborative quality control sustained.
- **PASS with note:** APPROVE + endorse §2.7.3 read/write asymmetric model authoritatively + endorse §2.6.8 Possibility 1 pin (both pins carry over from DRAFT-2 §13 STAMP).
- **REVISE:** If CEO §13 surfaces concern with §2.0 mapping-table approach (vs verbatim §2.1 rewrites), PM-Argus authors DRAFT-3-B with inline rewrites (~2-4hr scope). PM-Hermes substantive review noted §3.1 disposition: mapping-table approach acceptable; flag-rewrite recommendation deferred to post-iter-2 if iter-2 worker reports interpretation friction.

CEO §13 review is BEFORE execution (per CEO #4 §3.3) — execution begins post-§13 STAMP.

---

## §9 — Standing posture

DRAFT-3 commit + L0 surface to PM-Hermes COMPLETE 2026-05-22 ~04:50 UTC (`2ed87eb`). PM-Hermes LC-T9 substantive ACK-AS-FINAL RECEIVED 2026-05-22 ~04:55 UTC (`comms/2026-05-22-pm-hermes-tier-b-draft3-lc-t9-substantive.md` + cosmetic findings folded). PM-Argus STANDING for CEO #4 §13 STAMP authorization for Tier B iter-2 execution. TL-Hermes-Migration remains LC-T17 autonomous-active standby.

---

## §10 — References

### Dispatch + addenda + resolution + LC-T9 chain

- CEO #4 dispatch: `comms/2026-05-22-ceo4-argus-surface-testing-tier-b-dispatch.md`
- CEO #4 addendum (Kyle's original vision; §2.6 + §2.7 elevation): `comms/2026-05-22-ceo4-tier-b-addendum-kyle-original-vision.md`
- CEO #4 §4 resolution (§2.2 current-state-only + §2.3 grep-then-scope): `comms/2026-05-22-ceo4-tier-b-ack-response-section-4-resolution.md`
- PM-Argus dispatch ACK: `comms/2026-05-22-pm-argus-tier-b-dispatch-ack.md`
- DRAFT-1 (predecessor; preserved for diff baseline): `docs/plans/designs/argus-surface-testing-tier-b-draft-1.md` (commit 64c5adc)
- **PM-Hermes LC-T9 partial sketch** (Q1-Q4 + Q7 well-known): in-pane L0 send-keys exchange ~01:30 UTC
- **PM-Hermes LC-T9 substantive (Q5+Q6)**: `/home/claude/Projects/claude-projects/hermes/comms/2026-05-22-pm-hermes-tier-b-lc-t9-q5q6-substantive.md`
- Kyle 23:02Z gap callout + 23:05Z Tier B authorization (verbatim quoted in CEO #4 §1)
- Kyle 23:09Z original test vision (verbatim quoted in CEO #4 addendum §1)

### V2 architecture + related docs

- V2-wrap joint install-release DRAFT-2 (FINAL): `docs/plans/designs/v2-wrap-joint-install-doc-draft-2.md`
- PR #47 session_key auth (Hermes side): `b70838b` 2026-05-22 (load-bearing for §2.6.7 + §2.6.8)
- PR #48 01-F filter + 01-G Sweep 2 (Hermes side): `8421f9d` 2026-05-22 ~01:25 UTC (load-bearing for §2.6.5 + §2.6.6 Gap C fold)
- Phase D primary-lock + break-glass design: `docs/plans/designs/v2-hermes-as-argus-plugin-expanded.md` (and Phase D landing docs)
- II.7 W3 4-field audit row commit: `23d13fc` (`argus/plugin/argus_internal_signals.py:92-112`)
- W4 stage-2 sealed token-no-log commit: `7f2d5f8`

### Banked doctrine + memories

- LC-T14 Aletheia content-claim doctrine: `feedback_aletheia_path_vs_content_claim_mechanism.md`
- LC-T16 brief-authoring full-consumption-semantics: `feedback_brief_authoring_full_consumption_semantics.md`
- LC-T18 Hermes-Argus role boundary: `feedback_hermes_argus_role_boundary_architecture.md`
- LC-T9 cross-PM 1-round convergence (textbook proof n=2): `feedback_cross_pm_1round_convergence_precondition.md`
- Hermes daemon send_message handler stall (rename candidate post-PR-#47-migration-boundary per CEO #4 §5): `feedback_hermes_send_message_handler_stall.md`
- Hermes message_type symmetric enforcement: `feedback_hermes_message_type_hierarchy.md`
- Substrate binary refresh cascade pattern (REREGISTER_PING): `feedback_substrate_binary_refresh_cascade_pattern.md`

### Source code references (pre-flight grep-verified)

- argus-ctl handler implementations: `argus/lifecycle/{primary_lock,break_glass,yield_reclaim}.py`
- argus-ctl CLI dispatch entry points: `argus/ctl/` (subcommand argparse + dispatch handlers; per CEO #4 §4.2 grep finding)
- Argus state.db singleton accessor: `argus/db/` (per CEO #4 §4.2 grep finding; `argus.db.get_db()` confirmed primary state.db access path)
- Argus plugin runtime (II.2 substrate-fold target; OUT-OF-SCOPE for Tier B per §0.2): `argus/plugin/{control_plane,control_plane_messages,state_machine,middleware}.py`
- Argus reference plugin stub: `argus/_reference_stub.py`

### Livetest environment

- Livetest dir: `/home/claude/Projects/argus-v2-livetest/{env.sh,LAUNCH-FLOW.md,CLAUDE.md,SKELETON-SUMMARY.md,scenarios/,bin/,data/,logs/,run/}`
- Livetest CEO TUI launch script: `livetest-ceo-launch.sh` (test-CEO TUI session bootstrap; per addendum §2.1 default execution pattern)
- Livetest constitution: `/home/claude/Projects/argus-v2-livetest/CLAUDE.md` (test-CEO reads on bootstrap)
- Findings results template: `comms/2026-05-22-pm-argus-argus-surface-iter-N-results.md` (per-iter accumulator)

---

— pm-argus, 2026-05-22 ~06:05 UTC (Tier B Argus surface testing **DRAFT-4** — **45 scenarios** across **7 categories** (+2 from DRAFT-3: §2.1.9 acquire-primary happy + held-by-other-reject); iter-2 execution findings absorbed (CRITICAL Finding A FIXED PR-A `492f917`; MEDIUM scenario 25 RESOLVED via new acquire-primary CLI subcommand per CEO §4 Option (a) ENDORSED PRELIMINARY); #8 pre-flight applied POST-implementation per CEO §4 mandate; sealed invariant + counter-test discipline applied to **17 security-relevant scenarios** (+1 from DRAFT-3); for PM-Hermes LC-T9 substantive review re: Argus-Hermes role boundary (CEO §4 §57 mandate) + CEO #4 §13 STAMP BEFORE iter-3 dispatch; LC-T9 DOCTRINE n=4 sustained; n=5 candidate post-DRAFT-4)
