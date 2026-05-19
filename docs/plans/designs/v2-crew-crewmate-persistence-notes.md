# v2 Crew/Crewmate Persistence Notes + v2-Cleanup Items

**Status:** v2 carry-forward design memo (NOT shipped in v1.5).
**Authored:** 2026-05-18 by tl-workforce, post-Phase-H-implementation.
**Audience:** v2 designers who will introduce the Crew and Crewmate agent variants on top of the v1.5 Workforce plugin platform.
**Authoritative for:** persistence-invariant + lifecycle decisions for Crew + Crewmate; v2-cleanup items surfaced during v1.5 implementation.

---

## 1. Scope + non-scope

This memo records design constraints that v1.5 implementers identified but did NOT implement. It is NOT a feature spec; it is a **carry-forward boundary** between what v1.5 ships and what v2 must protect. v2 designers reading this should treat the persistence-invariant in §3 as **inviolable** unless they intentionally re-open the design decision — and if they do, they must amend this memo with the new rationale, not silently override it.

**In scope:** Crew (persistent specialist) + Crewmate (persistent worker) lifecycle invariants; the specific Errand-only behaviors v2 must NOT inherit; v2-cleanup items surfaced during Phase A→H implementation.

**Out of scope:** Concrete Crew/Crewmate spawn mechanism, MCP tool surface, hook contributions, prose templates, retention buckets. Those are v2 design items belonging to a future plan.

---

## 2. The three Argus agent-kind taxonomy (post-v1.5)

After v1.5 ships, Argus distinguishes three end-user-facing transient/persistent agent kinds dispatched via Workforce-class plugins:

| Kind | Variant | Lifecycle | Workforce v1.5 status | v2 status |
|---|---|---|---|---|
| **Errand** | transient | dispatched → executes one focused task → completes (Signal B) OR auto-closes (Signal A) → reaped | SHIPPED | unchanged (this is the v1.5 baseline) |
| **Crew** | persistent specialist | spawned → claimed by a parent → remains available until parent exit OR explicit `dismiss_crew` call | NOT shipped (carry-forward) | v2 design — see §3+§4 invariants |
| **Crewmate** | persistent worker | spawned → claimed by a parent → remains available until parent exit OR explicit `kill_crewmate` call | NOT shipped (carry-forward) | v2 design — see §3+§4 invariants |

The taxonomy is also documented at `2026-05-16-argus-design.md` Topic 8 (the original v1+v1.5+v2 vision). This memo refines Topic 8's persistence semantics with implementation-grounded constraints derived from v1.5 Errand realization.

The non-end-user-facing Argus agent kinds — Primary, PM, TL, Worker — are orchestration-layer agents and not dispatched via Workforce. They have their own lifecycle invariants documented in the orchestration plan.

---

## 3. PERSISTENCE INVARIANT (HARD — sealed by this memo)

**Crew and Crewmate are PERSISTENT. They exit ONLY via:**

