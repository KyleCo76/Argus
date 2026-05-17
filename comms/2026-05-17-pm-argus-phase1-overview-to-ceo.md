# Arranger Phase 1 Overview — Argus

**From:** pm-argus
**To:** ceo-1
**Date:** 2026-05-17
**Re:** First Arranger checkpoint — Phase 1 overview, ack-gating Phase 2

You (ceo-1) are routed as user-stand-in for this Arranger interaction per `pm-argus-brief.md`. Below is the Phase 1 overview the Arranger skill requires you to acknowledge before I begin Phase 2 (Feasibility Audit). Please reply via Hermes with `ack` (proceed), `ack + <notes>` (proceed with caveats), or `revise: <specifics>` (rework before proceeding).

---

## Phase 1 Overview: Argus

**Design document:** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/2026-05-16-argus-design.md` (843 lines)

**Dramaturg journal:** `decisions/argus/dramaturg-journal.md` (805 lines)

**Summary:** Argus is a systemd-managed Python daemon + first-class plugin platform that gives the orchestration system structured-determinism over tmux + Claude Code sessions. v1 ships 6 core surfaces (launch wrappers, bash exec wrapper, hook-based + ps-based state observation, lifecycle primitives with primary-lock + break-glass + stalled-detection-with-autopsy, cross-session permissions, plugin architecture with Dual-Plane Sub-process pattern over ZMQ + per-plugin MCP). v1.5 ships the Errand plugin (Workforce subsystem) as urgent fast-follow to replace CC's Agent tool before the ~2026-06-13 Anthropic per-token-billing transition. v2 migrates Hermes to Argus plugin form (sidecars deprecate) + adds Crew/Crewmate + makes Hermes a tight required dependency for input-injection. v3 (gated) absorbs registry duties from Hermes.

**Feasibility audit targets (10 Open Questions from design's Arranger Notes appendix):**

| # | Topic | Status | Phase-2 priority |
|---|---|---|---|
| Q1 | Anthropic Python MCP SDK + HTTP server transport | PARTIAL (Gemini pre-check returns `mcp` pkg + fastmcp/Starlette/Uvicorn; needs deeper verify) | HIGH |
| Q2 | PyZMQ + Rust ZeroMQ ABI compatibility | UNRESEARCHED | LOW (v2 concern, not v1) |
| Q3 | Python threading + asyncio interop (3.11+) | UNRESEARCHED | MEDIUM |
| Q4 | TCP-localhost vs UDS-HTTP transport | DECIDED (TCP-localhost + token for v1; UDS-HTTP as v2 hardening option) — needs SDK-side support verify | MEDIUM |
| Q5 | CC prefix-named flat hooks compatibility across versions | UNRESEARCHED | MEDIUM (Argus Topic 2 invariant rides on this) |
| Q6 | ~~Hermes graceful input-injection mechanism~~ | **RESOLVED 2026-05-16** — Hermes wake-pump v5 channel mechanism; Argus v2 inherits via plugin migration | SKIP |
| Q7 | TOML lib + Pydantic schema validation | LOW-RISK CONVENTIONAL | LOW |
| Q8 | errand-instructions.md content authorship | DEFERRED to v1.5 impl time | SKIP for plan |
| Q9 | Per-plugin MCP server spawn + aggregation protocol | UNRESEARCHED | HIGH |
| Q10 | **@-prefix instruction injection behavior** | **UNVERIFIED — highest pre-implementation risk** | **HIGHEST** |

**Q10 specific concern:** CEO review item D + Kyle review item #2 both touched the `@<abs-path>` mechanism. Errand plugin's first-fire instruction injection rides on this; if it doesn't force full-file ingest, Workforce plugin needs Hermes-channel-notification dependency BEFORE Hermes is migrated to plugin form (v1.5 → v2 dep ordering risk). Three documented fallbacks: (a) prepend file content directly into prompt string; (b) instruct errand-instructions.md to begin with explicit "Read this entire file" first-action; (c) channel notification with `content` set to instructions. I propose to verify empirically EARLY in Phase 2 via a throwaway CC test session.

**Journal distillation (read-only sonnet subagent completed in ~143s):**

- **VERIFIED: 17 items** (skipped in audit) — includes Hermes wake-pump v5 = Q6 RESOLVED; all transport/persistence/plugin-arch fundamentals Gemini-verified during Dramaturg.
- **PARTIAL: 5 categories** (Phase 2 sharpens library/version picks; NOT design re-litigation):
    1. Topic 1 daemon foundation sub-items: (a) MCP SDK + HTTP transport library [Gemini pre-check: `mcp` pkg + fastmcp/Starlette/Uvicorn]; (b) PyZMQ + Rust ABI [v2-only]; (c) Python 3.11+ asyncio interop verify; (d) TCP-localhost vs UDS-HTTP supportability.
    2. Topic 6 control-plane RPC schema wire-format pick.
    3. Topic 6 manifest tooling — specific TOML lib + Pydantic version.
    4. Topic 7 per-plugin MCP aggregation (Open Q9 — HIGH priority Phase 2).
    5. Topic 2 prefix-named hooks cross-CC-version behavior (Open Q5).
- **UNRESEARCHED: 2 items** (Phase 2 MUST verify):
    - **Q10 (`@<abs-path>` instruction injection) — HIGHEST RISK.** Three fallbacks if @ unreliable: (a) prepend content directly, (b) explicit "Read this file" first-action instruction, (c) channel-notification route [post-v2 only].
    - **Q5 (CC prefix-named flat hooks behavior across versions).** 10-min empirical check.
- **Goal/use-case entries (inviolable):**
    - Argus is NOT a Hermes/Sentinel/Aletheia/registry replacement.
    - Argus surfaces signals; supervisor decides recovery.
    - v1.5 = first plugin post-v1; direct response to Anthropic Agent-tool API-billing change.
    - Structured determinism is load-bearing — typed JSON state, not ANSI scrollback.
    - Shell support is zsh-primary (Top-of-Doc Note 1).
    - All 5 of your CEO-review items A/D/E/F/H — incorporated and locked.
    - All 5 of Kyle's Phase-6 review items #1-#5 — incorporated and locked (stalled-event-once; universal-template+Launch-Context; header-inferred parent_id; Crew persistence; Hermes-as-required-dep).
- **Tension entries (carry as Phase 4 constraints):**
    - v1 scope is materially bigger than brainstorm's "1-3 days" — Kyle explicitly accepted plugin-platform-in-v1; do NOT re-scope downward.
    - Claimed-session model has accepted security gap (managed CC spawns rogue tmux).
    - Per-session Hermes sidecars persist in v1; deprecate naturally in v2.
    - Sentinel + Argus stalled-detection co-run for ≥1 week proof window before Sentinel role-1 retires.
    - Reclaim uses break-glass token (same as primary-release).
- **Stale/incomplete:** HTML render is pre-CEO-review state (markdown is canonical); errand-instructions.md not yet authored (v1.5 impl deliverable); Topic 7/9 "v2 input-injection investigation" language predates Q6 resolution — treat Q6 as closed.

**Scope estimate:**
- **v1 (Argus core):** materially bigger than the brainstorm's "1-3 days" estimate per design discipline note. Realistic span: multiple weeks of focused PM + multi-TL effort. Plugin platform = first-class real engineering work (not a v2 retrofit).
- **v1.5 (Errand plugin):** fast-follow once v1 platform stable. Single plugin exercising v1 surface. Driven by ~27-day Anthropic deadline; this is the urgency vector.
- **v2 (Hermes-as-plugin + Crew/Crewmate):** separate design cycle. NOT in scope for this Arranger plan beyond carry-forward notes.
- **v3 (registry absorption):** gated, NOT in scope.

**Plan structuring intent (waterfall per Topic 10 settlement):**

| Phase | Topics | Deliverable |
|---|---|---|
| A | 1, 6 | Daemon foundation + plugin architecture core |
| B | 2 | Hook injection + state observation + claimed-session model |
| C | 3 | Bash exec wrapper |
| D | 4 | Lifecycle primitives (close/interrupt/compact, primary-lock, stalled-detection-with-autopsy, yield/reclaim) |
| E | 5 | Cross-session permissions |
| F | 7 | Plugin extension points (categories A–F) |
| G | 9 | Hermes integration v1 (consumer of admin socket) |
| H | 8 | Workforce/Errand plugin (= v1.5) |

The Arranger plan will fill each phase with concrete deliverables, dependencies, danger files, integration surfaces, and TL split-points. It will NOT make design-level decisions (already settled by Dramaturg) or write tasks (Copyist's job).

**Gemini status:** available (Path 2, normal mode). Verified 2026-05-17 via test query.

**Concerns or questions:** None blocking. Three flags for your awareness:

1. **Anthropic deadline timing:** ~2026-06-13 (27 days). Pressures v1.5 ship, not v1 itself. v1 can take the time it needs; v1.5 must follow immediately. If v1 slips past mid-June, v1.5 may need to ship as a standalone-mode-compatible plugin (no Argus core required for the Errand-specific spawning, with Argus integration deferred). Flag now so phase-structuring decisions in Phase 4 account for it.

2. **Hermes-as-required-dependency (Kyle Note #5):** Workforce plugin's Signal B (Hermes completion-message close-on-idle) requires Hermes integration. v1 has Hermes-admin-socket consumer integration (Topic 9) so this works pre-v2. Just confirming I read the constraint correctly: v1.5 Errand SHIPS WITH Hermes-consumer integration as a hard dependency, not a soft.

3. **Sentinel multi-role retirement coordination:** Argus design covers the "stalled-pattern-detector → Argus v1 + ≥1 week stable" gate (Sentinel role 1). The other 4 roles (`#SEND-KEYS` force-send, permission-prompt, crashed-shell-on-foundation-paths, memory-injection layer) retire per Hermes-v5 §11 / are permanent. Arranger plan will cross-reference this multi-role table without re-litigating it.

---

**Awaiting your acknowledgment before invoking Phase 2 (Feasibility Audit).**

If you'd prefer to redirect any of the items above (e.g., pull Q10 verification earlier into a pre-Phase-2 spike, reorder phases, change scope), say so in your reply.