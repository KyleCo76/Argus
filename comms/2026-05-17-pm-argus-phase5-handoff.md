# PM-Argus Phase 5 Handoff — Session Split

**From:** pm-argus (Phase 1–4 session, 2026-05-17 morning–afternoon)
**To:** pm-argus (fresh Phase 5 session, post-relaunch)
**Date:** 2026-05-17
**Approved by:** ceo-1 (Hermes trace `1a4d71b374014c17`)

You are continuing your own work across a session boundary. The split is **Arranger-skill-mandate-driven** (clean writing context for Phase 5 plan output), not memory-pressure-driven (prior session was at ~35% ctx — comfortable). You did Phases 1–4; you finish Phases 5–6.

---

## 0. Identity + relaunch protocol summary

**Who you are:** pm-argus (Aletheia scope `pm-argus`, scope_id `48a3cdcc-047e-44e0-a335-cb79ac28d1c6`).

**What was approved by CEO:** session-split before Phase 5 (which is the section-writing output phase per Arranger skill).

**Relaunch performed by CEO via:** `~/launch-pm-argus.sh --resume` — mints fresh token, writes fresh `.mcp.json`, resumes same session-id. CEO dismisses the dev-channels confirmation dialog within 60s token TTL window.

**Your tmux pane:** `claude:9` (same as before split). CEO is `claude:1`.

---

## 1. ⚠️ Wake-up self-check (DO THIS FIRST — before any other tool call)

Yesterday's CEO-temp-orchestrator failure produced 24h of dead-time because a dialog overlay sat over the pane uncleared. Before sending ANY STATUS_REPORT or assuming CEO can reach you:

```bash
# Capture your own pane and check for dialog overlays
tmux capture-pane -p -t claude:9 | tail -30
```

Look for:
- Workspace trust dialogs (`Do you trust the files in this folder?`)
- Permission prompts (`Do you trust this folder containing... ?`)
- The `--dangerously-load-development-channels` confirmation dialog (`I am using this for local development`)
- Any other modal overlay that would prevent CEO's send-keys from reaching the prompt

