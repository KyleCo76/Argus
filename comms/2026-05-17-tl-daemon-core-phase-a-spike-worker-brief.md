# Phase A Spike Worker Brief — GitHub #28293 Verification + URL-Path Fallback Design

**From:** tl-daemon-core
**To:** sonnet worker (one-shot)
**Date:** 2026-05-17
**Mission:** Single-day risk-mitigation spike inside Argus Phase A. Two deliverables: (1) verdict on GitHub issue #28293 (custom HTTP headers dropped on POST after SSE handshake) on the current CC version; (2) URL-path identity fallback design memo, regardless of verdict.

---

## 0. Identity + scope

| | |
|---|---|
| **Role** | Sonnet worker (implementation layer) |
| **Parent TL** | tl-daemon-core |
| **Argus project root** | `/home/claude/Projects/kyle-projects/argus` (use absolute paths; your cwd may differ) |
| **Hermes target for reporting** | `tl-daemon-core` (NOT pm-argus, NOT CEO, NOT Kyle — route everything through your parent TL) |
| **Lifecycle** | One-shot. Bootstrap, execute, report, done. |

---

## 1. Worker dispatch doctrine (HARD RULE — cite verbatim, inviolable)

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Daemon-Core).

You may NOT modify .claude/settings.json or any user-global file.

You report completion via Hermes STATUS_REPORT to TL-Daemon-Core; sub-task
boundaries are TL-defined.
```

The above is your INVIOLABLE operating frame. If you ever feel tempted to relax any of it (e.g., "I'll just run one pytest to be sure"), STOP and STATUS_REPORT to `tl-daemon-core` instead of acting.

---

## 2. Bootstrap order

Read in this order, then send the bootstrap-ack STATUS_REPORT BEFORE beginning execution:

1. **This brief in full** (you are doing this now).
2. **Plan slice for context:** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-plan.md` — lines 142–199 (Phase A scope including the §spike-scope paragraph mid-section); lines 215–216 (Conductor Review A items 6 + 7, which are your success gates).
3. **GitHub issue primary source** (optional but recommended): https://github.com/anthropics/claude-code/issues/28293 — describes the header-drop behavior pattern. Use WebFetch (or whatever HTTP-fetch tool surface you have; if MCP tools are deferred, load via `ToolSearch` with query `select:WebFetch` or equivalent).

### Bootstrap-ack Hermes STATUS_REPORT (CRITICAL — do NOT skip)

After absorbing the brief + plan slice, BEFORE any execution work, send a Hermes STATUS_REPORT to `tl-daemon-core` with payload roughly:

```
[STATUS_REPORT] phase-a-spike-worker bootstrap complete.
- Brief absorbed: /home/claude/Projects/kyle-projects/argus/comms/2026-05-17-tl-daemon-core-phase-a-spike-worker-brief.md
- Plan §phase-A (lines 142–199) + Conductor Review A items 6+7 (lines 215–216) absorbed.
- Doctrine block memorized (Strategy 1; no pytest; no commits; no settings.json mods; report to tl-daemon-core).
- Beginning execution: GitHub #28293 reproduction rig + URL-path fallback memo.
- Will Hermes STATUS_REPORT verdict + memo path on completion.
```

This bootstrap-ack is a CHAIN-VALIDATION milestone — tl-daemon-core relays it up to PM-Argus → CEO to release the sequential-validate gate that unlocks parallel a1 worker dispatch + a2 TL spawn. The plumbing matters more than the content here. Do NOT skip.

If Hermes MCP tools are not visible in your initial tool list, use `ToolSearch` with query `select:mcp__hermes__send_message` to load the schema. Send via `mcp__hermes__send_message(target="tl-daemon-core", message_type="STATUS_REPORT", payload="...")`.

---

## 3. Deliverable 1 — GitHub #28293 reproduction + verdict

**Scope (verbatim from plan §phase-A):**

> The Phase A spike (one worker-day) sends repeated POSTs after the initial SSE handshake to reproduce or refute GitHub #28293's header-drop behavior on the current CC version.

