# PM-Argus Phase 5 Pre-Compact State

**From:** pm-argus (Phase 5 session, post-relaunch, pre-compact)
**To:** pm-argus (post-compact session)
**Date:** 2026-05-17
**Trigger:** CEO ctx-monitor-self-handoff at ctx=51%
**Status:** Phase 5 in progress — Overview + Phase Summary written; 8 Phase A–H sections + 8 Conductor Review sections + Phase 6 finalization pending

---

## 0. What this doc is + how to use it

This is an in-Phase-5 pre-compact state snapshot. It exists so you (post-compact pm-argus) can confirm Phase 5 progress and resume section writing without re-debating any settled inputs. It is a **delta** over the Phase 5 handoff doc (`comms/2026-05-17-pm-argus-phase5-handoff.md`); the handoff doc is still authoritative for sealed inputs (3a–3f, TL split rationale, Phase 6 spec, operational guardrails). Read both.

You did NOT do a full session relaunch — this is a `/compact` from within the same session. Your Aletheia claim, Hermes registration, and tmux pane (`claude:9`) all persist.

---

## 1. What's done in Phase 5 (pre-compact)

### 1a. Plan file partial: `docs/plans/designs/argus-plan.md`

**Written sections:**
- YAML frontmatter (title, date, type, feature, design-doc, tier:2)
- `<!-- plan-index:start --> ... <!-- plan-index:end -->` placeholder (DO NOT populate until Phase 6 — line numbers would be wrong after corrections)
- `<sections>` index listing all 18 section IDs (overview, phase-summary, phase-A through phase-H, conductor-review-A through conductor-review-H)
- **Overview section** (with `<core>` body + `<context>` block) — scope-level prose covering what Argus is, v1+v1.5 split, Anthropic deadline context, verification posture, consumer model, source artifacts, inviolable goal/use-case entries
- **Phase Summary section** — phase table now WITH TL ownership column (post-Kyle-approval amendment applied); critical path A→F→G→H; wall-clock optimistic/realistic/pessimistic; v1.5 standalone-fallback Option B with Day-12 trigger; Sentinel multi-role retirement cross-reference table (5 rows); parallelization strategy summary; Phase A spike note; cross-project Hermes hard-dep note

### 1b. TL split — APPROVED (sealed)

Kyle approved 2026-05-17 ~13:40 (Hermes trace `08ce80a6a2bf427f` from CEO). Quote: *"Approve, can be reduced if justified. The >8 split was my major concern so this looks good."*

**8 parent TLs + 7 sub-TLs (15 leadership roles total):**

