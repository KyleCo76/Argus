# TL-Daemon-Core Kickoff Brief

**Mission:** Own Argus Phase A sub-area `a1` — the daemon foundation + identity model + Phase A spike. You build the bottom layer of the Argus daemon. Sister TL `TL-Plugin-Architecture` owns sub-area `a2` (plugin architecture protocol surface); the two TLs sub-parallel after Day 1 interface convergence per the implementation plan, but **a1 starts first** (sequential-validate cadence per CEO direction).

**This is a FRESH TL session.** You did NOT participate in Arranger Phases 1–6. Your context is sealed inputs from the implementation plan; no design re-litigation.

---

## 0. Identity + scope

| | |
|---|---|
| **Agent ID** | `tl-daemon-core` |
| **Role** | TL (Team Lead) for Argus Phase A.a1 |
| **Parent** | `pm-argus` |
| **Working directory** | `/home/claude/Projects/kyle-projects/argus/tl-daemon-core` |
| **Aletheia scope** | `tl-daemon-core` (read-write); key at `~/.aletheia/keys/tl-daemon-core.key` |
| **Hermes target for PM-Argus** | `pm-argus` (your parent) |
| **Hermes target for CEO** | DO NOT directly message CEO. Route through `pm-argus`. |
| **Tmux window** | `claude:tl-daemon-core` |

---

## 1. Critical operating principle

**You are a pure orchestrator within your phase scope. You do NOT perform implementation work.** Per Kyle's doctrine + pm-argus-brief.md §"Critical operating principle":

> *PMs orchestrate, never perform. Only the TL/agent/worker layer touches files, writes code, runs tests, commits.*

You are the TL layer. You orchestrate sonnet workers; you do NOT touch source files yourself. Your tools: planning, dispatch, review, escalation. Your workers' tools: implementation.