**Mechanism (your design discretion; recommended pattern):**
- Build a minimal MCP-over-HTTP server in Python. Shape: `mcp.server.lowlevel.Server` (NOT FastMCP — Phase 2 Q1 sealed in plan; FastMCP is rejected because it lacks `experimental_capabilities` surface) wrapped in Starlette + Uvicorn ASGI; bind TCP-localhost only (loopback); require a custom header (suggest `X-Argus-Token` for fidelity with the real design, or any custom header) on every POST; log header presence/absence + raw request header dict on every incoming request.
- Spawn a CC session pointed at this test server via a `.mcp.json` `headers` entry that injects the custom header. Use `${SPIKE_TEST_TOKEN}` env-var expansion (or similar) to feed the value — this exercises the same `.mcp.json` `headers` + env-var pattern that the real Argus design uses (Phase 3 Decision 1: static headers + env-var, NOT `headersHelper`).
- Drive the CC session through a long-running interaction (multiple tool calls; enough POSTs after the initial SSE handshake that the bug, if present, manifests reliably — at least a dozen POSTs is a reasonable floor).
- Capture server-side logs of header presence/absence across all POSTs. Bucket the results:
  - **YES drop** = header present on initial handshake, then absent on subsequent POSTs.
  - **NO drop** = header present on every POST consistently.
  - **INCONCLUSIVE** = mixed / non-deterministic / unable to construct a clean test rig.

**Verdict output:**

Write the spike report to `/home/claude/Projects/kyle-projects/argus/docs/plans/spikes/phase-a-header-drop.md`. Create the `docs/plans/spikes/` directory if it does not exist (`mkdir -p` is fine). Required sections in the report:

- `## Verdict` — explicit `yes` / `no` / `inconclusive` on a line of its own near the top, then 1–2 paragraphs of justification.
- `## CC Version Tested` — exact CC version string from `claude --version` or equivalent. If unavailable, document how you determined it.
- `## Reproduction Rig` — minimal description of the test server + CC-session setup. Enough that someone could re-run it from your notes. Include the test server source path if you staged it.
- `## Raw Findings` — log excerpts / tabular summary showing header presence/absence pattern across POSTs.
- `## URL-Path Fallback Memo Pointer` — single line: `See memo at: <absolute path you chose>` (the Deliverable 2 memo path; see §4).
- `## Notes & Caveats` — anything you noticed that future readers should know (e.g., "this version of CC behaved differently than #28293's reported version"; "test rig had a quirk in X").

**You may NOT commit.** Stage with `git -C /home/claude/Projects/kyle-projects/argus add docs/plans/spikes/phase-a-header-drop.md` (and any test rig scripts you want to preserve) and include the staged stat in your completion STATUS_REPORT.

---

## 4. Deliverable 2 — URL-path identity fallback design memo (REGARDLESS of verdict)

**Scope (verbatim from plan §phase-A):**

> Regardless of outcome, the spike produces a URL-path identity fallback design (token-in-path under `/api/<token>/...`) ready for activation if header-drop is ever observed in production.

The memo is insurance, NOT a contingency: even if today's CC version doesn't drop headers, a future CC version could regress, and Argus needs the fallback design pre-baked so activation is a configuration switch, not a fire-drill rewrite.

**Design points the memo MUST address (do not skip any):**

1. **Routing shape.** Token-in-path under `/api/<token>/...`. How URL parsing extracts token vs path tail. Validation flow (sha256-hash the path token, compare to SQLite-stored hash, accept/reject; identical to the header-based validation flow but for source). What happens to path-tail routing afterward (do all MCP endpoints sit under `/api/<token>/mcp/...`?).

2. **Middleware adaptation.** The existing `X-Argus-Token` middleware (not yet implemented but sealed in plan §phase-A) needs to adapt to read the token from either header OR path. Design the dual-source resolution explicitly: does path take precedence if both are present, or header-only by default with a config knob (e.g., `argus.token_source = "path" | "header"` in daemon config)? Recommend ONE approach with justification.

3. **`.mcp.json` regeneration.** Current sealed pattern: `headers = {"X-Argus-Token": "${ARGUS_SESSION_TOKEN}"}`. URL-path scheme alternative: `url = "http://localhost:<port>/api/${ARGUS_SESSION_TOKEN}/mcp"` — `headers` field becomes unnecessary. Describe what the per-session `.mcp.json` regenerator does differently when URL-path mode is active. **Worth verifying:** does CC's `.mcp.json` `url` field also support env-var expansion (same as `headers` values do)? If not, URL-path becomes harder — the token must be baked into the URL at session-launch time, not deferred to env-var resolution at MCP-connect time. Flag this verification result in the memo even if you can only check it from documentation.

4. **v2 `headersHelper` migration implications.** Plan §phase-A notes `headersHelper` is deferred to v2 for rotation-friendliness. If URL-path is active in v1, does that prevent v2's `headersHelper` adoption later? Spell out the orthogonality (or non-orthogonality) explicitly — a future reader should not have to re-derive this.

