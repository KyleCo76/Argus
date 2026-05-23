# Worker Brief — Tier C Harness §2.1.3 Daemon Discovery (W1)

**Worker ID:** `tier-c-harness-daemon-discovery-w1`
**Class:** Investigation (sonnet 4.6, 200k ctx)
**Estimated wall-clock:** 15–30min (per LC-T13 investigation-multiplier when source-evidence accessible)
**Parent:** pm-argus
**Authority:** CEO #4 §13 STAMP §3 (`/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md`)
**Source design:** Tier C DRAFT-1 §2.1.3 (`/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md`)

---

## §0 — Scope semantics

**This is an INVESTIGATION worker, NOT an implementation worker.**

You inspect existing livetest Hermes daemon code + emit a verdict document. You do NOT patch the daemon. The verdict you emit determines routing:

- **If patch needed** (code change required for N≥10 concurrent sessions) → PM-Argus escalates to PM-Hermes; you exit clean post-verdict.
- **If config-only** (existing daemon supports N≥10 with config tweaks OR documented current cap is acceptable) → PM-Argus authors config-doc via path-a precedent.

## §1 — Investigation questions (answer each in DISCOVERY-VERDICT.md)

1. **Q1:** What is the livetest Hermes daemon's current concurrent-session capacity? Cite the code path that establishes the cap (max connections, ZMQ ROUTER socket limits, SQLite WAL settings, sidecar per-session connection model).
2. **Q2:** Is there any single-session-assumption code path? (e.g., assumes 1 active claimant; assumes 1 TUI; assumes 1 sidecar). Cite specific lines if found.
3. **Q3:** Does N≥10 concurrent sidecar connections to the livetest daemon raise any of: (a) ZMQ socket-limit errors, (b) SQLite WAL contention beyond expected, (c) ROUTER socket identity collision, (d) admin-socket queue overflow?
4. **Q4:** What is the SQLite journal mode + busy_timeout for the daemon's state.db? Cite source.
5. **Q5:** **Verdict:** does §2.7 concurrency stress (N≥10 concurrent argus-ctl + sidecar) require: (a) `PATCH-NEEDED` daemon code change, (b) `CONFIG-ONLY` documented tunables, or (c) `EXISTING-CAP-OK` (current implementation supports N≥10 without changes)?
6. **Q6:** If `PATCH-NEEDED`: scope-describe the patch in 5–15 bullets (which file, which function, what change). PM-Hermes will be the actual author; you scope only.
7. **Q7:** If `CONFIG-ONLY`: provide the exact config-doc text to add to LIVETEST-HARNESS doc (≤500 chars). PM-Argus will fold via path-a.

## §2 — Where to look

Source paths (NOT exhaustive — use grep/glob to find what's actually loaded):

- **Hermes daemon source:** `/home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/` (server.py + agents/admin endpoint modules; note package name is `orchestrator`, binary is `orchestrator-ctl`)
- **Hermes daemon DB layer:** look for state.db schema + connection pool + WAL config (likely under `orchestrator/daemon/` — explore via grep)
- **Livetest daemon startup:** `/home/claude/Projects/argus-v2-livetest/bin/livetest-daemon-start.sh` (any tunables passed at boot)
- **Livetest env vars:** `/home/claude/Projects/argus-v2-livetest/env.sh` (ORCHESTRATOR_AGENT_ENDPOINT + ORCHESTRATOR_ADMIN_ENDPOINT + ORCHESTRATOR_DATA_DIR)
- **Sidecar source:** `/home/claude/Projects/claude-projects/hermes/src/orchestrator/sidecar/` OR sibling module — explore (per-session connection model)

Grep starting points:
- `grep -rn "max_connections\|MAX_CONN\|ROUTER\|HWM" /home/claude/Projects/claude-projects/hermes/src/`
- `grep -rn "journal_mode\|WAL\|busy_timeout" /home/claude/Projects/claude-projects/hermes/src/`
- `grep -rn "register\|REGISTER" /home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon/`

## §3 — Disciplines (carry from Tier B + V2 II-wave)

- **LC-T1:** absolute paths throughout citations (line-number form `file_path:line_number`).
- **LC-T4:** verify any symbol you cite ACTUALLY EXISTS in current source (grep first, then claim).
- **LC-T5:** if you cite schema column names, verify against current schema.
- **LC-T13:** investigation-class scope; sub-15min velocity if source-evidence accessible.
- **LC-T18:** Hermes-Argus boundary awareness — Hermes is messaging core; Argus is router using Hermes plugin substrate. Capacity question is Hermes-domain.
- **A5 SEALED:** NEVER capture session_key/break-glass-token bytes/hash/hex in any evidence (carries to ALL chaos + cross-PM API harness work; trivial-touch here but mandate stands).
- **Strategy 1 dual-prong:** no pytest in worker scope; no fixture-runs — your validation is grep-inspection + reading source, not executing the daemon.

## §4 — Deliverable

**File:** `/home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md`

**Required sections:**

```markdown
# Tier C §2.1.3 Daemon Concurrent-Session Capacity — Discovery Verdict

**Worker:** tier-c-harness-daemon-discovery-w1
**Date:** <ISO>
**Source HEAD:** <git rev-parse HEAD of hermes repo>

## §1 — Q1: Current concurrent-session capacity
<answer + citations>

## §2 — Q2: Single-session-assumption code paths
<answer + citations OR "none found")

## §3 — Q3: N≥10 stress observations (static analysis only; no runtime)
<answer per a/b/c/d>

## §4 — Q4: SQLite tunables
<journal_mode, busy_timeout, citations>

## §5 — Q5: VERDICT
`PATCH-NEEDED` | `CONFIG-ONLY` | `EXISTING-CAP-OK`

## §6 — Q6: Patch scope (if PATCH-NEEDED)
<5–15 bullets OR "N/A">

## §7 — Q7: Config-doc text (if CONFIG-ONLY)
<≤500 chars OR "N/A">

## §8 — Confidence + caveats
<self-assessment>
```

## §5 — §13 surface

When verdict written, surface STATUS_REPORT to pm-argus via:
- **Primary:** `mcp__hermes__send_message(target="pm-argus", message_type="STATUS_REPORT", payload="...")` with 1-line summary + file pointer.
- **Fallback (if Hermes daemon send_message handler stall):** L0 file-pointer send-keys to `claude:pm-argus`: `#SEND-KEYS pm-argus §2.1.3 discovery complete; verdict=<VERDICT>; Read /home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md`

After STATUS_REPORT trace_id confirmed, you may `exit` (Tier B banked: worker post-§13 lingering DOCTRINE — PM may send explicit `exit` if you linger).

## §6 — Out of scope

- Do NOT modify any source in `/home/claude/Projects/kyle-projects/hermes/`.
- Do NOT execute the livetest daemon to test (this is static-analysis only).
- Do NOT author the actual patch (PM-Hermes scope if PATCH-NEEDED).
- Do NOT spawn child agents.

## §7 — Pre-flight (step 1a, before any tool use)

```bash
# Verify hermes repo exists + readable (package name 'orchestrator', not 'hermes')
test -d /home/claude/Projects/claude-projects/hermes/src/orchestrator/daemon && \
test -d /home/claude/Projects/argus-v2-livetest/bin && \
echo "PRE-FLIGHT OK"
```

If pre-flight fails: STATUS_REPORT to pm-argus with the error + exit.