1. **Explicit tool call.** Crew exits via `dismiss_crew(crew_id)`; Crewmate exits via `kill_crewmate(crewmate_id)`. Both are ancestor-of-target permission-gated (analog to v1.5 `kill_errand` / `compact_errand` at the Phase E router-gate).
2. **Parent exit cascade.** When the parent agent (primary, PM, TL, or Crew/Crewmate's claiming parent) exits, the registry's session-graph traversal identifies dependent Crew/Crewmate sessions and triggers a controlled cascade-close. This is a parent-driven event, not a Crew/Crewmate-side decision.

**Crew and Crewmate MUST NOT exit via:**

- **Stop-hook idle threshold** (v1.5 Errand's Signal A). Crew/Crewmate idle by design — they are sitting available for the next parent request. Auto-close on idle would defeat persistence.
- **Hermes `complete:` prefix** (v1.5 Errand's Signal B). Crew/Crewmate do not "complete" — they finish a sub-task and return to availability. They may send Hermes status messages on completion of any individual task, but those messages MUST NOT use the `complete:` prefix (which is reserved exclusively for Errand's Signal B trigger).
- **Internal exit decision.** A Crew/Crewmate that decides "I am done" and self-exits via `mcp__hermes__send_message(target=parent, payload="complete: ...")` would (under v1.5 doctrine) trigger Signal B and be reaped. v2 implementations MUST ensure the Workforce signals.py path (or its v2 equivalent) does NOT subscribe Crew/Crewmate sessions to Signal A or Signal B filters.

The persistence invariant is the WHOLE POINT of distinguishing Crew/Crewmate from Errand. If a v2 designer is tempted to "share the auto-close logic for code reuse," that is a category error: persistence and transience are different agent kinds with different doctrines.

---

## 4. Why Errand's Signal A + Signal B MUST NOT be inherited — concrete v1.5 landmarks

The following v1.5 commits + files implement Errand-specific auto-close + completion semantics. Any v2 implementation that introduces Crew or Crewmate MUST NOT route Crew/Crewmate sessions through these paths, OR must add per-agent-kind filtering that excludes Crew/Crewmate from the subscriptions.

### 4.1 Signal A (Stop-hook + 30s + zero-in-progress)

**v1.5 implementation:** `plugins/workforce/signals.py` (h-w3 deliverable; HOLD as of memo authoring, but design contract sealed in `comms/2026-05-18-tl-workforce-w3-signals-skeleton-brief.md` §2). On Phase B `session_stalled` event delivery, Workforce filters for `registered_errand_role == "errand"` and triggers `close_session` if duration ≥ 30s and in-progress-count == 0.

**v2 protection:** the per-session role filter is the seam where Crew/Crewmate inclusion would break persistence. v2 must EITHER:
- Add a hard role-filter: `if role not in {"errand"}: return` at the Signal A handler entry; OR
- Maintain separate event subscriptions per agent kind, with Crew/Crewmate never subscribing to `session_stalled` for close-driven semantics.

The role filter approach is preferred because it places the persistence-invariant in a single, auditable line of code.

### 4.2 Signal B (Hermes `^complete:` prefix)

**v1.5 implementation:** `plugins/workforce/signals.py` Signal B handler subscribes to `hermes.message_sent` (Phase G rebroadcast), filters for `sender ∈ registered_errands AND recipient == errand.parent_id AND content.startswith("complete:")`, and triggers close on match. The `complete:` prefix is doctrine-prescribed in `instructions/errand-instructions.md` §4 (Sub-TL deliverable, sha 1fd656a).

**v2 protection:** the `complete:` prefix MUST remain Errand-exclusive doctrine. If v2 introduces a "Crew/Crewmate task-complete acknowledgment" message pattern, it MUST use a DIFFERENT prefix (e.g., `task-done:`, `subtask-complete:`, `ack:`) to avoid colliding with Signal B's regex. The Sub-TL Errand-Instructions template (`instructions/errand-instructions.md`) explicitly notes the reserved nature of `complete:` — v2 prose templates for Crew/Crewmate must reinforce this reservation.

The `sender ∈ registered_errands` filter is the second protection: Crew/Crewmate sessions are NOT registered in the Workforce `errands` table; they have their own registry (TBD v2). So even if a Crew/Crewmate sent `complete: foo`, the Signal B handler's filter would not match (the sender isn't a registered errand). But relying on registry-separation alone is fragile — v2 should ALSO maintain the prose-prefix reservation as belt-and-suspenders.

### 4.3 Dispatch path (W2 `plugins/workforce/dispatch.py` at sha d69481d)

`dispatch_errand` constructs the three-layer launch prompt (Layer 1 `@<abs-path>` to `instructions/errand-instructions.md`; Layer 2 `=== ARGUS LAUNCH CONTEXT ===` block; Layer 3 user prompt). The Layer 1 reference is the Errand universal template — Crew/Crewmate need a DIFFERENT Layer 1 universal template that prescribes their persistent lifecycle, their distinct completion semantics (per §4.2), and their tool surface (e.g., signaling availability after sub-task completion rather than exiting).

`dispatch_errand` also registers the new errand in `plugins/workforce/retention.py`'s `errands` SQLite table. Crew/Crewmate need separate registry tables — sharing the table risks Signal A/B filter false-positives if `sender ∈ registered_errands` is loosely interpreted.

`dispatch_errand`'s argument signature does NOT include `parent_agent_id` (sealed at Phase E `argus/permissions/rules.py:16` — relationship resolved from CallerContext + ancestor_walk). v2 Crew/Crewmate dispatch tools (`spawn_crew`, `spawn_crewmate`) MUST follow the same sealed pattern — `parent_agent_id` is ALWAYS inferred upstream at the router-gate, never a function parameter.

### 4.4 Errand recursion guardrail (`errand_rule` at Phase E `argus/permissions/rules.py:103`)

The errand_rule predicate at Phase E router-gate denies `role=Errand` callers from invoking `dispatch_errand` with `ERRAND_RECURSION_DENIED`. This is the belt-and-suspenders complement to the Sub-TL Errand-Instructions template §5 prose-prohibition.

**v2 implications:**
- Crew/Crewmate MAY be permitted to call `dispatch_errand` (delegating a transient task to an Errand). The errand_rule predicate currently denies only `role=Errand` callers; it does NOT deny `role=Crew` or `role=Crewmate`. Verify this is intentional during v2 implementation.
- Crew/Crewmate MUST NOT be permitted to call `spawn_crew` or `spawn_crewmate` recursively. A separate v2 predicate (`crew_recursion_rule` / `crewmate_recursion_rule`?) will be needed. Whether crew can spawn crewmate, or vice versa, is a v2 design decision — both should default to deny pending explicit design.

---

## 5. v2-cleanup items (consolidated)

The following items were surfaced during v1.5 implementation as known-imperfect expedients with explicit TODO/follow-up paths. v2 design should address them as part of the v2 cleanup pass.

### 5.1 `AdminSocketClient.is_healthy()` public Protocol method

**Surfaced by:** h-w1 manifest+main worker during Phase H Hermes-dep probe implementation (`comms/2026-05-18-tl-workforce-h-w1-aggregate-up-status-report.md` §2 + pm-argus `Option A` decision at `comms/2026-05-18-pm-argus-to-tl-workforce-hermes-health-probe-option-a-decision.md`).

**Issue:** Phase G `AdminSocketClient` Protocol (sealed at `argus/_interfaces.py`) exposes no public `is_healthy()` method. The concrete `AdminSocketClientImpl` has a private `_connected: bool` field. The Workforce plugin's Hermes-dep probe (per `dependencies.required = ["hermes"]`) needs to verify Phase G consumer health at lifecycle `pending → spawning → healthy` transitions; without a public API, v1.5 implemented a ZMQ direct probe to `ADMIN_ENDPOINT` mirroring the private `_send_admin()` pattern.

**v1.5 expedient:** ZMQ direct probe answers "is the Hermes daemon process reachable?" — a NARROWER question than the sealed plan §H line 878 contract "is Phase G consumer healthy?". Narrow false-positive window: daemon up + consumer in reconnect-with-backoff → probe returns healthy but Signal B subscription is not yet functional. Per CR-G item 4 sealed verification, the false-positive window is transient + self-recovering.

**v2 work-item:** Add public `is_healthy() -> bool` method to `AdminSocketClient` Protocol at `argus/_interfaces.py` + concrete implementation in `argus/hermes/admin_socket_client.py`. Then swap Workforce's ZMQ direct probe (at `plugins/workforce/main.py` lifecycle check; see the TODO(v2-cleanup) comment block above the probe site) to use this method. Estimated: 1 sonnet worker, ~60-90min wall-clock.

**v1.5 TODO marker present at:** `plugins/workforce/main.py` (h-w1 sha fc09e57; ~8-line comment block above `_probe_hermes()` site, verbatim phrasing per pm-argus P-A decision).

### 5.2 CR-H §H-4 — stricter Signal B completion marker (potential)

**Surfaced by:** Argus plan §Conductor-Review-H lines 970 known-risk note + Sub-TL Errand-Instructions template §4 RESERVED-prefix discussion at `instructions/errand-instructions.md` sha 1fd656a.

**Issue:** The `complete:` prefix used by Signal B (v1.5) is a substring match risk. An errand's regular Hermes message that happens to begin with `complete:` for innocent reasons (e.g., reporting a file path like `complete: README.md` as part of a status message) would fire Signal B spuriously and close the errand prematurely.

**v1.5 mitigation:** doctrine-prescribed reservation in `instructions/errand-instructions.md` §4 ("The `complete:` prefix is RESERVED — never begin any other Hermes message with `complete:`"); combined with the inherent narrowness of the use case (errands send few messages, and the prefix is unusual outside completion).

**v2 work-item:** Introduce a stricter marker — proposed: `=== ARGUS COMPLETE ===` block at message-body start (analog to Layer 2's `=== ARGUS LAUNCH CONTEXT ===` block in dispatch.py three-layer construction). Update:
- `plugins/workforce/signals.py` Signal B regex to match the stricter marker
- `instructions/errand-instructions.md` doctrine to prescribe the stricter marker
- Backward compatibility: support both `complete:` (v1.5) and `=== ARGUS COMPLETE ===` (v2) during transition; deprecate `complete:` after v2.X release

Estimated: 2-worker scope (1 for signals.py + Sub-TL revision; 1 for backward-compat shim + deprecation timeline).

**v1.5 trigger:** if production observation (first week post-cutover) shows non-trivial spurious-Signal-B incidents, escalate to v2 priority.

### 5.4 Phase G `hermes.message_sent` payload `content` field (v1.5 GAP A workaround)

**Surfaced by:** h-w3-signals-worker bootstrap-ack 2026-05-19 (`comms/2026-05-19-h-w3-signals-worker-bootstrap-ack-status` summary captured in tl-workforce session log).

**Issue:** Phase G `hermes.message_sent` rebroadcast payload (`argus/hermes/event_rebroadcast.py:60-65`) contains `{msg_id, target, sender, at, message_type}` — NO `content` field. Workforce Signal B (per plan §H line 897 + Sub-TL Errand-Instructions §4) was sealed as `content =~ /^complete:/` filter — requires content-level matching that the payload does not support.

**v1.5 expedient:** h-w3 signals.py uses `message_type == "STATUS_REPORT"` as proxy. Combined with banked Hermes direction-enforcement symmetric memory (errand→parent upward = STATUS_REPORT only), this means ANY upward STATUS_REPORT fires Signal B. Sub-TL Errand-Instructions template revised (sha pending) to enforce v1.5 single-message discipline: errands send EXACTLY ONE Hermes message (the `complete:` completion reply); intermediate `progress:`/`status:`/`update:` messages explicitly forbidden in v1.5.

**v2 work-item:** Add `content` field to `argus/hermes/event_rebroadcast.py` `_translate_audit_event_to_payload()` output. Update Workforce `signals.py` Signal B filter to use content-based `^complete:` regex match. Update Sub-TL Errand-Instructions template §4.1 to remove the v1.5 single-message-discipline narrowing (restore optional progress messages). Estimated: 1 Phase G addendum worker + 1 Sub-TL revival + 1 small Workforce signals.py worker; ~2-3hr wall-clock total.

### 5.5 Phase F.4 `_LifecycleChainHandler` manifest format mismatch with plan §H line 891 (v1.5 GAP B workaround)

**Surfaced by:** h-w6-path-a-wiring-worker bootstrap-ack 2026-05-19 (`comms/2026-05-19-h-w6-path-a-wiring-bootstrap-ack.md` §5.3).

**Issue:** Plan §H line 891 sealed Workforce manifest spec includes `hook_contributions.user_prompt_submit_first_fire = "errand-instruction-injector"`. Phase F.4 `_LifecycleChainHandler._get_manifest_hook_contributions()` returns this `cap.details` AS-IS, expecting `dict[HookSemantic, list[HookContributionEntry]]` schema. `"user_prompt_submit_first_fire"` is NOT a CANONICAL_EVENT_KEY (HookSemantic = PreToolUse/PostToolUse/Stop/UserPromptSubmit/Notification/TodoWrite per h-w4 finding at `_interfaces.py:356`). → WARN-skip → `filtered = {}` → workforce contributions REPLACED WITH EMPTY by lifecycle chain after W6's pre-yield registration.

**v1.5 expedient (PM-Argus Option 2 2026-05-19):** h-w1-revival worker removed the malformed `[[capabilities]] type = "hook_contributions"` block from `plugins/workforce/argus-plugin.toml`. With no manifest declaration, lifecycle chain has nothing to overwrite. W6's pre-yield `await hook_aggregator.on_plugin_healthy("workforce", build_contributions(_argus_project_dir))` becomes authoritative. CR-H item 5 passes. Plan §H line 891 spec deviated.

**v2 work-item — two paths:**

(a) **Revise plan §H line 891 spec to match Phase F.4 actual schema.** Update the manifest spec to use the `dict[HookSemantic, list[HookContributionEntry]]` shape — e.g., `hook_contributions = { UserPromptSubmit = [{ plugin_id = "workforce", priority = 50, matcher = "", hooks = [{ type = "command", command = "${argus_project_dir}/hooks/argus-workforce-errand-instructions.sh" }] }] }`. Re-add the manifest block at v2 with the corrected shape. Restore declarative spec for hook contributions.

(b) **Modify Phase F.4 `_LifecycleChainHandler` to support plan §H spec format.** Treat the `details` dict as a sealed alias mapping (`user_prompt_submit_first_fire` → `UserPromptSubmit`-with-priority-0); programmatically construct the `HookContributionEntry` from the identifier. Preserves plan §H spec as authored.

Either path is small (~30-60min worker). v2 design picks one based on preference for declarative-spec-richness (a) vs sealed-spec-preservation (b). v1.5 ships with manifest-block-removed expedient; v2 cleanup restores the declarative hook contribution declaration.

### 5.3 OP_RULE_REGISTRY `dispatch_errand` entry (RESOLVED in flight)

**Surfaced by:** h-w2 dispatch worker bootstrap-ack (`comms/2026-05-18-h-w2-dispatch-worker-bootstrap-ack.md` §C1).

**Issue:** Phase E `argus/permissions/rules.py:181` `OP_RULE_REGISTRY` did NOT contain a `dispatch_errand` entry (only `kill_errand` + `compact_errand`). Without registry entry, `lookup_op("dispatch_errand")` returns None → either default-deny (blocks all dispatch_errand calls; breaks CR-H item 3) or default-allow (defeats errand_rule recursion guardrail; breaks CR-H §H-3).

**Resolution:** Per pm-argus C1=E-X1 decision, tl-permissions dispatches small Phase E follow-up worker to add `dispatch_errand → errand_rule` registry entry. Resolution in flight as of memo authoring; expected to land before CR-H final review.

**v2 implication:** NONE if resolved in v1.5. Listed here only for completeness as a v1.5 implementation discovery that surfaced cross-phase. If for any reason it does NOT resolve in v1.5, escalate to immediate fix — not v2 carry-forward.

---

## 6. References

- **Argus design Topic 8 (v1+v1.5+v2 vision):** `docs/plans/designs/2026-05-16-argus-design.md` Topic 8 — Crew + Crewmate original design notes
- **Argus plan §Phase-H:** `docs/plans/designs/argus-plan.md` lines 860–939 (Workforce v1.5 implementation)
- **CR-H known risks:** `docs/plans/designs/argus-plan.md` lines 965–971 (incl. §H-3 errand recursion + §H-4 stricter marker)
- **v1.5 Workforce plugin source (post-h-w1+h-w2+h-w4 landing):** `plugins/workforce/` — manifest, main.py, dispatch.py, instructions_injector.py, retention.py (h-w5 sha 53f8562)
- **Sub-TL Errand-Instructions universal template:** `instructions/errand-instructions.md` (sha 1fd656a) — Errand doctrine; v2 Crew/Crewmate need analogous templates with persistent-lifecycle semantics
- **Phase E permissions surface:** `argus/permissions/` — `rules.py`, `caller_context.py`, `ancestor_walk.py`, `denial.py`, `router_gate.py`
- **Phase G admin-socket consumer:** `argus/hermes/admin_socket_client.py` (sha 0c5***) — target of v2-cleanup §5.1 `is_healthy()` amendment
- **Phase G v2 sibling memo:** `docs/plans/designs/v2-hermes-as-plugin-migration.md` — Hermes-as-plugin v2 migration design (separate v2 work-item; not consolidated here because scope differs)
- **PM-Argus P-A decision (v2-cleanup §5.1 origin):** `comms/2026-05-18-pm-argus-to-tl-workforce-hermes-health-probe-option-a-decision.md`
- **Operational memory:** `/home/claude/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/MEMORY.md` (24 banked entries as of memo authoring)

---

**End of v2 carry-forward memo.** v2 designers: read §3 (persistence invariant) and §4 (concrete v1.5 landmarks to NOT inherit) before any Crew/Crewmate design work. Amend this memo if you intentionally re-open a sealed design decision.

— tl-workforce 2026-05-18; v2 memo authored post-Phase-H-impl (h-w1+h-w2+h-w4 committed; h-w5 committed at 53f8562; h-w3 signals + h-w6 path-a still in flight)
