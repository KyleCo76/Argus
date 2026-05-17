# Arranger Journal: Argus

**Started:** 2026-05-17
**Design doc:** `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/2026-05-16-argus-design.md`
**Dramaturg journal:** `decisions/argus/dramaturg-journal.md`
**Feature:** argus
**Arranger session:** pm-argus (orchestrator role; CEO=ceo-1 acts as user-stand-in per pm-argus-brief.md)

---

## Phase 1 — Ingestion & Overview

### Configuration

- `use_gemini = true` (default; no `.orchestra_configs/arranger` overrides)
- Project dir: `/home/claude/Projects/kyle-projects/argus`
- Output plan path: `docs/plans/designs/argus-plan.md` (per Arranger feature-name convention)

### Source documents

- Design doc read in full during pm-argus bootstrap (843 lines; Note 0 = 10 CEO items A–J + Note 0b = 5 Kyle items #1–#5 + 2 shell/HTML top-of-doc notes; all settled and incorporated)
- Dramaturg journal read in full during pm-argus bootstrap (805 lines; Phase 5 Exit Verification confirms all 10 Topics settled; Phase 6/7/8 Closure confirms HTML review + reconciliation complete)
- Cross-referenced Hermes wake-pump v5 design (`~/Projects/claude-projects/hermes/comms/2026-05-16-pm-hermes-sidecar-idle-wake-design.md`)

### Context-management posture

This is a PM-orchestrated Arranger run with CEO as user-stand-in (Hermes-routed) and a hard Anthropic deadline pressure (~2026-06-13 → v1.5 Errand plugin urgency). Recommended session-split point per Arranger skill = Phase 4/5 boundary. If context climbs aggressively in Phase 2 (feasibility audit fan-out across 10 Open Questions), trigger split earlier. Sonnet workers ONLY for any spawned code-explorer subagents.

### Gemini availability

`Strength: settled`

**Resolution:** Path 2 — `use_gemini=true` and Gemini reachable. Verified 2026-05-17 via test query against Anthropic Python MCP SDK transport question; response substantive (mcp package + fastmcp + starlette + uvicorn). Normal mode for Phase 2 feasibility audit. Watch for mid-session loss per Arranger error-recovery protocol.

### Design doc completeness check

`Strength: settled`

**Assessment:** PASS — zero blocking questions; proceed to overview + Phase 2.

| Checklist item | Status | Notes |
|---|---|---|
| Goals section present and non-empty | ✓ | 7 prioritized goals + 11 anti-goals |
| Data model specified at architecture level | ✓ | Argus core SQLite schema, per-plugin SQLite WAL, retention buckets, audit log, registry tables |
| Error handling for critical paths | ✓ | Plugin restart with exponential backoff (cap 5min, max 5/min disable), wake-pump retry+escalation, recursion-safe escalation via on-disk alert files, failed-dep cascade with admin restart gate |
| Integration points with existing code identified | ✓ | launch-*.sh wrap, Hermes admin socket events (MESSAGE_SENT/READ, AGENT_REG/UNREG), Aletheia status field for stalled overrides, Sentinel multi-role coexistence table |
| Arranger Notes appendix present | ✓ | 10 New Protocols/Unimplemented Patterns + 10 Open Questions (Q6 RESOLVED 2026-05-16) + 8 input memories + Usability lens cross-ref + 10 D-Topic pointers |
| No unresolved PARTIAL items blocking phase structuring | ✓ | All Phase 5 topics settled; Q10 (@-prefix) has 3 fallback alternatives explicitly listed so it cannot block planning even if verification fails |

**No upstream referral needed.**

### Pre-overview pre-audit observations

These do not bypass Phase 2 — they shape its scope.

1. **Q1 (Python MCP SDK + HTTP transport) — PARTIAL → likely VERIFIED after one more Gemini round.** Initial Gemini search returns `mcp` package + `fastmcp` (Starlette/Uvicorn ASGI). Phase 2 needs to confirm: (a) `fastmcp` is the recommended path vs raw `mcp.server.lowlevel.Server` (which Hermes wake-pump v5 uses); (b) HTTP transport supports the `X-Argus-Agent-Id` + `X-Argus-Token` header pattern; (c) connection lifecycle semantics for long-lived sessions.

2. **Q10 (@-prefix instruction injection) — UNVERIFIED, highest pre-implementation risk.** CEO Note D + Kyle Note #2 both touch this. Three documented fallbacks (prepend file content directly; instruct first-action read; channel notification with content=instructions). Phase 2 should empirically verify ONCE in a throwaway CC session; the answer affects whether Workforce Plugin (v1.5) needs Hermes-channel-notification dependency BEFORE Hermes is migrated to plugin form.

3. **Q2 (PyZMQ + Rust ABI) — v2 concern, NOT v1.** Arranger should note as "verify before v2 Hermes-as-plugin work begins" but does not block v1 plan finalization.

4. **Q5 (CC prefix-named flat hooks) — minor empirical check.** A 10-min verification in a test CC session resolves it. Argus' Topic 2 hook injection invariant rides on this.

### Dramaturg journal distillation

`Strength: settled`

**Subagent:** general-purpose, sonnet, read-only, background — 2026-05-17 ~13:00, completed in ~143s. Full transcript at task `a29f9a33738a617e3`.

**Counts:** VERIFIED=17, PARTIAL=5 (with sub-items), UNRESEARCHED=2, Final-decisions=10 (one per Topic), Abandoned=18, Goal-use-case=many (4 anti-replacement constraints + zsh-primary + 5 CEO items + 5 Kyle items), Tension=5, Stale=3.

**VERIFIED items (skipped in Phase 2 audit):** hook injection into `.claude/settings.json`; `pane_tty`+`ps -t` liveness; SQLite WAL; process-group kill (setsid+kill(-pid)); MCP Resources for tmux state; async command_ids+poll; MCP subscriptions don't wake idle CC; CC HTTP/SSE MCP transport native in `.mcp.json` since mid-2025; dual-plane sub-process plugin architecture; pure-MCP plugin model fatally flawed; in-process Python plugins ruled out; Wasm ruled out; ZeroMQ Hermes-native; tmux pipe-pane sentinel capture; Python as daemon language; pdeathsig orphan prevention; Hermes wake-pump v5 = Q6 RESOLVED.

**PARTIAL items (Phase 2 sharpens — library/version picks; not design re-litigation):**
- **Topic 1 daemon foundation:** (a) exact Anthropic MCP SDK + HTTP transport library — `mcp` pkg + fastmcp/Starlette/Uvicorn per Gemini pre-check; (b) PyZMQ + Rust crate ABI versions (v2 concern); (c) Python 3.11+ asyncio interop verify; (d) TCP-localhost vs UDS-HTTP — v1=TCP+token confirmed; UDS-HTTP supportability TBD.
- **Topic 6 control-plane RPC schema:** wire format pick.
- **Topic 6 manifest tooling:** specific TOML lib + Pydantic version.
- **Topic 7 per-plugin MCP aggregation:** how Argus pipes plugin stdio-MCP with its own HTTP-MCP (Open Q9 HIGH PRIORITY for Phase 2).
- **Topic 2 prefix-named hooks:** cross-CC-version behavior (Open Q5).

**UNRESEARCHED items (Phase 2 MUST verify):**
- **Open Q10 — `@<abs-path>` instruction injection — HIGHEST RISK.** Errand v1.5 plugin's first-fire hook rides on this; if @ doesn't force full-file ingest, fallback (a) prepend content directly OR (b) explicit "Read this file" instruction OR (c) channel-notification route (post-v2 only). VERIFY EMPIRICALLY in throwaway CC session early Phase 2.
- **Open Q5 — CC prefix-named flat hooks behavior across versions.** 10-min empirical verification.

**Final decisions (all 10 Topics settled; carry-forward without re-litigation):** Topic 1 Python+dual-plane+HTTP-MCP+threaded-supervisor+per-plugin-SQLite-WAL+pdeathsig+sd_notify+TCP-localhost-v1; Topic 2 `argus-<plugin>-<hook>` prefix + HTTP hook POST + pane-pattern classification; Topic 3 7 bash-exec patterns (lazy/serial/sentinel-bracketed/posix-pwd-env/pattern+threshold-interactive/SIGTERM→KILL+5s/500-line-truncate); Topic 4 10s/30s heartbeat + sha256-hashed break-glass + role-table stalled thresholds + 200-line+context autopsy + yield-primary-auth/reclaim-break-glass-auth + STALLED-EMITS-ONCE-PER-TRANSITION; Topic 5 router-enforced perms + signed-caller-context + parent_id-from-header (Kyle #3); Topic 6 TOML manifest + lifecycle state machine + exp-backoff restart + dep-graph + upgrade-with-rollback; Topic 7 6 plugin categories (A-F) with `inject_input` rejected in v1; Topic 8 three-layer instruction injection (template-Layer1 + LaunchContext-Layer2 + UserPrompt-Layer3) + dual close-on-idle + per-parent-errands-session + retention buckets (4h/15d) + Crew/Crewmate PERSISTENT (Kyle #4); Topic 9 v1 Hermes admin-socket consumer + Q6 channel-mechanism resolves v2 input-injection; Topic 10 basic MCP subscribe + Sentinel multi-role staggered retirement + launch-script wrapping + Phase A-H build order.

**Goal/use-case entries (inviolable — must NOT be revisited):**
- Argus is NOT a Hermes/Sentinel/Aletheia/registry replacement.
- Argus does NOT make policy decisions; supervisor decides recovery.
- v1.5 ships immediately post-v1 as first plugin; direct response to Anthropic Agent-tool API-billing change.
- Structured determinism is the load-bearing value (typed JSON state, not ANSI scrollback).
- Shell support is zsh-primary, not bash-only (Top-of-Doc Note 1).
- CEO Note 0 items A/D/E/F/H — incorporated; A confirms Q6 resolved; D flags Q10 as highest risk; E mandates token-env-var lifecycle docs; F path correction; H mandates 8 input memories read.
- Kyle Note 0b items #1-#5 — stalled-event-once; universal-template+Launch-Context; header-inferred parent_id; Crew persistence; Hermes-as-required-dep for input-injection features.

**Tension entries (carry as constraints on phase structuring):**
- v1 scope is materially bigger than brainstorm's "1-3 days" — Kyle explicitly accepted plugin-platform-in-v1 scope; do NOT re-scope downward.
- Claimed-session model has accepted gap: managed CC can spawn rogue tmux; v2 mitigation deferred.
- Per-session Hermes sidecars persist in v1; deprecate naturally in v2 — known redundancy.
- Sentinel coexistence period: both Argus + Sentinel run stalled detection simultaneously for ≥1 week proof window.
- `argus-ctl reclaim-session` uses break-glass token (same as primary-release) — admin operations consolidate.

**Stale/incomplete:** HTML render at `~/Projects/html-docs/argus-design.html` is pre-CEO-review state — markdown is canonical; errand-instructions.md content NOT yet authored — v1.5 impl-time deliverable; Topic 7/9 entries with "v2 input-injection investigation" language predate Q6 resolution — treat Q6 as closed.

**Abandoned approaches (do NOT re-pitch):** isolated tmux socket (D8); pure-MCP plugin model; in-process Python plugins; Wasm plugins; `inject_input` as v1 Argus primitive; `mcp://self`; multi-PM coordination primitives in v1 (`wait_for`, `claim_workspace`); fleet-wide attention interrupt; Argus self-observability v1; Crew/Crewmate close-on-idle; rewriting launch-*.sh; coupling Sentinel retirement with v1 ship; ambient plugin authority; silent permission denial; single close-on-idle signal for errands; per-parent errands session killed on last errand exit; eager exec pane spawn; concurrent command execution in exec pane.

### CEO Phase 1 ack + Phase 2 direction (2026-05-17 13:02)

`Strength: mandatory` (CEO direction; binding for downstream phases)

**Hermes trace `60aceb9e5c644351` / msg_60aceb9e5c644351** — `ack + notes` from ceo-1.

**Items confirmed (no Phase 2 action needed):**
- 10 Open Questions categorization + priority assignment.
- Q6 RESOLVED via Hermes wake-pump v5 (v2 inherits; no fresh investigation).
- Journal distillation 17 VERIFIED / 5 PARTIAL / 2 UNRESEARCHED shape.
- Waterfall A→H phase structuring per Topic 10 settlement.
- Plan targets CEO/PM-Argus/TLs as consumers (NOT Orchestrator/Copyist) → more strategic prose; fewer task-atomic decompositions; TLs decompose at dispatch time.

**Phase 2 sequencing directives (binding):**

1. **Q10 @-prefix verification PULLED EARLIER as pre-Phase-2 spike.** Run throwaway `claude -p` with `@<abs-path>` to known file; inspect full-ingest vs spot-read. Deliverable: 1-pager at `comms/2026-05-17-pm-argus-q10-at-prefix-spike-result.md`. If pass → proceed Phase 2 with three-fallback notes. If fail → ESCALATE before re-entering Phase 2 (dep-ordering implication: Workforce plugin would need Hermes-channel-notification dep BEFORE Hermes is migrated to plugin form — that's a Phase 4 structuring decision, NOT design re-litigation).

2. **Hermes-required-dep confirmed:** v1.5 Errand ships with HARD Hermes-consumer dependency. Carry into Phase G deliverables.

3. **Sentinel multi-role retirement:** cross-reference only. 5-row table pointing at Argus design + Hermes wake-pump v5 §11. DO NOT re-litigate; no new logic.

4. **Anthropic deadline = Phase 4 constraint, NOT v1 scope-pressure.** v1 takes the time it needs; v1.5 is the deadline-driven piece. Phase 4 produces a **v1.5 standalone-mode-compatible fallback plan**: two branch options to sketch — (a) v1.5 ships as Hermes-channel-notification-only plugin without Argus core dep, OR (b) v1.5 ships in "stub Argus" mode with only Errand-required surfaces. CEO picks at Phase 4 review.

5. **v1 scope concreteness:** Phase 4 must include 1-pager per-phase (A–H) effort estimate in PM-days + TL-days + worker-days, plus critical-path Gantt identifying which phases parallelize across multiple TLs. Planning-fallacy-aware but actionable enough for "is this 3 weeks or 8 weeks" decision.

**Operational discipline reaffirmed:**
- Do NOT re-litigate settled design decisions.
- Do NOT atomize tasks (Copyist territory; we're not feeding Copyist).
- Do NOT ask CEO for re-acks at each Phase 2 sub-step — go to next checkpoint at Phase 2 PASS (5 PARTIAL resolved + 2 UNRESEARCHED confirmed/escalated).

**Status:** Phase 1 closed; Q10 pre-spike runs now; Phase 2 proper begins on spike PASS.

### Q10 RESOLVED — CEO redirect (2026-05-17 13:05)

`Strength: mandatory` (Kyle direct authoritative input via Discord, relayed by CEO; binding)

**Hermes trace `e9f9426b25a44f56` / msg_e9f9426b25a44f56**, urgent flag.

**Decision:** Q10 (`@<absolute_path>` instruction injection behavior) is **RESOLVED, not UNVERIFIED**. Kyle confirmed via Discord (relayed by ceo-1) that `@<abs-path>` IS documented Anthropic CC behavior — the design's "highest pre-impl risk" framing and the pre-Phase-2 spike are both obsolete.

**Operational consequences:**

1. **Pre-Phase-2 spike CANCELED.** Worker task `a166069fbcfdbf881` (sonnet, dispatched 2026-05-17 13:04) stopped via TaskStop. Throwaway test file at `/tmp/argus-q10-test-*` may exist but is unused; no further action needed.

2. **Three fallbacks stay in design** as edge-case belt-and-suspenders: (a) prepend content directly, (b) "Read this file" first-action instruction, (c) channel-notification with content set to instructions. These are documented in the design's Arranger Notes Q10 entry and are NOT removed; they're just no longer load-bearing.

3. **Dep-ordering risk DISSOLVED.** Workforce v1.5 plugin can rely on `@<abs-path>` from ship day; it does NOT need Hermes-channel-notification capability BEFORE Hermes plugin migration. v1.5 → v2 dep ordering simplifies: v1.5 Hermes integration stays at Topic 9's admin-socket consumer level (not channel-notification consumer).

4. **Citation TODO for Phase A deliverable:** If a direct Anthropic doc URL exists for the `@<abs-path>` behavior, include it; otherwise document as "RESOLVED per CEO/Kyle 2026-05-17: documented Anthropic CC behavior."

**Updated Phase 2 input set:**
- **PARTIAL: 5 sub-items** — Q1 (MCP SDK + HTTP transport), Q3 (Python asyncio interop), Q4 (TCP-localhost SDK support), Q7 (TOML lib + Pydantic version), Q9 (per-plugin MCP aggregation).
- **INLINE EMPIRICAL CHECK: 1 item** — Q5 (CC prefix-named hooks cross-CC-version) — kept as inline Phase 2 task, NOT separate spike.
- **UNRESEARCHED: 0 items** (Q10 was the only one; now RESOLVED).
- **VERIFIED: 18 items** (the original 17 + Q10).

**Phase 2 GO** with this revised input set. Other CEO shapers from msg_60aceb9e5c644351 still hold (Hermes-required-dep, Sentinel cross-ref only, deadline → Phase 4, v1 time-budget in Phase 4).

---

## Phase 2 — Feasibility Audit

`Strength: in-progress`

**Audit scope:** 5 PARTIAL + 1 inline empirical (Q5). All other Open Questions either VERIFIED in Dramaturg (skip) or deferred to v2 prep (Q2 PyZMQ + Rust ABI compatibility, Q6 RESOLVED, Q8 errand-instructions.md content at v1.5 impl time).

**Sequencing intent:** parallelize where possible. Q1 (MCP SDK) and Q9 (per-plugin MCP aggregation) are tightly coupled — single subagent investigates both. Q3 (asyncio interop) and Q4 (TCP-localhost) are SDK-side capability questions — can pair with Q1 in same Gemini round. Q7 (TOML + Pydantic) is low-risk conventional — single Gemini query suffices. Q5 (prefix-named hooks) is the only empirical check — can run in parallel with research subagents.

**Context checkpoint:** writing this entry as state-transfer per Arranger skill mandatory rule (50% threshold approach). The decision journal preserves everything Phase 1 produced; Phase 2 work begins below.

### Phase 2 audit findings

`Strength: core` (verified findings; carry into Phase 3 + plan deliverables)

#### Q1 — Anthropic Python MCP SDK + HTTP transport library — RESOLVED

**Finding:** Use `mcp.server.lowlevel.Server` wrapped with Starlette + Uvicorn ASGI (NOT the high-level `FastMCP` framework). Reason: `mcp.server.lowlevel.Server` exposes the `InitializationOptions` surface needed to declare `experimental_capabilities` (mirrored from Hermes wake-pump v5's choice; Argus needs the same pattern for any future plugin-contributed experimental capabilities). `FastMCP` is the recommended path for simple ergonomic servers but it doesn't surface the lower-level lifecycle hooks.

**Source:** Gemini-query 2026-05-17; cross-referenced with Hermes wake-pump v5 design §3.1.

**Impact for plan:** Phase A deliverable should specify "use `mcp.server.lowlevel.Server` for Argus HTTP server; ASGI wrap via Starlette + Uvicorn." `pip` dependencies: `mcp`, `starlette`, `uvicorn`, `pydantic>=2`.

#### Q1b — Custom HTTP headers in `.mcp.json` for HTTP-type MCP servers — RESOLVED (validates design + bonus mechanism found)

**Finding:** Claude Code DOES support custom HTTP headers in `.mcp.json` for HTTP/SSE MCP servers via the `headers` field. `${VAR}` env-var expansion is supported inside values. There is ALSO a `headersHelper` field that takes the path to an executable returning JSON headers on stdout — designed for token rotation, expiring credentials, SSO/Kerberos. **Bonus:** Claude Code v2.1.85+ passes `CLAUDE_CODE_MCP_SERVER_NAME` and `CLAUDE_CODE_MCP_SERVER_URL` env vars to the helper script, enabling one-helper-for-many-servers patterns.

**Sources:** Gemini-search 2026-05-17 with refined query; multiple authoritative sources (anthropic docs, mcpbundles, GitHub issue tracker).

**⚠️ Known issue surfaced:** GitHub issue #28293 — headers sometimes dropped on subsequent POST `/messages` requests after the initial SSE handshake. This is a CC bug, not a spec issue. Status unclear at this scan.

**Impact for plan:**
- v1 Argus uses `headers` field with `${ARGUS_SESSION_TOKEN}` env-var expansion (per design Section "Session identity" lines 257–272). This is design-validated.
- **NEW OPPORTUNITY:** `headersHelper` directly solves the design's "Token env var lifecycle — Rotation" concern (CEO review Item E). Instead of restart-after-rotate, a helper script could fetch the current token from a per-session tmpfile on demand. Phase 3 discussion item: prefer `headersHelper` for rotation-friendliness, or stick with `headers` + env-var-expansion for simpler bootstrap?
- **Phase A risk-mitigation spike:** verify GitHub issue #28293 (headers dropped on POST) is fixed in the CC version Argus will target. If unfixed, design needs a fallback: include identity in URL path (`/mcp/<agent_id>`) instead of headers. Single-day spike, gated on Phase A start.

#### Q3 — Python 3.11+ threading + asyncio interop — RESOLVED

**Finding:** Best practice:
- For thread→asyncio communication (e.g., supervisor thread signaling MCP server): `asyncio.run_coroutine_threadsafe(coro, loop)`.
- For asyncio→blocking-call (e.g., loop occasionally needs `waitpid`-style call without stalling): `asyncio.to_thread(func)` is Python 3.11+ idiomatic; supersedes `loop.run_in_executor` for simple cases.
- Long-running daemons: `threading.Thread` + queue-based communication is robust.

**Source:** Gemini-query 2026-05-17 + Python 3 asyncio docs.

**Impact for plan:** Topic 1's threaded process supervisor (separate OS thread for `waitpid`, heartbeats, SIGKILL authority) communicates with asyncio loop via `run_coroutine_threadsafe`. Document this in Phase A deliverable.

#### Q4 — TCP-localhost vs UDS-HTTP transport — PARTIALLY RESOLVED (v1 ungated; v2 carries the unknown)

**Finding:**
- **Server side:** Uvicorn supports UDS via `uvicorn.run(app, uds="/path/to/socket")`. Argus could bind UDS easily.
- **Client side (CC `.mcp.json`):** UNVERIFIED. Node-fetch (CC's HTTP client) does NOT natively support `http+unix://` URL schemas without custom agents. Probably not supported via standard `.mcp.json` config.

**Source:** Gemini-query 2026-05-17 + Uvicorn docs.

**Impact for plan:** v1 uses TCP localhost + token auth (already settled per Topic 1). v2 hardening option (UDS-HTTP) is gated on Anthropic adding CC client-side support; document as "v2 stretch goal, NOT v2 commitment." NOT BLOCKING for v1.

#### Q5 — CC prefix-named flat hooks behavior — RESOLVED (DESIGN MECHANISM CORRECTION NEEDED)

**Finding:** Claude Code's hook schema does NOT support arbitrarily-prefixed top-level hook keys. The schema is fixed: top-level keys are EVENT NAMES (`PreToolUse`, `PostToolUse`, `Stop`, `UserPromptSubmit`, `Notification`, etc.); each event maps to an ARRAY of matcher-group objects; each matcher group has a `matcher` field and a `hooks` array of handler entries with `type` + `command` (or other handler fields). Individual hook entries do NOT have a `name` or `id` field. From the docs verbatim: *"All matching hooks run in parallel, and identical handlers are deduplicated automatically."*

CC DOES support multiple distinct matcher groups under the same event — so Hermes hooks + Argus hooks can coexist within `PreToolUse: [...]` as separate matcher group entries.

**Source:** WebFetch of https://code.claude.com/docs/en/hooks 2026-05-17 with verbatim schema quotes.

**⚠️ Design mechanism imprecision (NOT a design conflict):** The Argus design (Topic 2, lines 297–302) says: *"Argus injects hooks into managed CC sessions' `.claude/settings.json` with names prefixed `argus-` (e.g., `argus-pre-tool-use`, `argus-stop`, …). Only entries with the `argus-` prefix are touched by Argus — user-defined hooks (any other name) are untouched."*

This framing is structurally inaccurate — hooks aren't named that way. But the INTENT (Argus owns specific hook entries; doesn't touch others) is achievable via either:
- **Option A (matcher convention):** Argus contributes matcher groups whose `matcher` field follows a recognizable pattern (e.g., starts with `__argus__` or includes a sentinel substring). Hermes already uses this style for its `mcp__memory__.*` matchers.
- **Option B (command path convention):** Argus' matcher groups have `command` fields pointing at `${CLAUDE_PROJECT_DIR}/.claude/hooks/argus-*.sh`. Argus identifies its entries by command path prefix.
- **Option C (sentinel comment):** Argus wraps its matcher groups with a sentinel comment in the JSON (requires preserving comments — use `tomlkit`-equivalent for JSON, or accept a separate companion file).

**Recommendation:** Option B (command-path convention) is the cleanest — JSON-native, doesn't require schema gymnastics, plays well with Hermes-style matcher patterns. Phase 3 discussion item with CEO: confirm Option B + update design Topic 2 language to say "Argus identifies its hook entries by `command` path prefix `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`."

**Impact for plan:** Phase B deliverable should explicitly describe the actual hook structure (matcher groups under event keys, ownership-by-command-path). The `argus-` prefix is preserved but applied to script names, not hook entry keys.

#### Q7 — TOML library + Pydantic schema validation — RESOLVED

**Finding:**
- **Read:** Standard library `tomllib` (Python 3.11+). No `tomli` dependency needed.
- **Write:** `tomli-w` for clean writes. **If preserving comments/formatting matters** (e.g., `argus-ctl install-plugin` updating registry files), use `tomlkit` instead.
- **Schema validation:** Pydantic v2 (Rust core; fast; current 2026 ecosystem convention).
- **Pitfalls:** Use `Discriminator` for tagged unions to avoid ambiguous coercion. Use `Field(default_factory=...)` for mutable defaults like lists/dicts. Consider `strict=True` to prevent silent type coercion.

**Source:** Gemini-query 2026-05-17.

**Impact for plan:** Phase A `pip` deps: `tomllib` (stdlib, no install needed), `tomli-w` (or `tomlkit` if registry-mutation requires comment preservation), `pydantic>=2`. Phase F (plugin extension points) deliverable references these.

#### Q9 — Per-plugin MCP server spawn + aggregation protocol — RESOLVED (key strategy change vs design's "shallow router")

**Finding:** Established pattern in MCP ecosystem = **Gateway/Proxy model**. Host (Argus) acts as MCP client to plugin sub-processes AND as MCP server to upstream consumers (Claude Code).

**Recommendation (deviates from design's "shallow router" framing):** Use the SDK's `mcp.client.session.ClientSession` for each plugin sub-process. Host calls plugin's `list_tools()`, mirrors them into its own server registry with plugin-prefixed names (e.g., `pluginA_fetch_data`), and dynamically strips the prefix when routing the tool call.

The design's Topic 1 framing ("Argus does shallow JSON-RPC envelope inspection — parse method + tool name only, forward raw payload bytes") is workable but creates protocol headaches:
- Must manually rewrite JSON-RPC message IDs to prevent cross-plugin collisions.
- Must manually merge plugin initialization capability handshakes.
- Loses the SDK's protocol-correctness guarantees (re-implements the wire).

**Pitfalls confirmed:**
- Stdio multiplexing: must actively drain `stderr` from each plugin or OS buffers fill and plugin freezes. Use `try/finally` + process-group SIGTERM for clean teardown.
- Python plugins MUST run with `PYTHONUNBUFFERED=1` for line-delimited JSON to flush correctly.
- SDK's `stdio_client` abstracts framing — use it; don't hand-roll.

**Source:** Gemini-query 2026-05-17 + MCP architecture docs.

**Impact for plan + Phase 3 discussion item:** Phase A + Phase F deliverables should adopt the SDK-client-per-plugin pattern, not raw byte forwarding. Tool-name prefix convention: `${plugin_name}_${tool_name}` to avoid collisions. This is a Phase 3 settlement item with CEO — confirm migration from "shallow router" to "SDK-client aggregator" framing. Design intent (Argus enforces permissions at the routing layer BEFORE forwarding) is preserved; mechanism is more robust.

### Phase 2 verification skip-list (with justifications per audit-scope mandate)

Per the mandatory rule "Before skipping any item, the Arranger must state why it classified the item as not needing audit":

| Item | Skip reason | Justification |
|---|---|---|
| Q2 PyZMQ + Rust ABI compatibility | NOT v1 scope | v2 Hermes-as-plugin migration concern; v1 ships without Hermes plugin form. Carry as v2-prep audit item. |
| Q6 Hermes graceful input-injection | VERIFIED in Dramaturg | RESOLVED 2026-05-16 via Hermes wake-pump v5; v2 inherits via Hermes-as-plugin migration. |
| Q8 errand-instructions.md content | NOT a Phase 2 verification item | Authored at v1.5 implementation time per Topic 8 settlement; this is implementation work, not feasibility. |
| Q10 @-prefix instruction injection | RESOLVED by CEO/Kyle 2026-05-17 | Confirmed as documented Anthropic CC behavior; no verification needed. Three fallbacks remain in design as belt-and-suspenders. |
| 17 VERIFIED items from journal distillation | VERIFIED in Dramaturg | Listed in distillation entry above; one-liner acknowledgment per audit-scope rule. |

### Phase 2 status

`Strength: settled` (audit complete; 5 PARTIAL resolved; 1 design-mechanism imprecision flagged for Phase 3; 1 GitHub issue (#28293) flagged for Phase A risk-mitigation spike)

**No design conflicts requiring redesign.** Two items need Phase 3 attention:
1. **Q5 hook-mechanism precision** — language correction in Topic 2 (NOT a design break). Recommend Option B (command-path convention).
2. **Q9 aggregator pattern preference** — recommend SDK-client-per-plugin over shallow-byte-router. Design intent preserved; mechanism upgraded.

**One v1 risk-mitigation spike to schedule in Phase A:** verify GitHub #28293 (header drop on POST after handshake) is fixed in Argus' target CC version. If unfixed, fallback: identity in URL path. Single-day spike, gated on Phase A start.

**Phase 2 PASS.** Ready for Phase 3 (Implementation Discussion) once CEO acks the Phase 2 report.

### Q10 citation (CEO addendum 2026-05-17 13:10)

`Strength: context` (citation for plan deliverable)

**Hermes trace `47ec3e4f5f454de7` / msg_47ec3e4f5f454de7** — CEO follow-up after the Q10 RESOLVED redirect:

- Canonical doc URL: **https://code.claude.com/docs/en/memory**
- Cite as: `Anthropic Claude Code memory docs (https://code.claude.com/docs/en/memory)` in Phase A deliverable
- DO NOT WebFetch the full page (large; context cost) — delegate narrow-fact queries to a sonnet worker via Agent tool with focused prompt
- Carry on Phase 2 (which is now Phase 2 PASS report-out — already sent at trace `72e79357052946cd`)

### Context-usage checkpoint (Phase 2 → Phase 3 transition)

`Strength: context`

Per Arranger skill mandatory rule, recording context-management posture at phase boundary:

- Estimated context usage: high — multi-doc inputs (design 32k + dramaturg 30k + Hermes v5 17k + Arranger skill+refs ~7k + 4 multi-section CEO messages + multiple Gemini outputs + WebFetch outputs).
- Phase 4/5 boundary is recommended session-split per skill. Given current burn, **Phase 4 → Phase 5 split is the right gate** — Phase 3 and Phase 4 should fit; Phase 5 (output writing) gets a fresh session if needed.
- If Phase 3 discussion with CEO uncovers additional research-heavy items, surface to CEO + propose interim split point.
- Journal is comprehensive — fresh session can resume at any phase boundary from this document plus the design doc.

### CEO Phase 2 PASS ack + Phase 3/4 direction (2026-05-17 13:13)

`Strength: mandatory` (CEO direction; binding for downstream phases)

**Hermes trace `83d22f53a7f2451f` / msg_a2abe0a963c64941** — CEO accepts Phase 2 PASS, approves both Phase 3 settlement items + Phase A spike. Key carry-forwards:

1. **Item #1 (Option B command-path hook ownership) — APPROVED.** Rationale CEO added: `command` is already path-typed and grep-able; operators can `grep '${ARGUS_PROJECT_DIR}' .claude/settings.json` to enumerate Argus-owned entries. The "`argus-` prefix migrates from hook-name to script-name" framing is clean. Phase B updates design Topic 2 language.

2. **Item #2 (SDK-client aggregator) — APPROVED.** CEO added rationale: (a) "use the SDK, don't re-implement the wire" lesson from Hermes wake-pump work; (b) tool-prefix convention `${plugin_name}_${tool_name}` matches CC's own MCP-tool-naming pattern `mcp__<server>__<tool>` — operators don't learn a parallel model. Argus still enforces permissions at the routing layer BEFORE forwarding. Phase A + F adopt.

3. **Phase A spike — APPROVED inline (not gated).** Run GitHub #28293 header-drop verification in Phase A. Document the result + fallback (URL-path identity) **regardless of outcome** — even if headers work in target CC version, future CC drift could regress, so fallback should be **designed-ready, not just sketched**.

4. **Cross-project finding action (NOT blocking Argus Phase 3):** send `headersHelper` finding to PM-Hermes — Hermes' `ORCHESTRATOR_REG_TOKEN` env-var pattern bit 3x in 24 hours during OOM recovery (consumed token → silent sidecar exit); `headersHelper` could replace with token-minting helper script that mints fresh tokens on every CC MCP-child respawn.

5. **Phase 3 inline; no per-loop ack.** Next checkpoint = **Phase 4 PASS = phase structure + per-phase time-budgets + v1.5 standalone-fallback sketch.**

## Phase 3 — Implementation Discussion

`Strength: in-progress`

Phase 2 approved both surfaced design-mechanism corrections + the Phase A spike. Remaining Phase 3 items are settle-by-Arranger-judgment (per priority chain compatibility > reliability > efficiency > security > performance). Settling inline; no CEO per-loop ack per directive.

### Decision 1 — v1 token-injection mechanism: `headers` vs `headersHelper`

`Strength: core`

**Options:**
- (A) Static `headers` with `${ARGUS_SESSION_TOKEN}` env-var expansion. Launch tool sets env-var; CC inherits via `exec claude`; rotation requires session restart.
- (B) `headersHelper` executable script returning JSON headers on stdout. Fresh token on every CC MCP-child respawn; rotation transparent.

**Decision:** **Option A for v1; Option B as documented v2 migration path.**

**Rationale:** Option A is simpler bootstrap (one launch-tool tmpfile + env-var expansion vs maintaining an executable script with `CLAUDE_CODE_MCP_SERVER_NAME` env-var awareness). Token rotation in v1 is rare (compromise recovery only — per CEO Item E). When rotation runs, the affected session restarts shortly after — acceptable operational cost. Option B becomes attractive once rotation frequency grows (e.g., periodic auto-rotation for security hygiene) — v2 stretch.

**Carry-forward note for PM-Hermes:** Option B is the right answer for HERMES because Hermes hit the consumed-token-in-`.mcp.json` failure 3x in 24h. Argus' rotation-frequency is lower; the cost/complexity tradeoff differs. Sending the discovery to PM-Hermes per CEO Action.

### Decision 2 — TOML writer library: `tomli-w` vs `tomlkit`

`Strength: core`

**Options:**
- (A) `tomli-w` — clean writes; strips all comments/formatting.
- (B) `tomlkit` — preserves comments + formatting on edits.

**Decision:** **`tomli-w` for v1.** Plugin registry is Argus-internal (no human edits expected; `argus-ctl` is sole writer). User-edited `argus.toml` (config file) is currently READ-ONLY from Argus' perspective per Topic 1 ("config-driven per D17") — Argus reads, doesn't write back. If a future feature requires Argus to modify user-authored `argus.toml` (e.g., `argus-ctl set-config <key> <value>`), revisit `tomlkit` then.

**Rationale:** Minimize dependency footprint; honor Argus-as-thin-lens discipline. `tomlkit` is heavier (Tree of TOML nodes vs dict) — adds complexity Argus doesn't need.

### Decision 3 — Mocked-implementation analysis: defer

`Strength: context`

Per `repertoire/verification-rules.md`, mocked-implementation analysis is triggered for "features with external interactions" where mental implementation can catch ordering issues. Argus' major external integrations are:
- CC sessions (via .mcp.json HTTP) — verified per Q1+Q1b
- Hermes admin socket (consumer) — established protocol; existing-code pattern
- tmux (via `tmux capture-pane`, `pipe-pane`, `send-keys`) — existing-code patterns (Hermes + Sentinel use same)
- systemd (via `sd_notify`) — standard
- Plugin sub-processes (via SDK `stdio_client`) — SDK handles

No external integration warrants pre-impl mocked analysis — all are either verified, existing-pattern, or SDK-handled. Phase A risk-mitigation spike (GitHub #28293) covers the only residual unknown.

### Phase 3 status

`Strength: settled` — 3 decisions journaled; no design conflicts surfaced. Phase 4 (Phase Structuring) starts.

## Phase 4 — Phase Structuring (in-progress)

`Strength: in-progress`

Carry-forward inputs from Phases 1–3:
- Phase build order A→H per Topic 10 settlement (waterfall with parallelization within phases).
- Option B hook ownership + SDK-client aggregator carry into Phase A + Phase F deliverables.
- Phase A spike: GitHub #28293 header-drop verification + URL-path fallback design.
- v1.5 (Phase H) ships with HARD Hermes-consumer dep (Phase G must complete first).
- Sentinel multi-role retirement: cross-reference table only.
- Anthropic deadline ~2026-06-13 (~27 days from 2026-05-17): drives v1.5 timing pressure; v1 takes the time it needs.
- v1.5 standalone-fallback plan REQUIRED in Phase 4 deliverable.
- v1 time-budget per phase REQUIRED in Phase 4 deliverable.
- Consumer model = CEO + PM-Argus + TLs (NOT Copyist); strategic prose, not atomic tasks.

**Full Phase 4 work product:** `argus/comms/2026-05-17-pm-argus-phase4-deliverable.md` (CEO-bound report). Journal records the decisions + structural elements; deliverable carries the prose.

### Phase 4 structural decisions

`Strength: core`

**Phase structure:** 8 phases A–H as locked by Topic 10 settlement. Sub-parallelism within A (a1=daemon core, a2=plugin architecture). 3-way parallel after A (B + C + F). 2-way parallel after B+F (D + G). E ships by F-completion (lightweight router-enforcement, integrates everywhere). H is v1.5 fast-follow.

**Critical path:** A → F → G → H.

**Phase counts:**
- v1: 7 phases (A–G); 27–42 worker-days; 9–14 TL-days; 3.4–4.7 PM-days.
- v1.5: 1 phase (H); 4–6 worker-days; 1–2 TL-days; 0.5 PM-days.
- Wall-clock with 2 TLs + 3 workers (optimistic mid-range): ~4.2 weeks. With 1 TL + 2 workers (pessimistic): ~8.5 weeks.
- Anthropic deadline anchor: 2026-06-13 = Day 27 = Week 5.5. Optimistic deployment fits; realistic/pessimistic need v1.5 standalone-fallback.

**Integration surfaces identified:** 8 cross-phase contracts (manifest schema, SDK-client aggregator API, state-event→stalled correlation, X-Argus-Token validation, Hermes admin-socket event, settings.json ownership convention, denormalized parent_id walk, three-layer instruction injection). All become explicit Conductor-checkpoint verification items in Phase 5 plan sections.

**Danger files:**
- `.claude/settings.json` (per managed CC session) — shared B+F+H. Resolution: ONE writer (B's injector); F+H express intent via control-plane RPC. Annotate `<!-- danger-file: .claude/settings.json shared-with="phase:B,F,H" -->`.
- `~/.argus/argus.db` (Argus core SQLite) — A defines schema; subsequent phases add tables. Migration discipline: new tables OK; ALTERs require schema_version bump.
- `argus.toml` — read-only from Argus' perspective in v1 (Phase 3 Decision 2).
- Per-plugin SQLite — A defines pattern; namespace-isolated per plugin (not a true danger file).

**v1.5 standalone-fallback:**
- Option A (Hermes-hosted Workforce): REJECTED — scope-creep on neighbor + abandons strategic intent.
- Option B (stub Argus): RECOMMENDED — minimal A+B-partial+F-minimum+G+H ships in ~3 weeks; full v1 completes post-deadline.
- Decision trigger: by 2026-05-29 (Day 12), if A complete + spike verified + B/F ≥50% + G design clear are NOT all true → activate Option B.

### Phase 4 status

`Strength: settled` — Phase 4 PASS. Phase structure, time-budgets, critical-path, danger files, integration surfaces, v1.5 fallback all journaled + in deliverable. Recommended session-split point per skill mandate (Phase 4 → Phase 5 boundary; current context elevated from multi-doc + multi-research-pass). Awaiting CEO decision: proceed Phase 5 in this session vs. split for fresh-Phase-5 launch.

### CEO Phase 4 ack + session-split APPROVED (2026-05-17 13:21)

`Strength: mandatory` (CEO direction; binding handoff protocol)

**Hermes trace `1a4d71b374014c17` / msg_84cb4ec0f4534a32** — Phase 4 PASS confirmed, no notes. CEO approved session-split before Phase 5.

**Session-split protocol (CEO-issued):**
1. PM-Argus writes handoff doc at `comms/2026-05-17-pm-argus-phase5-handoff.md` — DONE
2. PM-Argus writes journal entry marking Phase 4→5 boundary — DONE (this entry)
3. PM-Argus `/exit`s current session
4. CEO runs `~/launch-pm-argus.sh --resume` (fresh token, fresh .mcp.json, --resume same session-id), dismisses dev-channels confirmation dialog within 60s token TTL window, verifies sidecar PID + daemon ACTIVE, then sends short send-keys to wake new session pointing at handoff doc

**Session-split risk:** non-zero (relaunch can stick on dialogs / token-expiry); just-patched `launch-ceo.sh` per yesterday; `launch-pm-argus.sh` already has the right pattern. If something goes wrong, CEO Discord-flags Kyle and recovers.

### CEO retirement of L0 send-keys mandate (2026-05-17 13:23)

`Strength: mandatory` (CEO directive; binding for pm-argus operational protocol)

**Hermes trace `8fc95004ee084900` / msg_e71f8819023a4a85** — CEO retires the L0 send-keys nudge mandate for pm-argus effective immediately.

**Rationale (CEO):** L1 wake-pump v5 channel-notification is now proven for both CEO ↔ fresh-launch-PMs. pm-argus' Hermes messages reach CEO fine via L1 (validated this session: bootstrap ack, Phase 1 overview, Phase 2 PASS report, Phase 4 PASS report all reached CEO via L1 alone). L0 nudges were belt-and-suspenders for an already-working channel.

**Going forward:** just call `mcp__hermes__send_message(target=ceo-1, ...)`. No follow-up send-keys nudge needed.

**Retirement scope:** retires the MANDATE to nudge; mechanism remains available for genuine fallback use (observed L1 failure → judgment call).

**Does NOT apply to PM-Hermes** — her sidecar is on pre-patch code and still needs L0. If pm-argus eventually coordinates with PM-Hermes, L0 still relevant for her direction.

**Updates applied this session:**
- Phase 5 handoff doc §6 updated to reflect retirement.
- pm-argus memory captured: `feedback_l0_send_keys_mandate_retired.md` (linked in MEMORY.md index).
- Phase 5 handoff doc §8 state pointers note: most Hermes traces from this session have L0 nudges; future Hermes traces from fresh-Phase-5 session will be L1-only.

### Phase 4→5 handoff status (2026-05-17 13:25)

`Strength: settled`

- Phase 5 handoff doc complete at `argus/comms/2026-05-17-pm-argus-phase5-handoff.md` (12KB, ~440 lines). Updated post-L0-retirement.
- Aletheia journal entry (this entry) marks Phase 4→5 boundary cleanly.
- pm-argus memory updated with L0 retirement.
- Hermes pending inbox: empty post-final-read.

Ready to send Phase 5 handoff-ready STATUS_REPORT to CEO and then `/exit` for relaunch.

---

### Phase 5 PASS (2026-05-17 ~13:46, post-relaunch + post-compact)

`Strength: settled`

Plan written at `docs/plans/designs/argus-plan.md`. 18 sections (Overview + Phase Summary + 8 Phase A–H + 8 Conductor Review A–H), Tier 2 hybrid format. 961 lines pre-fix.

CEO whole-plan review (Hermes trace `de1604aab704416e`): APPROVED, no revisions required. Greenlight Phase 6.

PM-Argus self-handoffs during Phase 5: one (ctx-monitor at 51% → pre-compact state doc + `/compact`). Resume post-compact restored sealed inputs cleanly (pre-compact state doc + Phase 5 handoff doc + TL split proposal §5).

### Phase 6 PASS (2026-05-17 14:12 UTC)

`Strength: settled`

**Verification iterations:** 2.

- Iter 1 (sonnet read-only subagent per `references/finalization.md` §verification-subagent): 13/14 checks PASS; 1 FAIL — Phase B `<mandatory>` missing Strategy 1 doctrine + Sonnet workers lines (the two lines all other 7 phases had). Fix applied: 2 lines added to Phase B mandatory block. File 961 → 963 lines.
- Iter 2 (fresh sonnet subagent, full checklist re-run per finalization §verification-failure): 14/14 PASS. Fresh sentinel line numbers reported and used for plan-index generation.

**Plan-index generation:**
- Block size: 21 lines (start + verified + overview + phase-summary + 8 phase + 8 conductor-review + end).
- Insertion: single-Edit replacement of 3-line placeholder with 21-line index. Shift = +18 for sections below.
- Verified timestamp: `2026-05-17T14:12:38` (ISO 8601 UTC, generated via `date -u +"%Y-%m-%dT%H:%M:%S"`).
- Spot-check post-generation: phase:A at L142, /phase:A at L199, phase:H at L858, /phase:H at L939, conductor-review:H at L941, /conductor-review:H at L981 (EOF). All line numbers match plan-index entries.
- Final line count: 981.

**Commit status:** Plan + journal uncommitted in working tree per CEO direction (commit-or-no-commit is CEO's call after Phase 6 PASS; push requires Kyle).

**Phase 6 PASS report:** `comms/2026-05-17-pm-argus-phase6-pass-report-to-ceo.md`. Hermes trace `14a1e3ba6105429d`.

### Session complete (2026-05-17 14:12+ UTC)

`Strength: settled`

pm-argus Arranger mission complete per Arranger §post-finalization ("The Arranger's work is done. The Conductor takes over from here.").

**Post-Arranger workstream** (per `pm-argus-brief.md` §"Your job: orchestrate" steps 3–5): per-TL brief authoring + TL dispatch. This is owned jointly by CEO + PM-Argus and begins when CEO is ready. The Kyle-approved 8-parent + 7-sub-TL split (`comms/2026-05-17-pm-argus-proposed-tl-split.md`) is the canonical input. Not part of the Arranger skill.

Standing by for CEO commit decision and direction on per-TL brief authoring.