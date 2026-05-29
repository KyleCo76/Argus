# Canonical Event-Name Table — Artemis V3 (no-alias, cross-phase contract)

**Date:** 2026-05-27 · **Author:** pm-artemis · **Status:** FINAL (the named PM-Artemis Wave-3 gate)
**Authority:** `artemis-core-architecture-design.md §5` (the PATTERN — outranks the plan body per plan line 321). This table is the finalized NAME set the §5 pattern produces.
**Supersedes:** Track A's PROVISIONAL `argus.crew.*` registry entries (`event_router.py:280-282`) + the V2-style `published`/`subscribed` names in both plugin manifests.

This is the foundational naming contract. **Phases 3-P / 4 / 5 / 6 / 8 / 9 build emit + subscribe call-sites against these names.** Workers MUST NOT hard-code names not in this table; new names get added here first (PM-Artemis owns the table).

---

## 1. The pattern (recap — authoritative in §5)

Two families, both fully-qualified, **NO aliases**, native included:

- **Call-lifecycle** — `<ns>.<action>.<phase>`. Phases: **`requested → {succeeded | failed | rejected}`** (+ `responding`, V4). The action token is a domain noun, verb implied (`hermes.message.requested` = "a send is requested"; `.succeeded` = "message sent"). These are the **hold-eligible** events (a Transformer can interpose at `.requested` and `exit-closed` → `.rejected`).
- **State-change / notification** — `<ns>.<subject>.<state>` (no phase). **Listener-only / passive.** You don't "transform" a fact (`argus.session.idle`).

**Namespaces:** `artemis.*` (core/native fns), `argus.*` (monitoring/health/session-state), `<plugin>.*` (plugin domain — `hermes.*`, `workforce.*`, `lethe.*`). **Firehose = wildcard subscription** (`*`, `*.*.failed`, `hermes.*`), never a separate emitted stream. **Emit the full lifecycle always** (free when unsubscribed — §2 fast-track).

---

## 2. The table

Columns: **Canonical name** · **Family** (L=call-lifecycle/hold-eligible, S=state-change/passive) · **Emitter (phase)** · **Key consumers** · **Supersedes** (prior/provisional name).

### 2.1 `artemis.*` — core / native functions

| Canonical name | Fam | Emitter (phase) | Consumers | Supersedes |
|---|---|---|---|---|
| `artemis.bash.requested` | L | artemis_bash (P6) | safety-gate Transformer (stub→V4/5); Argus firehose | `bash.call_started` |
| `artemis.bash.succeeded` | L | artemis_bash (P6) | Listeners; firehose (**`exit_code` + `was_trimmed` in payload** — bash execution outcome rides here) | `bash.call_completed` |
| ~~`artemis.bash.failed`~~ | — | **DROPPED (Opt-A, post-compact 2026-05-27 — see §5)** | non-zero exit = `.succeeded` w/ `exit_code != 0`; inability-to-run → `RejectError`; gate-block → `.rejected` | — |
| `artemis.bash.rejected` | L | artemis_bash (P6) | cleanup Listeners; firehose | (safety gate `exit-closed`) |
| `artemis.bash.queued` | S | bash queue (P6) | queue-ping Listeners | `bash.call_queued` |
| `artemis.bash.command_classification_chain` | L | (reserved) | **RESERVED V5** — no V3 hold consumers | line 313 reserve |
| `artemis.timer.registered` | S | timer (P2 core) | firehose | — |
| `artemis.timer.fired` | S | timer (P2 core) | the registering caller (a fire = caller pipeline entry) | — |
| `artemis.timer.cancelled` | S | timer (P2 core) | firehose | — |
| `artemis.timer.caught_up` | S | timer restart-catch-up (P2/P8) | observers (downtime catch-up marker) | §5 "`caught_up` marker" |

