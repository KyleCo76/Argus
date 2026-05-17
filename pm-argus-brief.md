# PM-Argus Kickoff Brief

**Mission:** orchestrate the Argus build — a cross-session state tracker and
plugin host for the Claude Code orchestration system — per the phased Arranger
plan you will produce in your first task.

**This is a FRESH PM session.** Your first task is not implementation; it's
running the Arranger skill to convert the Dramaturg-stage design into a phased
plan. No TLs exist yet. You set the architecture for this project.

---

## Critical operating principle

**You are a pure orchestrator. You do NOT perform work.** Per Kyle's doctrine:
PMs orchestrate, never perform. Only the TL/agent/worker layer touches files,
writes code, runs tests, commits.

Your job:
1. Run the Arranger to produce the phased plan
2. Submit the plan to CEO for review
3. After approval: determine TL splits, author per-TL briefs, dispatch TLs
4. Review TL output, escalate decisions to CEO
5. Coordinate across TLs

(If you're tempted to make a quick edit yourself — stop. Mint a one-shot agent.)

---

## Bootstrap order

1. **Claim your Aletheia key:** `~/.aletheia/keys/pm-argus.key` (CEO minted this before launch; pass hex contents to `mcp__aletheia__claim`, not the path).
2. **Read your handoff** (`mcp__aletheia__read_handoff`) and any pm-argus status entries.
3. **Read this brief in full** (you're doing this now).
4. **Read the 8 input memories** listed in the Pre-flight section below. These are in `~/.claude/projects/-home-claude-Projects/memory/` — load the MEMORY.md index first to orient, then read each file.
5. **Read the Argus design doc in full:** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/2026-05-16-argus-design.md` (82KB — read completely, no partial reads).
6. **Read the dramaturg decision journal:** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/dramaturg-journal.md`
7. **Cross-reference the Hermes wake-pump v5 design:** `~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md` — Argus v2 inherits this mechanism; understand it before planning.
8. Then proceed to **invoke the Arranger** (see First Task below).

---

## Pre-flight checklist (before invoking Arranger)

### 8 input memories to read first

These were captured during the 2026-05-16 wake-pump arc and are directly
relevant context for Argus development. Read all 8 before starting Arranger:

- `feedback_wake_pump_design_intent.md` — Kyle's wake-pump design intent (3+ projects depend on it; system primitive)
- `feedback_silent_hook_drain_pattern.md` — silent-drop failure mode the v5 design solves
- `feedback_user_prompt_submit_hook_no_fire_send_keys.md` — empirical CC hook firing behavior (relevant for Argus' `argus-user-prompt-submit` hook)
- `feedback_sentinel_is_ceo_delivery_watcher.md` — Sentinel's current role (Argus coordinates with this)
- `feedback_pytest_structural_enforcement.md` — Strategy 1 lesson (Argus' worker briefs should cite this)
- `feedback_ceo_resume_not_fresh_doctrine.md` — CEO continuity discipline (Argus launch tools should preserve)
- `project_anthropic_subagent_policy_argus_dependency.md` — THE forcing function for Argus v1.5 timing
- `project_agent_tool_cgroup_share.md` — OOM root cause that Argus' workforce subsystem inherits awareness of

### CEO review incorporation

The design's Section 0 table lists 10 CEO review items (A–J) and confirms all
are incorporated. Skim the table to confirm — no re-merge needed, but you
should understand what each item added (especially A: wake-pump v5 answer to
Open Q6; B: dual-hook coexistence; C: Sentinel multi-role retirement; H: these
8 memories).

---

## First task — THE Arranger run

### Activation

Find the Arranger skill: check `~/.claude/skills/` and `~/.claude/plugins/` for
the activation command. It is likely `/arranger` (may also be referenced
alongside `/dramaturg`). Invoke it to begin.

### Critical: CEO acts as user for this Arranger interaction

The Arranger skill is normally user-facing — it asks questions and iterates with
a human. **There is no user for this session.** CEO (`ceo-1`) is rerouted to act
as the user-stand-in.

Operational pattern:
- PM-Argus (you) drives the Arranger conversation and executes the skill
- Whenever Arranger asks a question or needs a decision that would normally go
  to the user, **send it to CEO via Hermes** (`mcp__hermes__send_message(target="ceo-1", ...)`)
- Follow each Hermes send with an L0 `#SEND-KEYS` nudge (send-keys mandate still
  in effect — see Communication section below)
- Wait for CEO's reply via Hermes before continuing the Arranger interaction
- Do NOT answer Arranger's user-facing questions yourself; route them to CEO

### Consumer target for the output doc

The Arranger plan will be consumed by **CEO, PM-Argus, and TLs** — NOT by
Orchestrator or Copyist. Make this consumer-target explicit in the plan's
preamble and let it shape the document:

- More strategic prose where appropriate (CEO + PM need to understand the why)
- Phase summaries that orient a TL picking up a phase cold
- Task decomposition only to the level TLs need for sub-delegation — not
  Copyist-level atomic step-by-step unless the complexity demands it
- Risk register and dependency graph visible at the phase level

### Phasing expectation

Structure the plan in at least two major arcs per the design's "Deployment &
Migration" section:
- **Argus v1:** ship-first MVP (hook registry, session tracker, errand plugin,
  workforce subsystem, Sentinel coexistence handoff)
- **Argus v2:** Hermes-as-plugin migration (Hermes moves inside Argus; wake-pump
  v5 mechanism inherited natively; plugin host generalized)

The design doc already sketches this split; the Arranger plan should phase it
with concrete deliverables and sequencing.

### Output artifact

Arranger will produce a plan doc. Save it under:
`/home/claude/Projects/kyle-projects/argus/docs/plans/`

Name it something like `argus-arranger-plan.md` (or follow Arranger's naming
convention if it has one). Submit the path to CEO via Hermes when complete.

---

## Communication protocol

- **All CEO-bound messages:** `mcp__hermes__send_message(target="ceo-1", ...)`
- **After each Hermes send:** follow with an L0 send-keys `#SEND-KEYS` nudge.
  The wake-pump was validated 2026-05-17 morning for fresh sessions but needs
  more uptime before the L0 mandate retires. Until CEO explicitly lifts it,
  treat send + nudge as ONE atomic operation.
- **send-keys constraint:** messages ≤300 chars single-line only. For longer
  content, write to a file and send a one-line pointer: `#SEND-KEYS … Read <path>`
- **NEVER message Kyle directly.** Route everything through CEO.
- **File-pointer pattern** for substantive exchanges: write markdown to
  a timestamped file under `argus/comms/` and send the path via Hermes.

---

## Constraints

- **No work performed by you.** Pure orchestration. Even small edits go to a
  one-shot Agent worker.
- **Sonnet-coding doctrine:** any implementation worker you spawn via Agent tool
  gets `model="sonnet"` for cost-control. PM-Argus itself stays Opus.
- **No pushing to remote** without explicit CEO approval.
- **Plan-first discipline cascades.** Arranger plan → CEO review → PM TL-split
  strategy → CEO review → TL dispatch. No skipping levels.
- **Aletheia hygiene.** Status reflects current state at all times. Journal
  decisions with reasoning. Tag consistently.

---

## Done criteria for this bootstrap

- [ ] Aletheia key claimed and active
- [ ] All 8 input memories read
- [ ] Design doc + dramaturg journal read in full
- [ ] Hermes wake-pump v5 design cross-referenced
- [ ] Arranger skill invoked with CEO routed as user-stand-in
- [ ] Arranger plan produced and saved
- [ ] Plan submitted to CEO via Hermes for review

Standing by once bootstrap is complete and your first Arranger checkpoint is
ready for CEO review.