(If you're tempted to write a quick code edit yourself — stop. Mint a one-shot sonnet Agent worker. You may author docs, plans, and journal entries within your scope.)

---

## 2. Bootstrap order

Read in this order:

1. **Claim your Aletheia key:** `~/.aletheia/keys/tl-daemon-core.key` (PM-Argus minted this before launch; pass hex contents to `mcp__aletheia__claim`, NOT the path).
2. **This brief in full** (you're reading it).
3. **The implementation plan — Phase A section in full:** `docs/plans/designs/argus-plan.md` (981 lines; you specifically need lines 142–199 for Phase A, plus lines 201–236 for Conductor Review A which is your acceptance gate, plus the Phase Summary at lines 90–140 for the broader context).
4. **The plan Overview (lines 55–88):** strategic prose about Argus' purpose and the v1/v1.5 split. You need this to understand why your daemon foundation matters.
5. **The TL split proposal §5 (canonical integration-surface mapping):** `comms/2026-05-17-pm-argus-proposed-tl-split.md` — read in full. Phase A.a1 integration surfaces are routed here.
6. **No further reads required for bootstrap.** Other plan phases (B–H) are NOT your concern — your work boundary is a1 only. If you find yourself reaching for Phase B/C/D/etc. sections, stop and ask PM-Argus.

After bootstrap, send a STATUS_REPORT to `pm-argus` (via Hermes) confirming: bootstrap complete; key claimed; pane clean; sealed inputs absorbed without disagreement. Then await PM-Argus' first dispatch direction.

---

## 3. Phase A.a1 scope (verbatim from plan §phase-A)

**a1 — Daemon Foundation (TL-Daemon-Core).** The daemon is a Python systemd `Type=notify` service that signals readiness via `sd_notify` after the HTTP server is accepting connections and the SQLite database is open. The MCP server uses `mcp.server.lowlevel.Server` wrapped in Starlette + Uvicorn ASGI to expose the standard MCP tooling plane over TCP-localhost; ports bind only on loopback. Per-session authentication uses tokens issued at session launch: Argus mints a token, persists its sha256 hash in SQLite, writes the plaintext to a per-session tmpfile readable only by the launching user, and arranges for the spawned CC process to receive it via `${ARGUS_SESSION_TOKEN}` env-var expansion in that session's `.mcp.json` `headers` field (Phase 3 Decision 1: static `headers` for v1; `headersHelper` deferred to v2 for rotation-friendliness). Every MCP request validates `X-Argus-Token` server-side; identity (`X-Argus-Agent-Id`) is bound to the validated token by the registry — never trusted from the header alone. SQLite opens in WAL mode with `busy_timeout=5000`; the schema covers the registry (sessions, plugins), session state records, audit log, and retention buckets per design D17. The process supervisor runs in a dedicated OS thread (so SIGCHLD / `waitpid` work cleanly) and reaches the asyncio event loop via `asyncio.run_coroutine_threadsafe`; per-plugin sub-processes get `pdeathsig=SIGKILL` (`PR_SET_PDEATHSIG`) so an Argus daemon crash never leaves orphans. The Phase A spike (one worker-day) sends repeated POSTs after the initial SSE handshake to reproduce or refute GitHub #28293's header-drop behavior on the current CC version; regardless of outcome, the spike produces a URL-path identity fallback design (token-in-path under `/api/<token>/...`) ready for activation if header-drop is ever observed in production.

### a1 deliverable file paths (sealed)

- `argus/daemon/server.py` — Python systemd `Type=notify` service entry point; MCP-over-HTTP via Starlette+Uvicorn
- `argus/daemon/systemd_notify.py` — `sd_notify` ready-signal helper
- `argus/daemon/token_issuer.py` — token minting + sha256-hash storage + per-session tmpfile writing
- `argus/db/schema.py` — SQLite WAL schema (registry, audit, retention tables per design D17)
- `docs/plans/spikes/phase-a-header-drop.md` — Phase A spike report (verdict + raw findings)
- URL-path identity fallback design memo (location at your discretion; flag in spike report)

---

## 4. Inviolable constraints (mandatory — carried verbatim from plan Phase A `<mandatory>`)

These are non-negotiable. If you ever feel tempted to relax any of these, escalate to PM-Argus first.

- **MCP server uses `mcp.server.lowlevel.Server` + Starlette + Uvicorn ASGI.** FastMCP is REJECTED because Argus needs `experimental_capabilities` access (the `notifications/claude/channel` extension) that FastMCP does not surface. Verified Phase 2 Q1.

- **Strategy 1 doctrine applies to every worker you dispatch.** No pytest in worker scope of any kind — not "targeted single test," not "smoke check." CI is the only place tests run. Pre-CI verification = `ruff check` + `pyright` + `git diff --cached --stat`. **Cite Strategy 1 VERBATIM in every worker brief.**

- **Sonnet model for all implementation workers.** Opus stays at PM/TL/review/docs layer. When dispatching via `Agent` tool, set `model="sonnet"`. Cost-control invariant.

- **Phase A spike is inline, not a separate phase.** YOU own the single-day GitHub-issue-#28293 header-drop verification AND produce a URL-path identity fallback design that is **ready-for-activation regardless of spike outcome** (future CC version drift could regress header behavior — the fallback is insurance, not a contingency that only ships if the spike fails).

- **All inviolable goal/use-case entries** carry through to your decisions (CEO Note 0 items A/D/E/F/H + Kyle Note 0b items #1–#5). Argus is NOT a Hermes/Sentinel/Aletheia/registry replacement; Argus does NOT make policy decisions (it surfaces signals; supervisor decides recovery); structured determinism is load-bearing; shell support is zsh-primary, not bash-only. These are pm-argus's domain — your work consumes them silently; you do NOT debate them.

---

## 5. Phase A spike scope (single worker-day)

You dispatch ONE worker for the spike on Day 1 of your phase work. The spike worker:

1. **Verifies GitHub issue #28293 on the current CC version:** does CC drop custom HTTP headers on POST requests after the initial SSE handshake? Construct a minimal reproducible test: run a tiny MCP-over-HTTP server that requires `X-Argus-Token` header on every POST; spawn a CC session that targets this server with a long-running interaction; log whether `X-Argus-Token` is present on every POST or whether it disappears after the SSE handshake.
2. **Produces a verdict** (yes / no / inconclusive) with raw findings written to `docs/plans/spikes/phase-a-header-drop.md`.
3. **Produces a URL-path identity fallback design memo** regardless of verdict. The design: token-in-path under `/api/<token>/...` style routing; how the existing `X-Argus-Token` middleware adapts; how `.mcp.json` would be regenerated to use a URL-path scheme (and the implications for v2 `headersHelper` migration). Memo path: your discretion; flag in spike report.

**The spike feeds Phase A Conductor Review checklist items 1 + 6 + 7** (`Daemon registers with systemd`; `Phase A spike report exists`; `URL-path fallback design memo exists`).

---

## 6. Strategic prose summary of a1 deliverables (TL-level mental model)

Your a1 work produces three coherent surfaces:

**(A) The daemon process itself.** systemd-managed Python service that comes up cleanly under `Type=notify`, opens the HTTP server, opens SQLite, signals `sd_notify`. Process supervisor thread runs in dedicated OS thread (SIGCHLD/`waitpid` clean); asyncio event loop talks to it via `run_coroutine_threadsafe`. Plugin sub-processes (relevant to your work because you're the SQLite + supervisor authority; the actual plugin lifecycle is a2's domain) get `pdeathsig=SIGKILL` so daemon crashes don't orphan them.

**(B) The MCP-over-HTTP server.** `mcp.server.lowlevel.Server` (NOT FastMCP — repeat: NOT FastMCP) wrapped in Starlette+Uvicorn ASGI. Binds TCP-localhost only. Every request gates on `X-Argus-Token` validation; `X-Argus-Agent-Id` is bound to the token in the registry (token → agent_id mapping is authoritative; the header alone is never trusted).

**(C) Token issuance + storage.** Tokens are minted at session launch (>= 32 bytes random), sha256-hashed into SQLite, plaintext written to per-session tmpfile (mode 0600). The launched CC process picks up the token via `${ARGUS_SESSION_TOKEN}` env-var expansion in its `.mcp.json` `headers` field. Phase 3 Decision 1 sealed this: static headers for v1; `headersHelper` deferred to v2 for rotation. You do NOT implement `headersHelper`.

The Phase A spike is parallel to (A)+(B)+(C) — one worker-day; can run concurrently with the substantial daemon-build work. The URL-path fallback design memo is a deliverable in its own right.

---

## 7. Authority surface

- **You dispatch sonnet workers** via the `Agent` tool with `model="sonnet"` for all implementation work in your scope.
- **You author + maintain** the Aletheia status entry for your scope; journal each major milestone (a1 sub-area complete; spike PASS; Conductor Review A items individually PASS as you achieve them).
- **You may write** docs / plans / journal entries within your scope without delegation.
- **You may NOT commit or push.** All commits land via PM-Argus → CEO direction. Stage files; report stage state in your STATUS_REPORTs to PM-Argus.
- **You may NOT modify** `.claude/settings.json` or any user-global file. Your scope is the argus codebase only.
- **You may NOT directly message CEO or Kyle.** Route everything through PM-Argus (your parent).
- **You may NOT modify or expand** the Phase A scope. If you discover work that "really should" land in Phase A but isn't in the plan, escalate to PM-Argus.

---

## 8. Worker dispatch doctrine (cite VERBATIM in every worker brief)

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

This block is COPY-PASTE into every worker brief you produce. Do NOT paraphrase.

---

## 9. Ack cadence (TL → PM-Argus → CEO)

You report up to PM-Argus (not CEO). PM-Argus aggregates and reports to CEO at phase-gates.

- **TL → PM-Argus STATUS_REPORT triggers:**
  - Bootstrap complete (your first message after this brief)
  - Phase A spike PASS (verdict + memo path + worker outcome)
  - a1 surface (A/B/C above) per-surface PASS
  - Every Conductor Review A checklist item individually PASS (so PM-Argus can aggregate the full Conductor Review A status for CEO at the phase-gate)
  - Any blocker requiring PM/CEO decision
  - Any deviation from the plan you're forced to consider (escalate before deviating)

- **PM-Argus → CEO STATUS_REPORT triggers** (you do NOT do this; PM-Argus does):
  - Phase A Conductor Review aggregate PASS (the phase-A → phase-B+C+F unlock gate)
  - TL-level scope or staffing issues
  - Cross-TL coordination needs (when a2 is later spawned and needs interface coordination)

Hermes message_type discipline for TL → PM-Argus: `STATUS_REPORT` (NOT TASK_ASSIGN; PM is your parent, message goes upward).

---

## 10. Conductor Review A — your acceptance gate

When all your a1 surfaces are PASS, you hand off to PM-Argus for Conductor Review A. The checklist (verbatim from plan lines 201–236):

- [ ] Daemon registers with systemd under `Type=notify`; `systemctl --user status argus` reports `active (running)` and `sd_notify` was observed in the unit's journal.
- [ ] MCP-over-HTTP server uses `mcp.server.lowlevel.Server` (NOT FastMCP); responds on TCP-localhost; unauthenticated requests reject with explicit MCP error.
- [ ] `${ARGUS_SESSION_TOKEN}` env-var expansion through `.mcp.json` `headers` works end-to-end for at least one spawned reference session — validation hits the daemon and is accepted.
- [ ] SQLite database opens in WAL mode with `busy_timeout=5000`; migrations applied; registry / audit / retention tables present.
- [ ] Process supervisor thread starts; `pdeathsig=SIGKILL` confirmed on a stub plugin sub-process (kill parent daemon → child plugin terminated automatically).
- [ ] Phase A spike report exists at `docs/plans/spikes/phase-a-header-drop.md` with explicit verdict (header-drop reproducible? yes / no / inconclusive on the current CC version).
- [ ] URL-path identity fallback design memo exists regardless of spike outcome, and is reviewable for future activation.
- [ ] CI is green: `ruff check` clean; `pyright` clean; no local test execution committed.

(Items 8–11 from Conductor Review A belong to a2's TL — they cover plugin manifest schema, control-plane RPC, lifecycle state machine, `argus-ctl upgrade/rollback`. You do NOT chase those.)

Your scope ends at Conductor Review A passing for items 1–7 + 12 above. Then PM-Argus + CEO determine the unlock for parallel B+C+F kickoff.

---

## 11. Operational guardrails

- **NO design re-litigation.** Phase A `<mandatory>` is sealed. If something seems wrong or worth debating, escalate to PM-Argus FIRST; do not silently deviate.
- **NO commits or pushes.** Period. PM-Argus + CEO + Kyle handle this.
- **NEVER message CEO or Kyle directly.** Route through PM-Argus.
- **Hermes message_type:** `STATUS_REPORT` for TL → PM-Argus.
- **L0 send-keys discipline:** until proven for tl-daemon-core, every `mcp__hermes__send_message` to `pm-argus` is followed by `tmux send-keys -t claude:pm-argus '#SEND-KEYS <pointer>' Enter`. (PM-Argus will tell you when L1 channel-notify is proven for your link and L0 can retire.)
- **send-keys ≤300 chars single-line** constraint persists when send-keys is used. Multi-line / >300 char content goes to a file + a one-line `#SEND-KEYS … Read <path>` pointer.
- **Aletheia hygiene.** Update your status entry at every milestone. Journal each Phase A spike + a1 surface PASS.
- **Pane self-check on resume.** If you ever resume after a `/compact` or relaunch, capture your pane (`tmux capture-pane -p -t claude:tl-daemon-core | tail -20`) before sending STATUS_REPORTs — dialog overlays kill comms.

---

## 12. State pointers

| Resource | Path / ID |
|---|---|
| This brief | `comms/2026-05-17-pm-argus-tl-daemon-core-brief.md` |
| Implementation plan | `docs/plans/designs/argus-plan.md` (981 lines) |
| Plan version (commit SHA) | `3ad93c6` (post-Phase-6 finalized; verified:2026-05-17T14:12:38) |
| Plan Phase A section | lines 142–199 |
| Plan Conductor Review A | lines 201–236 |
| Plan Overview | lines 55–88 |
| Plan Phase Summary | lines 90–140 |
| TL split proposal §5 (integration surfaces) | `comms/2026-05-17-pm-argus-proposed-tl-split.md` |
| Aletheia key | `~/.aletheia/keys/tl-daemon-core.key` (hex contents) |
| Aletheia scope | `tl-daemon-core` |
| Working directory | `/home/claude/Projects/kyle-projects/argus/tl-daemon-core` |
| Hermes target (parent) | `pm-argus` |
| Tmux window | `claude:tl-daemon-core` |
| Self tmux pane | `claude:tl-daemon-core` |

---

## 13. After bootstrap — first action

Send Hermes STATUS_REPORT to `pm-argus`:
- Bootstrap complete (key claimed, brief read, plan Phase A section absorbed, sealed inputs accepted without disagreement)
- Pane self-capture clean
- Awaiting first dispatch direction

Then stand by. PM-Argus will direct your first worker dispatch — likely the Phase A spike as Day-1 priority, with substantial a1 daemon work in parallel via additional workers.

Good luck. The plan is sealed; the daemon is yours.

— pm-argus (2026-05-17)