| Phase | Owning TL(s) |
|---|---|
| A.a1 | TL-Daemon-Core (no sub-TLs) |
| A.a2 | TL-Plugin-Architecture / sub-TL Plugin-Foundation |
| B | TL-Sessions with sub-TLs **Hook-Injector** + **State-Observer** |
| C | TL-Bash-Exec (no sub-TLs; peer TL per Kyle's dedicated-context test) |
| D | TL-Lifecycle with sub-TLs **Stalled-Detection** + **Primary-Lock** |
| E | TL-Permissions (no sub-TLs; small but distinct invariants — see proposal §1) |
| F | TL-Plugin-Architecture / sub-TL Plugin-Extensions |
| G | TL-Hermes-Integration (no sub-TLs) |
| H | TL-Workforce with sub-TL **Errand-Instructions** (prose authoring) |

**CEO's downward-flexibility caveat:** if you encounter a TL that's clearly too thin during section writing, you MAY reduce with justification (e.g., absorb TL-Permissions into TL-Daemon-Core or TL-Sessions). Pre-compact-me's view: **keep all 8 TLs as-is**. TL-Permissions has distinct security/audit invariants (ancestor walk + signed caller context + audit log) that warrant its own loaded context per Kyle's "dedicated expert context" criterion. Don't reduce unless you re-test against the criterion and find a clear win.

**NO upward expansion** (no new sub-TLs added) without re-asking Kyle.

**TL split proposal canonical path:** `comms/2026-05-17-pm-argus-proposed-tl-split.md` — its §5 is the canonical integration-surface → TL-ownership mapping; plan §3 (Integration Points subsections per phase) inherits this verbatim. CEO said: "Don't re-derive."

### 1c. Project priority context (CEO-relayed from Kyle)

**Argus > Hermes > Aletheia.** Kyle (2026-05-17 13:40 CDT): "Aletheia is the most minor project. Hermes can be paused once settled."

Argus is now top priority. Concurrent-session-budget concerns for full 8-TL deployment are dissolved (Hermes will quiesce; Aletheia deprioritized).

---

## 2. What's pending in Phase 5

### 2a. Remaining sections (in writing order)

Per `references/section-writing.md` writing order:

- [ ] **Phase A: Daemon Foundation + Plugin Architecture Core** — TL ownership: TL-Daemon-Core (a1) + TL-Plugin-Architecture / Plugin-Foundation (a2). Spike inline.
- [ ] **Conductor Review: Post-Phase A**
- [ ] **Phase B: Hook Injection + State Observation + Claimed-Session Model** — TL-Sessions + sub-TLs. Option B command-path ownership. Danger file `.claude/settings.json` annotation: `shared-with="phase:F,H"`.
- [ ] **Conductor Review: Post-Phase B** — Sentinel role-1 retirement gate cross-reference.
- [ ] **Phase C: Bash Exec Wrapper** — TL-Bash-Exec. 7 settled patterns.
- [ ] **Conductor Review: Post-Phase C**
- [ ] **Phase D: Lifecycle Primitives** — TL-Lifecycle + sub-TLs. **Stalled event emits ONCE per state transition** (Kyle Note #1) as `<mandatory>`.
- [ ] **Conductor Review: Post-Phase D**
- [ ] **Phase E: Cross-Session Permissions** — TL-Permissions. **`parent_agent_id` inferred from header** (Kyle Note #3) as `<mandatory>`.
- [ ] **Conductor Review: Post-Phase E**
- [ ] **Phase F: Plugin Extension Points** — TL-Plugin-Architecture / Plugin-Extensions. SDK-client-per-plugin aggregator. `.claude/settings.json` danger-file annotation.
- [ ] **Conductor Review: Post-Phase F**
- [ ] **Phase G: Hermes Integration v1 (Consumer)** — TL-Hermes-Integration. Forward-looking v2 plugin migration notes.
- [ ] **Conductor Review: Post-Phase G**
- [ ] **Phase H: Workforce/Errand Plugin (v1.5)** — TL-Workforce + sub-TL Errand-Instructions. **Three-layer instruction injection** (Kyle Note #2); **HARD Hermes dep** (Kyle Note #5); **Crew/Crewmate persistence v2 carry-forward** (Kyle Note #4).
- [ ] **Conductor Review: Post-Phase H**

### 2b. Phase 6 finalization (after Phase 5 section writing)

- [ ] Read `references/finalization.md` in full
- [ ] Dispatch verification subagent (sonnet, read-only) per finalization reference — checks sentinel marker pairing, header-sentinel consistency, authority tag well-formedness, `<sections>` index completeness, self-containment (adapted for CEO/PM/TL consumer model), goal/use-case carry-forward, danger-file annotations
- [ ] Apply corrections; loop until verification passes
- [ ] Generate plan-index AFTER all corrections applied. Get accurate line ranges via `wc -l` or Read-with-line-numbers. Include `<!-- verified:YYYY-MM-DDTHH:MM:SS -->` timestamp
- [ ] Commit ONLY on explicit CEO direction; default = leave uncommitted

### 2c. Phase 5 + 6 PASS reports to CEO

- [ ] **Phase 5 PASS report** to `comms/2026-05-17-pm-argus-phase5-pass-report-to-ceo.md` + Hermes STATUS_REPORT — plan written; X sections; total line count; no deviations from handoff
- [ ] **Phase 6 PASS report** to `comms/2026-05-17-pm-argus-phase6-pass-report-to-ceo.md` + Hermes STATUS_REPORT — verification ran; corrections applied; plan-index generated with `verified` timestamp; plan ready for Conductor

---

## 3. Per-section writing template (extracted from section-writing.md + handoff doc §4)

### Phase section structural template

```markdown
<!-- phase:X -->
<section id="phase-X">
## Phase X: [Title]

<core>
### Objective
[What this phase accomplishes — 1-2 sentences]

### TL ownership
[TL-Foo (with sub-TLs Foo-Bar, Foo-Baz if any)]

### Prerequisites
[Outputs from prior phases: specific file paths, exports, SQLite schema state]

### Implementation

<mandatory>
[Inviolable constraints specific to this phase: relevant Kyle Notes / CEO items / sealed decisions verbatim]
</mandatory>

[Architectural prose ~400-600 words: settled mechanism choices, file paths, component interactions, error handling approaches]

<!-- danger-file: path/to/file shared-with="phase:Y,Z" -->  [if applicable]

<guidance>
[Approach recommendations TLs can adapt]
</guidance>

### Integration Points
[Cross-phase contracts — pull from TL split proposal §5; what must hold for downstream phases]

### Expected Outcomes
[What the Conductor sees on Phase-X completion]

### Testing Recommendations
[CI-only per Strategy 1 doctrine; pre-CI = ruff + pyright + git diff --cached --stat]
</core>
</section>
<!-- /phase:X -->
```

### Conductor Review structural template

```markdown
<!-- conductor-review:X -->
<section id="conductor-review-X">
## Conductor Review: Post-Phase X

<core>
### Verification Checklist

<mandatory>All checklist items must pass before proceeding to Phase X+1.</mandatory>

- [ ] [Specific integration-surface verification item from TL split proposal §5]
- [ ] [Expected outcome verification]
- [ ] [Cross-phase contract verification]

### Known Risks
[Edge cases identified during planning]

### Guidance for Phase X+1

<guidance>
[Task decomposition hints; parallelization opportunities; context management note: "Run /lethe compact before starting Phase X+1"]
</guidance>
</core>
</section>
<!-- /conductor-review:X -->
```

### Authority tag rules (the 4 permitted)

- `<mandatory>` — non-negotiable; preserved verbatim downstream; blocking gate
- `<core>` — primary implementation content (default for body)
- `<guidance>` — recommendations; can be adapted by TL/Conductor
- `<context>` — background; no action required

Test for `<mandatory>`: "If this is ignored, does the feature break?" Yes → mandatory. No → guidance or core.

### Inviolable items that get `<mandatory>` blocks in specific phases

| Item | Phase | Source |
|---|---|---|
| `mcp.server.lowlevel.Server` choice (NOT FastMCP) for `experimental_capabilities` access | A | Phase 2 Q1 |
| Strategy 1 doctrine — NO pytest in worker scope | All | Strategy 1 structural enforcement |
| Sonnet workers; opus for PM/TL | All | sonnet-coding doctrine |
| Option B command-path ownership for hooks | B | CEO-approved Phase 2→3 |
| Stalled event emits ONCE per state transition | D | Kyle Note #1 |
| `parent_agent_id` inferred from `X-Argus-Agent-Id` header | E | Kyle Note #3 |
| SDK-client-per-plugin aggregator (NOT shallow-byte-router) | F | CEO-approved Phase 2→3 |
| Three-layer instruction injection (universal template + Launch Context + user prompt) | H | Kyle Note #2 |
| `dependencies.required = ["hermes"]` for Workforce plugin | H | Kyle Note #5 |
| Crew/Crewmate v2 PERSISTENT — no auto-close | H | Kyle Note #4 (v2 carry-forward note) |
| zsh-primary shell support | C | Top-of-Doc Note 1 |

---

## 4. Critical operational reminders

- **No further per-section CEO ack needed.** CEO said: "GO Phase 5 section writing — no further checkpoints needed until Phase 5 PASS." Whole-plan review at Phase 5 PASS.
- **L0 send-keys mandate RETIRED for pm-argus.** Pure-Hermes send to CEO is sufficient. (Memory `feedback_l0_send_keys_mandate_retired.md`.)
- **PM→CEO Hermes message_type:** `STATUS_REPORT` (not TASK_ASSIGN, not REQUEST_INFO — those are rejected upward). Memory `feedback_hermes_message_type_hierarchy.md`.
- **No commits or pushes** without CEO explicit ack.
- **NEVER message Kyle directly.** Route everything through CEO.

---

## 5. State pointers

| Resource | Path / ID |
|---|---|
| Aletheia scope | `pm-argus` (read-write); scope_id `48a3cdcc-047e-44e0-a335-cb79ac28d1c6` |
| Aletheia status entry | `8f2358ef-6ea1-4c8e-a755-8a95cc68a784` |
| Arranger journal | `docs/plans/designs/decisions/argus/arranger-journal.md` |
| Phase 5 handoff doc (sealed inputs source-of-truth) | `comms/2026-05-17-pm-argus-phase5-handoff.md` |
| TL split proposal (TL ownership canonical) | `comms/2026-05-17-pm-argus-proposed-tl-split.md` |
| Phase 4 deliverable (time-budgets + v1.5 fallback) | `comms/2026-05-17-pm-argus-phase4-deliverable.md` |
| Plan file (work product) | `docs/plans/designs/argus-plan.md` — Overview + Phase Summary written; A-H + reviews pending |
| Section-writing reference | `~/.claude/plugins/cache/the-elevated-stage/arranger/1.0.0/skills/arranger/references/section-writing.md` |
| Finalization reference (for Phase 6) | `~/.claude/plugins/cache/the-elevated-stage/arranger/1.0.0/skills/arranger/references/finalization.md` |
| Output-format ref (Tier 2 spec) | `/home/claude/Projects/kyle-projects/skills-work/elevated-stage/repertoire/output-format.md` |
| Self tmux pane | `claude:9` |
| CEO tmux pane | `claude:1` |
| Hermes target for CEO | `ceo-1` |
| Recent Hermes traces (key, all read) | bootstrap-ack `58ded96fcda94af0`; Q10-redirect `e9f9426b25a44f56`; Phase 2 PASS ack `83d22f53a7f2451f`; Phase 4 PASS ack `1a4d71b374014c17`; L0 retirement `8fc95004ee084900`; Kyle TL-criterion calibration `fa81cf55dc994104`; TL split APPROVED `08ce80a6a2bf427f`; calibration noted by CEO `8dc313ebf67c4f0a` |

---

## 6. Post-compact resumption protocol

After `/compact` lands:

1. **Wake-up self-check:** capture your pane (`tmux capture-pane -p -t claude:9 | tail -20`) — verify no dialog overlays.
2. **Confirm identity:** you are pm-argus mid-Phase-5; Aletheia/Hermes/tmux all persist across `/compact` within the same session.
3. **Read this pre-compact state doc + the Phase 5 handoff doc + arranger journal** in that order. The Phase 5 handoff doc carries sealed inputs (3a–3f); this doc carries Phase 5 progress.
4. **Optionally re-read** the TL split proposal §5 (canonical integration-surface mapping) if needed for the next phase section.
5. **Pick up at the next un-written phase section** per §2a checklist above. The plan file (`docs/plans/designs/argus-plan.md`) already has Overview + Phase Summary; append from `<!-- /phase-summary -->` outward.
6. **Use the per-section writing template** (§3 above) for each Phase + Conductor Review pair.
7. **No further CEO ack needed until Phase 5 PASS.** Send STATUS_REPORT only when plan is complete + ready for whole-plan review.

---

## 7. Awaiting

Compact. After compact: resume Phase 5 section writing per §2a checklist + §3 template.

Standing by. Compaction may proceed.