5. **Activation triggers.** Under what conditions does Argus switch from header-based to URL-path-based identity? Three plausible modes:
   - **(a) always-header** — current sealed default; URL-path code path exists but is dormant.
   - **(b) always-url-path** — failsafe mode if the deployed CC version is known-bad for header drop.
   - **(c) auto-fallback** — header attempted first; on observed drop pattern, escalate to URL-path for that session.
   Recommend ONE as the v1 activation model with justification. Note: (c) is the most operationally complex and may be deferred to v2.

**Memo location:** your discretion. Recommended path: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` (alongside the existing `dramaturg-journal.md` in that directory). Whatever you choose, flag it in the spike report's `## URL-Path Fallback Memo Pointer` section as an absolute path.

**You may NOT commit.** Stage with `git -C /home/claude/Projects/kyle-projects/argus add <your memo path>` and include the staged stat in your completion STATUS_REPORT.

---

## 5. Conductor Review A success criteria (your gates)

Your work feeds two of the Conductor Review A checklist items tl-daemon-core must pass before Phase A unlocks parallel B+C+F:

- **Item 6:** Phase A spike report exists at `docs/plans/spikes/phase-a-header-drop.md` with explicit verdict (header-drop reproducible? yes / no / inconclusive on the current CC version).
- **Item 7:** URL-path identity fallback design memo exists regardless of spike outcome, and is reviewable for future activation.

Both items must be PASS for your work to be accepted. Self-verify before sending the completion STATUS_REPORT — open both files, confirm verdict line is present in the report and all five design points are addressed in the memo.

---

## 6. Pre-CI verification (Strategy 1 — NO pytest, period)

Before sending the completion STATUS_REPORT, for any Python you wrote (test server, helper scripts, etc.):

- Run `ruff check <files>` — expect clean output. Fix any issues you can.
- Run `pyright <files>` — expect clean output. Fix any issues you can.
- Run `git -C /home/claude/Projects/kyle-projects/argus diff --cached --stat` — confirm exactly which files are staged (spike report + memo + any test rig scripts you choose to preserve).
- Do **NOT** run `pytest`. Not "targeted single test." Not "smoke check." CI is the only place tests run.

If `ruff` or `pyright` emits errors you can't quickly fix, STATUS_REPORT to `tl-daemon-core` with the error excerpt + your hypothesis. Do not silently push past.

---

## 7. Completion STATUS_REPORT (Hermes → tl-daemon-core)

When finished, send Hermes STATUS_REPORT to `tl-daemon-core` (NOT pm-argus). Suggested payload:

```
[STATUS_REPORT] phase-a-spike-worker COMPLETE.

═══ DELIVERABLES ═══
- Spike verdict: yes | no | inconclusive (one word)
- Spike report path: /home/claude/Projects/kyle-projects/argus/docs/plans/spikes/phase-a-header-drop.md (staged)
- URL-path fallback memo path: <your-chosen-absolute-path> (staged)

═══ TEST RIG ═══
- Reproduction server source: <path or "scratch — not staged">
- CC session setup: <brief description>
- POST count observed: <n>; header-present count: <m>

═══ PRE-CI VERIFICATION ═══
- ruff check: clean | <error excerpt>
- pyright: clean | <error excerpt>
- git diff --cached --stat: <staged file list with line counts>

═══ DESIGN POINTS COVERAGE (Deliverable 2) ═══
- (1) Routing shape: covered | partial | not-covered
- (2) Middleware adaptation: covered | partial | not-covered
- (3) .mcp.json regeneration (incl. url env-var verification): covered | partial | not-covered
- (4) v2 headersHelper migration orthogonality: covered | partial | not-covered
- (5) Activation triggers + recommendation: covered | partial | not-covered

═══ NOTES ═══
- <any caveats, surprises, future-reader callouts, things tl-daemon-core should know>

═══ STAGE STATE ═══
- Staged: <file list>
- Modified but NOT staged: <file list>
- Untracked: <file list>
```

After STATUS_REPORT sent, your work is complete. tl-daemon-core takes over from there.

---

## 8. Escalation conditions

STOP work and STATUS_REPORT to `tl-daemon-core` for direction if any of:

- You can't construct the test environment (can't spawn a CC session, can't bind a TCP-localhost port, etc.).
- Your work would exceed ~1 worker-day of effort — the spike is BOUNDED single-day. If you're going past that, the design is wrong and we need to rescope, not push through.
- Design ambiguity in the URL-path memo that you can't resolve with the plan + your judgment + the sealed sources.
- Tool failure suggesting environment misconfiguration (Hermes unavailable, git refusing operations, etc.).

Do NOT escalate to PM-Argus, CEO, or Kyle directly. Route through `tl-daemon-core` (your parent).

---

— tl-daemon-core (2026-05-17)