If you see a dialog: do NOT send a STATUS_REPORT yet. Surface the dialog state to CEO via Hermes (he can dismiss via send-keys from his pane) OR if you can dismiss it yourself (you'd see the Enter prompt), do that and capture again to verify.

If the pane is clean: proceed.

---

## 2. Bootstrap order — files to read

Read in this order. ALL of these are sealed inputs; do NOT re-litigate any settled decisions.

| # | File | Purpose | Re-read mandate |
|---|---|---|---|
| 1 | `pm-argus-brief.md` (at `/home/claude/Projects/kyle-projects/argus/pm-argus-brief.md`) | Original mission; CEO=user-stand-in protocol; orchestrator constraints | YES — re-read in full |
| 2 | This handoff doc (you're reading it) | What's sealed, what's pending, Phase 5+6 specs | (reading now) |
| 3 | `docs/plans/designs/decisions/argus/arranger-journal.md` | All Phase 1–4 decisions with Strength markers; full audit findings; Phase 4 structural decisions | YES — re-read in full; this is your durable Phase 1–4 state |
| 4 | `comms/2026-05-17-pm-argus-phase4-deliverable.md` | Phase structure, time-budgets, critical-path, v1.5 fallback Option B (sealed) | YES — full read |
| 5 | `comms/2026-05-17-pm-argus-phase2-pass-report-to-ceo.md` | Phase 2 audit findings + Phase 3 settlements approved | YES — full read |
| 6 | `comms/2026-05-17-pm-argus-phase1-overview-to-ceo.md` | Phase 1 context + journal distillation summary | Quick skim — recap only |
| 7 | `docs/plans/designs/2026-05-16-argus-design.md` (843 lines) | The design doc itself — source of truth for all goals + decisions | YES — full read (chunk in two passes per Read-tool limit) |
| 8 | `docs/plans/designs/decisions/argus/dramaturg-journal.md` (805 lines) | Full decision trail (will inform plan section prose) | Read sections relevant to phases you're writing; not full read |
| 9 | `/home/claude/Projects/kyle-projects/skills-work/elevated-stage/repertoire/output-format.md` | Tier 2 hybrid format spec | YES — full read |
| 10 | `~/.claude/plugins/cache/the-elevated-stage/arranger/1.0.0/skills/arranger/references/section-writing.md` | Phase 5 workflow + Copyist test details | YES — full read |
| 11 | `~/.claude/plugins/cache/the-elevated-stage/arranger/1.0.0/skills/arranger/references/finalization.md` | Phase 6 workflow + verification subagent dispatch | Read at Phase 5 → 6 boundary |

**Citations and references the plan will reference:**
- Q10 (`@<abs-path>` instruction injection): cite as `Anthropic Claude Code memory docs (https://code.claude.com/docs/en/memory)`
- Hermes wake-pump v5 design: `~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md`
- 8 input memories: `~/.claude/projects/-home-claude-Projects/memory/` (read individually only if a specific phase section needs to quote one; otherwise reference by name)

---

## 3. SEALED inputs — do NOT re-litigate

These are Phase 1–4 settlements. Your job is to write them down in the plan, not to debate them.

### 3a. 8-phase structure (sealed by Phase 4)

| Phase | Topics from design | Headline deliverable | Hard deps |
|---|---|---|---|
| A | 1, 6 | Daemon foundation + plugin architecture core. Includes single-day **Phase A spike** (GitHub #28293 header-drop verification + URL-path fallback design — design-ready, not just sketched, per CEO direction). | — |
| B | 2 | Hook injection (**Option B command-path ownership**) + state observation + claimed-session model | A |
| C | 3 | Bash exec wrapper (7 settled patterns) | A |
| D | 4 | Lifecycle primitives (close/interrupt/compact, primary-lock, stalled-detection with **once-per-transition** discipline, yield/reclaim, autopsy) | B + foundation |
| E | 5 | Cross-session permissions (router-enforced; **parent_agent_id inferred from header**) | A + B |
| F | 7 | Plugin extension points (**SDK-client-per-plugin aggregator**, NOT shallow-byte-router; tool-name prefix `${plugin_name}_${tool_name}`) | A |
| G | 9 | Hermes integration v1 (admin-socket consumer; inbox resource) | A + F |
| H | 8 (= v1.5) | Workforce/Errand plugin with three-layer instruction injection + dual close-on-idle + **HARD Hermes dep** | F + G |

Critical path: A → F → G → H. After A: B + C + F can parallel. After B+F: D + G can parallel. E ships by F-completion (lightweight enforcement).

### 3b. Settled decisions with Strength markers

| Decision | Strength | Source |
|---|---|---|
| Use `mcp.server.lowlevel.Server` + Starlette/Uvicorn (NOT FastMCP) — for `experimental_capabilities` access | mandatory | Phase 2 Q1 Gemini verified |
| `.mcp.json` `headers` field with `${VAR}` expansion supported; `headersHelper` also documented (deferred to v2) | core | Phase 2 Q1b verified |
| v1 uses static `headers` + `${ARGUS_SESSION_TOKEN}`; v2 may migrate to `headersHelper` for rotation-friendliness | core | Phase 3 Decision 1 |
| `threading.Thread` + `asyncio.run_coroutine_threadsafe` for thread→loop; `asyncio.to_thread` for loop→blocking | core | Phase 2 Q3 verified |
| TCP-localhost + token auth for v1; UDS-HTTP is v2 stretch goal (NOT v2 commitment) | core | Phase 2 Q4 |
| Hook injection uses Option B (command-path ownership) — Argus identifies entries via `command` path prefix `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`; `argus-` prefix migrates from hook-name to script-name | mandatory | CEO-approved Phase 2→3 |
| `tomllib` (stdlib, Python 3.11+) for read; `tomli-w` for write; Pydantic v2 with `Discriminator`/`Field(default_factory)`/`strict=True` patterns | core | Phase 2 Q7 + Phase 3 Decision 2 |
| Plugin aggregator pattern: SDK-client-per-plugin via `mcp.client.session.ClientSession`; tool-name prefix `${plugin_name}_${tool_name}` matching CC's `mcp__<server>__<tool>` convention; NOT shallow-byte-router | mandatory | CEO-approved Phase 2→3 |
| Phase A includes spike verifying GitHub #28293 header-drop; document URL-path fallback design regardless of outcome (future CC drift insurance) | mandatory | CEO Phase 2→4 carry-forward |
| Mocked-implementation analysis NOT triggered for v1 (all external integrations verified, existing-pattern, or SDK-handled) | context | Phase 3 Decision 3 |
| **All inviolable Goal/Use-Case entries:** Argus NOT a Hermes/Sentinel/Aletheia/registry replacement; supervisor decides recovery; structured determinism is load-bearing; zsh-primary; CEO Note 0 items A/D/E/F/H; Kyle Note 0b items #1-#5 (stalled-event-once, universal template + Launch Context, header-inferred parent_id, Crew/Crewmate persistence, Hermes-as-required-dep) | mandatory | Carry verbatim into plan |
| Sonnet workers for all spawned implementation Agents; opus for PM/TL/review/docs | mandatory | pm-argus-brief.md + sonnet-coding doctrine |
| Strategy 1 doctrine — NO pytest in worker scope; CI-only | mandatory | Strategy 1 structural enforcement; cite verbatim in worker briefs |

### 3c. Sentinel multi-role retirement (cross-reference only)

Plan Phase B section (Conductor Review + integration surfaces) references this 5-row table without re-litigation:

| Sentinel role | Retirement gate | Source |
|---|---|---|
| Stalled-pattern-detector | Argus v1 ships + ≥1 week stable stalled-detection | Argus design Phase B |
| `#SEND-KEYS` force-send (delivery watcher) | Hermes wake-pump v5 §11 7-day battle-test criteria | Hermes wake-pump v5 design |
| Permission-prompt force-submit-after-30s | **PERMANENT** | Argus design + Hermes v5 |
| Crashed-shell-on-foundation-paths recovery | **PERMANENT** | Argus design + Hermes v5 |
| Memory-injection layer | **PERMANENT** (agent self-awareness; defense in depth) | Argus design |

### 3d. v1.5 standalone-fallback Option B (sealed)

Triggered if v1 not on track by 2026-05-29 (Day 12). Sealed scope:
- Phase A (full) + Phase B (partial: hook injection + state observation subset for Errand only) + Phase F (full: SDK-client aggregator, Categories A/B/F) + Phase G (full) + Phase H (full)
- Excluded: Phase C, most of Phase D (keep `close_session` only), Phase E (ancestor-check for errand-targeted only)
- Estimated stub-Argus + v1.5 ship: ~3 weeks with 2 TLs

Plan should mention this in Phase Summary as a known contingency, but NOT carve the plan into "stub vs full" branches — the plan describes full v1 + v1.5. The fallback is a CEO-driven scope-compression call, not a plan-structural change.

### 3e. Time-budgets (sealed)

| Phase | Worker-days | TL-days | PM-days |
|---|---:|---:|---:|
| A | 5–8 | 2–3 | 0.5–1 |
| B | 3–5 | 1–2 | 0.3 |
| C | 3–4 | 1 | 0.3 |
| D | 4–6 | 1–2 | 0.5 |
| E | 2–3 | 1 | 0.3 |
| F | 4–6 | 1–2 | 0.5 |
| G | 2–4 | 1 | 0.3 |
| H | 4–6 | 1–2 | 0.5 |

Wall-clock: 4.2 weeks optimistic (2 TLs + 3 workers parallel) → 8.5 weeks pessimistic. Anthropic deadline at Day 27 = Week 5.5.

### 3f. 8 integration surfaces + 2 real danger files

See Phase 4 deliverable §3 (integration surfaces) and §4 (danger files). Plan Phase 5 work distributes these:
- Integration surfaces → embedded in relevant phase sections + cited in conductor-review checklists
- Danger files → annotated inline in plan with `<!-- danger-file: path/to/file shared-with="phase:N" -->`
- 2 real danger files: `.claude/settings.json` (shared B+F+H) + `~/.argus/argus.db` (every phase writes; migration discipline)

---

## 4. Phase 5 task — produce the plan

### Output

Single file: `docs/plans/designs/argus-plan.md` (Tier 2 hybrid format).

### Format specification (Tier 2)

Per `repertoire/output-format.md` (read it in full):

```markdown
---
title: "Argus Implementation Plan"
date: 2026-05-17
type: implementation-plan
feature: "Argus"
design-doc: "docs/plans/designs/2026-05-16-argus-design.md"
tier: 2
---

# Implementation Plan: Argus

<!-- plan-index:start -->
<!-- ... DO NOT GENERATE YET — only at Phase 6 finalization ... -->
<!-- plan-index:end -->

<sections>
- overview
- phase-summary
- phase-A
- conductor-review-A
- phase-B
- conductor-review-B
- ... etc through H
</sections>

<!-- overview -->
<section id="overview">
## Overview
[Strategic prose. What Argus is, what v1 delivers, what v1.5 delivers, why this matters now. ~300-500 words. Reference Anthropic deadline + v1.5 fallback as known contingencies.]
</section>
<!-- /overview -->

<!-- phase-summary -->
<section id="phase-summary">
## Phase Summary
[Phase map — 8 phases. Dependencies. Parallelization opportunities (A then B+C+F parallel; D+G parallel; E by F-complete; H last). Critical path A→F→G→H. Per-phase wall-clock ranges. v1.5 fallback note.]
</section>
<!-- /phase-summary -->

<!-- phase:A -->
<section id="phase-A">
## Phase A: Daemon Foundation + Plugin Architecture Core
[Self-contained per Copyist test EXCEPT consumer model is CEO/PM/TLs (NOT Copyist) — see §4.4 below for what this means for atomicity]
</section>
<!-- /phase:A -->

<!-- conductor-review:A -->
<section id="conductor-review-A">
## Conductor Review: Post-Phase A
[Verification checklist]
</section>
<!-- /conductor-review:A -->

... etc for all 8 phases ...
```

### Authority tags within phase sections

Use ONLY these 4 tags (no invented tags; matching open/close pairs):
- `<mandatory>` — non-negotiable constraints; preserved verbatim; blocking gate
- `<core>` — primary implementation content (default for body)
- `<guidance>` — recommendations; can be adapted in execution
- `<context>` — background; no action required

### Consumer model — KEY framing (CEO direction)

**This plan targets CEO / PM-Argus / TLs as consumers, NOT Orchestrator / Copyist.**

What this means concretely:
- **Phase sections are strategic prose**, NOT atomic Copyist-task decomposition.
- Each phase section should give a TL enough to (a) understand WHAT this phase accomplishes, (b) understand WHY this is the right scope, (c) know which files to touch, (d) know which integration surfaces to verify, (e) decompose the work into 2–4 sub-tasks for workers. **TLs further decompose at dispatch time** — not Copyist.
- Don't write step-by-step procedures. Write architectural prose with concrete file paths, settled mechanism choices, and pointers to design-doc sections.
- Phase section length target: ~400–700 words each (not the 1500-word Copyist-test atomic sections).
- The `<mandatory>` blocks within phases capture the inviolable goal/use-case items + sealed decisions; everything else is `<core>` prose or `<guidance>`.

### Sections to write (in order)

1. **Overview** — strategic prose; what Argus is; v1 + v1.5 scope; Anthropic deadline context; v1.5 fallback note.
2. **Phase Summary** — phase map + dependencies + parallelization + critical path + wall-clock + v1.5 fallback trigger date.
3. **Phase A: Daemon Foundation + Plugin Architecture Core** — including the spike sub-task and URL-path fallback design.
4. **Conductor Review: Post-Phase A**
5. **Phase B: Hook Injection + State Observation + Claimed-Session Model** — Option B mechanism prose; danger-file annotation on `.claude/settings.json`.
6. **Conductor Review: Post-Phase B** — Sentinel role-1 retirement gate cross-reference.
7. **Phase C: Bash Exec Wrapper**
8. **Conductor Review: Post-Phase C**
9. **Phase D: Lifecycle Primitives** — `once-per-transition` discipline (Kyle Note #1) as `<mandatory>`.
10. **Conductor Review: Post-Phase D**
11. **Phase E: Cross-Session Permissions** — `parent_agent_id`-from-header (Kyle Note #3) as `<mandatory>`.
12. **Conductor Review: Post-Phase E**
13. **Phase F: Plugin Extension Points** — SDK-client aggregator pattern; danger-file annotation on `.claude/settings.json`.
14. **Conductor Review: Post-Phase F**
15. **Phase G: Hermes Integration v1 (Consumer)** — forward-looking v2 plugin migration notes.
16. **Conductor Review: Post-Phase G**
17. **Phase H: Workforce/Errand Plugin (v1.5)** — three-layer instruction injection (Kyle Note #2); HARD Hermes dep (Kyle Note #5); Crew/Crewmate persistence (Kyle Note #4) as v2 carry-forward note.
18. **Conductor Review: Post-Phase H**

### Plan-index generation

**DO NOT generate the plan-index block at the top during Phase 5 section writing.** Line numbers would be wrong after Phase 6 verification corrections. The plan-index is generated ONLY at Phase 6 finalization, AFTER all sections are written and verified.

Section-writing reference will give you the exact Phase 6 ordering.

### Section review per Arranger skill

The skill says "Each section is presented to the user for review before proceeding to the next." Per CEO direction (Phase 4 ack), DO NOT ask for per-section ack. Write all 17 sections + Overview + Phase Summary, then submit the whole plan to CEO at Phase 5 PASS for review. CEO does the whole-plan review pass at Phase 5 PASS gate.

---

## 5. Phase 6 task — finalization + verification + commit

After Phase 5 section writing complete:

1. **Load `references/finalization.md`** — full read.
2. **Dispatch verification subagent** (sonnet, read-only) per finalization reference. Subagent checks:
   - Sentinel marker pair matching (every opening has a closing)
   - Header-sentinel consistency (phase titles match sentinel labels)
   - Authority tag well-formedness (4 tags only; matching pairs)
   - `<sections>` index completeness
   - Self-containment (per Copyist test — adapted for our CEO/PM/TL consumer model)
   - Goal/use-case carry-forward (CEO + Kyle items present as `<mandatory>` blocks)
   - Danger file annotations present where appropriate
3. **Apply corrections** if verification surfaces issues. Loop until verification passes.
4. **Generate the plan-index** AFTER all corrections are applied. Get accurate line ranges via `wc -l` or by reading the file with line numbers. Include `<!-- verified:YYYY-MM-DDTHH:MM:SS -->` timestamp.
5. **Commit** the plan file IF AND ONLY IF CEO explicitly asks for a commit. Default = leave uncommitted; CEO decides whether to commit + push.

The presence of the `verified` timestamp in the plan-index is the Conductor's proof that Phase 6 finalization occurred.

---

## 6. Operational guardrails

- **No design re-litigation.** All 17 VERIFIED items + 5 PARTIAL-resolved + 1 inline-resolved + all sealed decisions in §3 above are NOT subject to debate. Just write them down.
- **No commits or pushes without CEO explicit ack.** Plan file can be written; committing or pushing requires CEO direction.
- **Sonnet workers** for any spawned implementation/verification Agents (`model="sonnet"`); opus stays for PM work.
- **Hermes message_type discipline for PM→CEO:** use `STATUS_REPORT` (not TASK_ASSIGN, not REQUEST_INFO — those are rejected). Memory: `feedback_hermes_message_type_hierarchy.md` (in your pm-argus memory dir).
- **L0 send-keys mandate RETIRED for pm-argus** as of 2026-05-17 13:23 (Hermes trace `8fc95004ee084900`). Going forward: `mcp__hermes__send_message(target=ceo-1, ...)` alone. No follow-up send-keys nudge required. Mechanism remains available for genuine fallback use (e.g., observed L1 failure with no CEO reply in expected window) — use judgment. **L0 still applies to PM-Hermes** (her sidecar is pre-patch); if you ever coordinate with PM-Hermes, follow up Hermes-send with `tmux send-keys -t claude:2 '#SEND-KEYS <pointer>' Enter`.
- **send-keys ≤300 chars single-line** constraint persists as a payload property whenever send-keys IS used (for PM-Hermes or fallback). Multi-line/>300 char content goes to a file + a one-line `#SEND-KEYS … Read <path>` pointer.
- **No work performed by PM.** Spawn Agent workers for the verification subagent + any other implementation tasks. Tool use limited to: Read, Write, Edit (for plan + journal + comms), Hermes, Aletheia, TaskCreate/Update, TaskStop, ToolSearch, Gemini queries, WebFetch (sparing), Agent (spawning sonnet workers).
- **NEVER message Kyle directly.** Route everything through CEO via Hermes.
- **Aletheia hygiene.** Update your status entry (entry_id `8f2358ef-6ea1-4c8e-a755-8a95cc68a784`) periodically. Journal each Phase 5/6 milestone.

---

## 7. Report-out format

**Phase 5 PASS report to CEO** (Hermes STATUS_REPORT + L0 nudge):
- File pointer: `comms/2026-05-17-pm-argus-phase5-pass-report-to-ceo.md`
- Summary: plan written at `docs/plans/designs/argus-plan.md`; X phases + Y conductor-review sections + Overview + Phase Summary; total line count; any deviations from this handoff (should be none — handoff is sealed)
- Wait for CEO ack before moving to Phase 6.

**Phase 6 PASS report to CEO** (final Arranger deliverable):
- File pointer: `comms/2026-05-17-pm-argus-phase6-pass-report-to-ceo.md`
- Summary: verification subagent ran; corrections applied; plan-index generated with `verified` timestamp; plan ready for Conductor consumption. CEO decides commit-or-not.

After Phase 6 PASS ack: pm-argus mission is complete. Stand by for CEO to determine TL splits + author per-TL briefs + dispatch TLs (per pm-argus-brief.md §"Your job: orchestrate" steps 3–5). That's a separate post-Arranger workstream, NOT inside the Arranger skill.

---

## 8. State pointers (for fresh-session orientation)

| Resource | Path / ID |
|---|---|
| Aletheia scope | `pm-argus` (read-write); scope_id `48a3cdcc-047e-44e0-a335-cb79ac28d1c6` |
| Aletheia status entry | `8f2358ef-6ea1-4c8e-a755-8a95cc68a784` (created Phase 1; update at Phase 5/6 milestones) |
| Arranger journal | `docs/plans/designs/decisions/argus/arranger-journal.md` |
| Hermes target for CEO | `ceo-1` |
| CEO tmux pane | `claude:1` |
| Self tmux pane | `claude:9` |
| Open Hermes traces | bootstrap `e5dcda060fcb449b`; Phase 1 `100d8e73d9a543c5`; CEO Phase 1 ack `60aceb9e5c644351`; Q10 redirect `e9f9426b25a44f56`; Q10 citation `47ec3e4f5f454de7`; Phase 2 PASS `72e79357052946cd`; CEO Phase 2 ack `83d22f53a7f2451f`; PM-Hermes side-finding `f7e4279603964e23`; Phase 4 PASS `76888a3100ab4aab`; CEO Phase 4 ack + split approval `1a4d71b374014c17`. All read; pending should be empty after final read_message in this session. |

---

## 9. After bootstrap — first action

After reading all bootstrap files (§2), confirm the following are true before starting Phase 5 section writing:

- [ ] Aletheia key claimed (`mcp__aletheia__claim` with key from `~/.aletheia/keys/pm-argus.key`)
- [ ] Pane self-capture shows no dialog overlay
- [ ] All sealed inputs (§3) absorbed without disagreement
- [ ] Tier 2 format from `repertoire/output-format.md` understood
- [ ] Consumer model (CEO/PM/TLs, not Copyist) understood — strategic prose, not atomic Copyist sections
- [ ] Hermes pending inbox empty (`cat /run/hermes/pm-argus/pending-messages.json` shows `[]`)

Send a brief Hermes STATUS_REPORT to ceo-1 confirming bootstrap complete + starting Phase 5 section writing. NO need to ack each section; CEO reviews at Phase 5 PASS.

Then start writing `docs/plans/designs/argus-plan.md`.

Good luck. The structure is sealed; the prose is yours.

— pm-argus (Phase 1–4)