> **Timer events are ALL passive (W1, confirmed 2026-05-27).** No hold-eligible `artemis.timer` base in V3 — there is no transformer-gated timer *action*; a timer *fire* is a pipeline entry to the caller, and THAT caller-action carries its own lifecycle if hold-eligible. (Dropped the earlier `artemis.timer.requested` lifecycle.)
| `artemis.config.reloaded` | S | artemis_config_reload (P1→P2 bus) | ALL subsystems + plugins (re-read config) | (P1 stub broadcast) |
| `artemis.schedule.requested` | L | scheduled-msg infra (P8/3-P) | authority gate; firehose | — |
| `artemis.schedule.succeeded` | L | scheduled-msg infra (P8/3-P) | firehose | — |
| `artemis.schedule.failed` | L | scheduled-msg infra (P8/3-P) | firehose | — |
| `artemis.schedule.rejected` | L | scheduled-msg infra (P8/3-P) | firehose | — |
| `artemis.schedule.fired` | S | scheduled-msg daemon timer (3-P) | → emits a `hermes.message.requested` (internal-send) | — |
| `artemis.schedule.cancelled` | S | artemis_cancel_schedule (P8) | teardown-parity (LC-T34) observers | — |
| `artemis.close.requested` | L | artemis_close (P8) | authority predicate (gate); firehose | — |
| `artemis.close.succeeded` | L | artemis_close (P8) | → `argus.session.deregistered`; cancels session's scheduled rows | — |
| `artemis.close.failed` | L | artemis_close (P8) | failure-protocol; firehose | — |
| `artemis.close.rejected` | L | artemis_close (P8) | firehose (peer/ancestor blocked) | — |
| `artemis.relaunch.requested` | L | artemis_relaunch (P8) | authority predicate (gate); firehose | — |
| `artemis.relaunch.succeeded` | L | artemis_relaunch (P8) | → `argus.session.registered` (after launch-verify, §4) | — |
| `artemis.relaunch.failed` | L | artemis_relaunch (P8) | failure-protocol; **self-clean** (§4) | — |
| `artemis.relaunch.rejected` | L | artemis_relaunch (P8) | firehose | — |

### 2.2 `argus.*` — monitoring-core / session-state / health

| Canonical name | Fam | Emitter (phase) | Consumers | Supersedes |
|---|---|---|---|---|
| `argus.session.registered` | S | session registry (P2/3-P) — fires AFTER launch-verify | Sentinel, workforce, firehose | `hermes.agent_registered` |
| `argus.session.idle` | S | Sentinel (P4) | workforce, firehose | — |
| `argus.session.working` | S | Sentinel (P4) | firehose | — |
| `argus.session.stalled` | S | **lifecycle `StalledDetector`** (NOT Sentinel — see §5; canonical-name emit; bus-wiring v1.6-deferred, subscriber ready) | workforce (was `session_stalled`), recovery, firehose | `session_stalled` |
| `argus.session.ctx_changed` | S | statusline/budget per-turn path (P5) | **Lethe Listener (P9)**, firehose | `session.ctx_changed` (line 321) |
| `argus.session.deregistered` | S | session registry (P2/3-P/P8) | workforce (was `session_closed`), firehose | `hermes.agent_unregistered`, `session_closed` |
| `argus.session.launch_failed` | S | spawn primitive (3-P/P6) — launch-verify FAILED | Sentinel, parent alert (§4 self-clean signal) | **NEW (§4)** |
| `argus.alert.emitted` | S | Sentinel (P4), Budget (P5) | primary/CEO via internal-send | `argus.alert_emitted` (plan) → `.alert.emitted` (§5 `<subject>.<state>` shape) |
| `argus.budget.threshold_crossed` | S | Budget ladder (P5) | logging; any subscriber | (already canonical) |
| `argus.breaker.tripped` | S | reentry breaker (P2 core §7) | monitors; firehose | (already canonical) |
| `argus.plugin.failed` | S | plugin supervisor (P2 core §6) | monitors; firehose | (already canonical) |

### 2.3 `hermes.*` — Argus-Hermes plugin domain (Phase 3-P)

> **AUTHORITY = INLINE, EMITS = FLAT (R2 ratify-inline; #19 landed `4d385ec`; CEO-endorsed; AGREED v1.1 §2.1).** `hermes.*` lifecycle events are emitted **FLAT** (full-name observability `emit(...)`, registered **passive** — see §3), NOT via the two-phase `broadcast()` router. Send authority is enforced **INLINE** by the sealed sync `RouterGate.check()` + the §2.6 `HierarchyResolver`/`OP_RULE_REGISTRY` predicate (fail-CLOSED; returns a deny-verdict to the caller) — **NOT** a request-transformer (a transformer on the frozen `broadcast()` can't return a verdict to the caller → can't DENY → fail-OPEN; transformer-gating is **V4/V5-deferred** with bash's gate). `Fam=L` below = lifecycle SHAPE only; mechanism = flat-emit + inline-gate. (The earlier "Transformer (P2 CP-2)" wording was a mislabel — CP-2 = the Phase-2 *checkpoint*, not a pipeline transformer.)

| Canonical name | Fam | Emitter | Consumers | Supersedes |
|---|---|---|---|---|
| `hermes.message.requested` | L (flat) | send_message (3-P) | **inline `RouterGate`/§2.6 authority** (sync, fail-CLOSED — not a transformer); firehose | — |
| `hermes.message.succeeded` | L | send_message (3-P) — sent/ack'd (pending→ack) | Listeners (workforce was `hermes.message_sent`) | `hermes.message_sent` |
| `hermes.message.failed` | L | send_message (3-P) — pending→failed / DLQ | failure-protocol → send-keys fallback (§9) | — |
| `hermes.message.rejected` | L | send_message (3-P) — reachability/perm denied | cleanup Listeners; firehose | — |
| `hermes.message.read` | S | ack_message/read_message (3-P) — unread→read | workforce (was `hermes.message_read`) | `hermes.message_read` |
| `hermes.spawn.requested` | L | spawn (3-P) | authority gate; firehose | — |
| `hermes.spawn.succeeded` | L | spawn (3-P) — **only after launch-verify (§4)** | → `argus.session.registered` | — |
| `hermes.spawn.failed` | L | spawn (3-P) — launch-verify failed | **self-clean** + `argus.session.launch_failed` (§4) | — |
| `hermes.spawn.rejected` | L | spawn (3-P) | firehose | — |
| `hermes.kill.requested` | L | kill_agent (3-P) | authority gate; firehose | — |
| `hermes.kill.succeeded` | L | kill_agent (3-P) — routed to **P6 SIGKILL**, no orphan PID | → `argus.session.deregistered` | — |
| `hermes.kill.failed` | L | kill_agent (3-P) | failure-protocol; firehose | — |
| `hermes.kill.rejected` | L | kill_agent (3-P) | firehose | — |
| `hermes.schedule.*` | — | — | **see `artemis.schedule.*`** (core-owned; not duplicated in plugin ns) | — |

> Query-only tools (`list_agents`, `dlq_list`, `audit_query`, `budget_report`, `budget_set`, `register_name`, `deregister_name`) do NOT emit call-lifecycle events in V3. `register_name`/`deregister_name` produce the **state-changes** `argus.session.registered` / `argus.session.deregistered` (session-registry is monitoring-core domain, not plugin domain). `budget_set` is a control-plane write; the meaningful budget event remains `argus.budget.threshold_crossed`. Reserved: `hermes.register.*` / `hermes.budget_set.*` lifecycle (add here if a gate need emerges).

### 2.4 `workforce.*` — workforce plugin domain (crews / crewmates / errands)

**This is the resolution of Track A's provisional `argus.crew.*`** — crews/crewmates/errands are the **workforce plugin's** domain (separate manifest `name="workforce"`, separate dir, depends on `hermes`). Per the `<plugin>.*` rule + the `hermes.*` precedent, they are `workforce.*`, **not `argus.*`**.

| Canonical name | Fam | Emitter | Consumers | Supersedes |
|---|---|---|---|---|
| `workforce.crew.requested` | L | create_crew | §2.6 authority + collision gate (Transformer); firehose | `argus.crew.created` (.requested phase) |
| `workforce.crew.succeeded` | L | create_crew | Listeners; firehose | `argus.crew.created` (terminal) |
| `workforce.crew.failed` | L | create_crew | failure-protocol | — |
| `workforce.crew.rejected` | L | create_crew | cleanup (authority/collision blocked) | — |
| `workforce.crewmate.requested` | L | spawn_crewmate | §2.6 authority + name-collision gate; firehose | `argus.crew.crewmate_added` (.requested) |
| `workforce.crewmate.succeeded` | L | spawn_crewmate — **only after launch-verify (§4)** | → `argus.session.registered` | `argus.crew.crewmate_added` (terminal) |
| `workforce.crewmate.failed` | L | spawn_crewmate — launch-verify failed | **self-clean** + `argus.session.launch_failed` (§4) | — |
| `workforce.crewmate.rejected` | L | spawn_crewmate | firehose | — |
| `workforce.crewmate.removed` | S | crewmate kill/disband | crew-membership observers | `argus.crew.crewmate_removed` |
| `workforce.errand.requested` | L | dispatch_errand | authority gate; firehose | `errand_dispatched` |
| `workforce.errand.succeeded` | L | errand complete | Listeners | `errand_completed` |
| `workforce.errand.failed` | L | errand fail | failure-protocol | `errand_failed` |
| `workforce.errand.rejected` | L | dispatch_errand (gated) | firehose | — |
| `workforce.errand.auto_closed` | S | retention auto-close | observers | `errand_auto_closed` |

### 2.5 `lethe.*` — Lethe plugin domain (Phase 9)

Lethe in V3 is **alert-only** (ctx-monitor migration). It is primarily a **Listener on `argus.session.ctx_changed`** and **sends via `artemis_hermes_send_internal`** (→ `hermes.message.requested`). Its own domain event is optional/reserved:

| Canonical name | Fam | Emitter | Consumers | Notes |
|---|---|---|---|---|
| `lethe.ctx_threshold.crossed` | S | Lethe (P9) — on a ladder crossing | (observability only) | **RESERVED/optional** — Lethe alerts via internal-send; emit this only if observability wanted. Auto-`/compact` etc. = V5. |

---

## 3. What changes in the codebase (the emit-wiring worker's spec)

1. **`argus/plugin/event_router.py` `build_default_type_registry()`** — replace the PROVISIONAL block (lines 269-294). **KEY-CONVENTION (confirmed 2026-05-27 vs the frozen `broadcast()`):** the router exact-matches `is_hold_eligible(topic)` then **appends** the phase. So **hold_eligible keys are the BASE `<ns>.<action>`** (router yields `.requested`/`.succeeded`/`.failed`/`.rejected`); **passive keys are the FULL name** (emitted directly). This supersedes Track A's latent phase-suffixed hold_eligible keys (dormant bug — they'd double-suffix or fall through to passive). Final lists:
   - **passive** (`hold_eligible=False`, full names): `hermes.message.read`, **`hermes.message.requested`/`.succeeded`/`.failed`/`.rejected` (flat — #19 `4d385ec`, R2 ratify-inline)**, `argus.session.registered`, `argus.session.idle`, `argus.session.working`, `argus.session.stalled`, `argus.session.ctx_changed`, `argus.session.deregistered`, `argus.session.launch_failed`, `argus.alert.emitted`, `argus.breaker.tripped`, `argus.plugin.failed`, `argus.budget.threshold_crossed`, `artemis.timer.registered`, `artemis.timer.fired`, `artemis.timer.cancelled`, `artemis.timer.caught_up` (W1: ALL timer passive), `artemis.bash.queued`, `artemis.config.reloaded`, `artemis.schedule.fired`, `artemis.schedule.cancelled`, `workforce.crewmate.removed`, `workforce.errand.auto_closed`.
   - **hold_eligible** (`hold_eligible=True`, BASE `<ns>.<action>` — emitters `broadcast("<ns>.<action>", data)`, router appends phase): `artemis.bash`, `artemis.close`, `artemis.relaunch`, `artemis.schedule`, `workforce.crew`, `workforce.crewmate`, `workforce.errand`. Plus the reserved opaque full-name `artemis.bash.command_classification_chain` (W2: hold_eligible, no transformers → fast-tracks until V5). **~~`hermes.message`/`hermes.spawn`/`hermes.kill`~~ REMOVED (#19 `4d385ec`, R2 ratify-inline): hermes authority is inline (RouterGate/§2.6) + hermes.* emit flat, so these dormant two-phase bases were dead (grep-confirmed zero `broadcast("hermes.*")` / transformer registrations) → retired, kills the R1 footgun.** LANDED registry: **26 passive / 8 hold_eligible** (was 11 hold_eligible incl. the 3 hermes.* bases).
   - **Delete** the three `argus.crew.*` provisional names + their docstring/example references (lines 15, 280-282, 353-355 use `argus.crew.created` in docstrings — update to `workforce.crew`).
2. **`plugins/workforce/argus-plugin.toml`** `[[capabilities]] type="events"`:
   - `published = ["workforce.errand.requested", "workforce.errand.succeeded", "workforce.errand.failed", "workforce.errand.auto_closed", "workforce.crew.requested", "workforce.crewmate.requested"]`
   - `subscribed = ["hermes.message.succeeded", "argus.session.stalled", "argus.session.deregistered"]`
3. **`plugins/hermes/argus-plugin.toml`** `[[capabilities]] type="events"`:
   - `published = ["hermes.message.requested", "hermes.message.read", "hermes.spawn.requested", "hermes.kill.requested"]` (session register/deregister emit `argus.session.*`, declared by core)
   - `subscribed = []`
4. **Verify** no other source hard-codes the old names: `grep -rn "argus.crew\|message_sent\|message_read\|agent_registered\|agent_unregistered\|errand_dispatched\|errand_completed\|errand_failed\|errand_auto_closed\|session_stalled\|session_closed\|alert_emitted\|call_started\|call_completed\|call_queued\|ctx_changed" argus/ plugins/` → update each to the canonical name.
5. **No mechanism churn** — Track A's router (broadcast / register_*_callback / two-phase lifecycle) is FROZEN and untouched; this is a names-only edit to the registry + manifests.

---

## 4. Session-launch-verification as a taxonomy invariant (NEW — Kyle ~12:26 CDT)

Per `ceo-flag-artemis-session-launch-verification.md`: Artemis's spawn primitive MUST verify a spawned session reached an operational/ready state (past CC folder-trust + `--dangerously-load-development-channels` + MCP/sidecar init) before treating the spawn as successful; on failure, **fail loudly + self-clean**. This is expressed in the taxonomy as a binding invariant, not per-call-site logic:

- **Every spawn-class action** (`hermes.spawn.*`, `workforce.crewmate.*`, and any future session-spawn) emits **`.succeeded` ONLY after launch-verification passes** (the session is ready, registered). A spawn that is process-alive-but-wedged is **NOT** `.succeeded`.
- **Launch-verify failure → `.failed`** (loud, routed to the owning plugin's failure-protocol / parent), **plus the state-change `argus.session.launch_failed`**, **plus self-clean** (tear down the wedged session + its dir/registry entry — no zombie).
- `argus.session.registered` fires **after** launch-verify, so a registered session is by definition verified-operational.
- **Prefer deterministic gate-avoidance** (pre-trust dirs, launch flags) over post-hoc dialog-dismissal — but verification remains the backstop (new CC gates can appear on version bumps).
- **Property of the spawn primitive** — crews, workers, all future session types inherit it. (Wave-3 design item for TL-Hermes-Plugin's spawn path + Artemis-core spawn; folded into the spawn/lifecycle design.)

---

## 5. Decisions & rationale (judgment calls flagged for review)

- **`workforce.*` not `argus.*` for crews/crewmates/errands** — they're the workforce plugin's domain (verified: separate manifest `name="workforce"`). Follows `<plugin>.*` + the `hermes.*` precedent. Resolves the provisional. *(Highest-impact call — confirm at emit-wiring.)*
- **`argus.alert.emitted` (not the plan's `argus.alert_emitted`)** — §5's consistent state-change shape is `<ns>.<subject>.<state>` (`argus.breaker.tripped`, `argus.plugin.failed`, `argus.budget.threshold_crossed`). `alert.emitted` matches; `alert_emitted` collapsed subject+state. §5 outranks the plan body (line 321).
- **`argus.session.*` owns registration/stall/ctx** (not `hermes.*`) — session registry + monitoring is core/Argus domain even when a `hermes.*` *tool* triggers the transition. The plugin action (`hermes.spawn.*`) and the resulting session-state (`argus.session.registered`) are distinct events in distinct namespaces — both fire.
- **Scheduled messages are `artemis.schedule.*` (core), not `hermes.schedule.*`** — scheduling is a core timer-backed primitive; the *delivery* it triggers is a `hermes.message.requested`. Keeps the plugin from owning a core concern.
- **Added (missing from Track A's provisional registry):** `argus.session.ctx_changed` (Lethe's P9 trigger — would have blocked Phase 9), `argus.session.stalled` (Sentinel P4 / workforce subscriber), `argus.session.launch_failed` (§4), `artemis.timer.caught_up`, `artemis.bash.queued`, `artemis.config.reloaded`, the `artemis.schedule.*` + `artemis.close.*` + `artemis.relaunch.*` lifecycles.
- **Crew/crewmate reclassified** from Track A's 3 flat hold-eligible names to proper `.requested→{...}` lifecycles + a `workforce.crewmate.removed` state-change. Zero mechanism churn (registry-list edit only).
- **`artemis.bash.failed` DROPPED — Option A (post-compact 2026-05-27, resolving TL-Argus's Phase-6 #1 finding).** The FROZEN two-phase router models `requested → {succeeded | rejected}` (a GATE lifecycle; auto-`.succeeded` at gate-pass) and has **NO `.failed` terminal**. Rather than churn the frozen router (Opt-B), bash emits a **single `broadcast("artemis.bash")`** and carries execution outcome (`exit_code`, `was_trimmed`) **in the `.succeeded` payload**. This is also *semantically* right: a non-zero exit is a **successful bash action** (the command ran) with a non-zero exit code as data — not a failed action. The old `.failed` row conflated "command exited non-zero" with "the bash tool couldn't run the command"; the latter → `RejectError`/`.rejected`. **General pattern note:** `.failed` remains a valid terminal for actions whose failure is a *genuine async/deferred outcome not known at gate-pass* (`hermes.message.failed` = pending→DLQ; `*.spawn.failed` = launch-verify failed) — those emit `.failed` distinctly as a later event, NOT via the gate terminal. Bash is the synchronous special case (outcome immediate → payload). *(Coherence of the hermes.* lifecycle `.failed`/terminal emits under the frozen two-phase is being verified at the PM-Artemis #15 Track-P review.)*

- **`argus.session.stalled` emitter corrected to the lifecycle `StalledDetector` (post-compact 2026-05-27; TL-Argus C1b verify of the Phase-4 review).** My initial attribution "Sentinel Role (P4)" was WRONG: Phase-4 Sentinel emits only `.idle`/`.working` and **consciously does NOT stall-detect** (a deliberate V4-deferred gap per the plan). Stall-detection is the lifecycle `StalledDetector` (`argus/lifecycle/stalled.py`), which currently emits the V2 `session_stalled`. Fix: the Phase-4-fix worker renames its emit to the canonical `argus.session.stalled` (matching the C1a subscriber). **Known deferred gap (NOT a silent dead signal):** whether `StalledDetector` actually broadcasts on the event bus (vs. only audit/internal-signal) is v1.6-deferred — the canonical name + subscriber are wired now (road-network structure), the live end-to-end emit lands at v1.6. Documented here so the defined-but-not-yet-live signal is a conscious gap, not a silent one.

- **`hermes.*` authority = INLINE RouterGate, NOT a transformer (R2 ratify-inline; #19 `4d385ec`; CEO-endorsed `comms/2026-05-27-ceo-r2-endorsement.md`).** The Track-P review surfaced that the plugin gates send authority inline + emits `hermes.*` flat (not two-phase). Investigation (`comms/2026-05-27-pm-artemis-r2-hermes-authority-mechanism-analysis.md` §7) chose **ratify-inline (a)** over a core transformer **(b)**: the frozen `broadcast()` returns no verdict to the caller → a transformer can't DENY → fail-OPEN; the sealed sync `RouterGate.check()` already centrally interposes AND returns a fail-closed verdict. Transformer-based ENFORCEMENT deferred to V4/V5 (with bash's gate). **Premise-correction (#19 item-1, TL-Argus `comms/2026-05-27-tl-argus-19-item1-premise-finding.md`):** the F1-deeper "hardcoded `relationship` = a gap" was FALSE — `relationship='unrelated'` was DEAD/vestigial input; the real effective-sender authority is a DB-backed `HierarchyResolver` (sibling-PM explicitly DENIED, CEO-§13-approved `beb262a`). So the fix = kill the dead-hardcode footgun + a non-vacuous REVERT-PROVE of the real mechanism (no relationship computation needed). `send-as-authorized` (Kyle item-e) is therefore ALREADY V3-done + §13-approved. The `HierarchyResolver`↔`ancestor_walk` duplication → V4 cleanup (task #21).

**Review checkpoint:** this table is validated against actual call-sites when the emit-wiring worker runs (TL-Argus) — names that don't match a real emit/subscribe site get surfaced back to PM-Artemis (the table is the source of truth; call-sites conform to it).
