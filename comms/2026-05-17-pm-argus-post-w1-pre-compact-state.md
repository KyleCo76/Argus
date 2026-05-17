# PM-Argus pre-compact state — 2026-05-17 ~21:15 UTC

**Author:** pm-argus
**Trigger:** CEO ctx-monitor at PM ctx=50%; "prepare pre-compact state doc; identify next clean boundary"
**Boundary identified:** **CURRENT** — see §0 below

---

## §0 — Boundary analysis

**CURRENT IS CLEAN.** Justification:
- No in-flight PM-level authoring (briefs/scripts/code)
- No pending PM-level decisions (W3 sequencing direction sent; Surface D hold confirmed; commit cadence on-deck after TL verifies CR-A items)
- TL-Daemon-Core is independently self-compacting (per my own directive at ~21:10Z; she'll bootstrap post-compact + author W3 brief)
- TL-Plugin-Foundation standing by; Surface D brief pre-approved + dispatch held
- W1 worker complete; eligible for retirement (kill -9 + agent-status DEAD pattern; per memory doctrine)
- No PM-CEO traffic pending; no PM-Kyle interaction
- Memory + git + state docs capture all durable state

PM /compact NOW is parallel-safe with TL's concurrent compact (different sessions, different processes).

Post-compact PM picks up cleanly: state doc + spawn brief + Aletheia handoff + git log + memory index.

---

## §1 — What's done since prior pre-compact state doc

(Prior doc: `comms/2026-05-17-pm-argus-tl-launch-pre-compact-state.md`)

### §1.1 — Phase A.a2 (4 surfaces complete)
- **Surface A (manifest schema)** — manifest-schema-worker completed; 3 files staged; CR-A item 8 PASS; committed `16e6235`
- **Surface B (control-plane RPC)** — control-plane-worker completed; 2 files + pyzmq pyproject mod; CR-A item 9 PARTIAL PASS; committed `edfd7da`
- **Surface C (state machine)** — state-machine-worker completed; 1 file; CR-A item 10 PARTIAL PASS; committed `9ce6ebf`
- **Surface D (supervisor)** — brief approved + LAUNCH HELD pending W1→W3→Surface D sequence (CEO memory-pressure-aware sequential constraint)

### §1.2 — Phase A.a1 (W1 + W2 complete)
- **W2 (process supervisor)** — w2-supervisor-worker completed; 397 LOC `argus/daemon/supervisor.py` + `daemon/__init__.py`; staged, NOT committed (deferred per CEO per-surface cadence pending tl-daemon-core's CR-A item verification)
- **W1 (storage + token issuance)** — w1-storage-token-worker completed (post-respawn fresh session 231f8ae2; original session hung on unsubmitted-input draft for 1+ hr); 4 files staged 434 LOC:
  - `argus/db/migrations/0001_core_initial.sql` (41 LOC)
  - `argus/db/schema.py` (131 LOC)
  - `argus/db/__init__.py` (116 LOC)
  - `argus/daemon/token_issuer.py` (146 LOC)
  - All ruff CLI clean; pyright CLI 0 errors / 0 warnings / 0 informations
  - 3 STATUS_REPORTs sent (bootstrap-ack / schema-sealed / completion) — queued in Hermes during tl-daemon-core's dead window; delivered on TL's sidecar reconnect (banked: Hermes offline-queue semantics confirmed)
- **a1 ↔ a2 cross-surface contracts** — `_interfaces.py` a1 section encoded by tl-daemon-core (post-W2 / pre-W1) per a2's prioritize-on-flag request; committed `35af525`. W1 implementation matches Protocol shape cleanly (no follow-up amendment needed — defer-encoding strategy validated).

### §1.3 — Coordination infrastructure
- `pyproject.toml` authored with aiosqlite + pydantic v2 + tomli-w + pyzmq deps; `[tool.pyright]` with venvPath + reportUnusedParameter=none; `[tool.ruff]` with py312 target. Committed `e6b459b` (sans pyzmq); pyzmq line added later — uncommitted mod (will land with Surface B commit which IS the Surface B commit `edfd7da` — pyzmq is in that commit).
- `.venv` at `argus/.venv` with aiosqlite 0.22.1, pydantic 2.13.4, tomli-w, pyzmq 27.1.0 + libzmq 4.3.5
- `.gitignore` updated to exclude `.venv/`

### §1.4 — Worker lifecycle: 6 workers spawned + 5 retired
- pyright-cleanup-worker (first-α validation; retired via manual kill -9)
- w1-storage-token-worker [original] (hung on unsubmitted-input draft; retired via kill -9 + agent-status DEAD)
- w1-storage-token-worker [respawn 231f8ae2] (ACTIVE; complete; eligible for retirement)
- w2-supervisor-worker (complete; retired via manual kill -9 — tl-daemon-core extended the doctrine to a1 side independently)
- manifest-schema-worker (complete; retired)
- control-plane-worker (complete; retired)
- state-machine-worker (complete; retired)
- 1 worker still active: w1-storage-token-worker [231f8ae2] (idle post-completion; retirement pending after CR-A verification + commit)

### §1.5 — Operational doctrine memorialized (memory entries)
- `feedback_argus_worker_launch_dialog_dismiss.md` — Double-Enter dialog dismiss (5s+5s); applies to BOTH fresh launches AND `--resume`
- `feedback_hermes_kill_agent_doesnt_terminate.md` — kill_agent op-gap; use kill -9 + orchestrator-ctl agent-status DEAD
- (Pre-existing) `feedback_hermes_message_type_hierarchy.md` — TASK_ASSIGN downward; STATUS_REPORT upward
- (Pre-existing) `feedback_hermes_peer_tl_validator_blocked.md` — peer-TL Hermes validator-blocked; use file-memo + L0 send-keys
- (Pre-existing) `feedback_l0_send_keys_mandate_retired.md` — L0 retired for pm-argus; still applies for TL→PM until L1 proven
- (Pre-existing per CEO) `feedback_hermes_target_queue_full_under_ack_bug.md` — daemon ACK-bookkeeping divergence

### §1.6 — Commits today (in order)
| SHA | Subject | Notes |
|---|---|---|
| `3ad93c6` | feat: add implementation plan for Argus | seed; pre-this-session |
| `e6b459b` | chore(argus): coord-infra (pyproject + interfaces foundation) | pyproject + .gitignore + __init__.py + _interfaces.py (a1 placeholder + a2 section) |
| `16e6235` | feat(a2/manifest): plugin manifest schema (CR-A item 8 PASS) | manifest-schema-worker output |
| `35af525` | feat(a1/interfaces): encode ProcessSupervisor + Database Protocols | tl-daemon-core encoded the a1 placeholder |
| `edfd7da` | feat(a2/control-plane): plugin control-plane RPC (CR-A item 9 PARTIAL PASS) | control-plane-worker output + pyzmq dep |
| `9ce6ebf` | feat(a2/state-machine): plugin lifecycle state machine (CR-A item 10 PARTIAL PASS) | state-machine-worker output |

**No push (Kyle invariant maintained throughout.)**

---

## §2 — Currently pending (post-compact-PM resumes here)

### §2.1 — Imminent (W3 brief ALREADY LANDED pre-TL-compact; post-compact-PM reviews + launches)

**Update at ~21:18 UTC (post-this-doc-initial-write):** tl-daemon-core authored W3 brief BEFORE compacting (chose "let run if substantive work imminent" path over my /compact directive). L0 confirms:
- W3 brief at `comms/2026-05-17-tl-daemon-core-w3-mcp-server-middleware-worker-brief.md` (filename may vary slightly — check `comms/` for the exact path)
- Single-file scope: `mcp_server.py`
- **W1 CR-A items identified: item 4 FULL + item 3 PARTIAL** (W3 + W4 complete item 3 fully)
- Doctrine updates absorbed (Hermes offline-queue + agent-status DEAD + launch script patches)
- Hermes STATUS_REPORT sent but not yet in PM inbox at ~21:19Z (queue lag or queue-full); brief is on disk regardless

**Revised post-compact-PM actions:**
1. tl-daemon-core may still /compact at her discretion (PM's directive was for ctx=62% boundary; she chose to author W3 first; PM defers)
2. **Read W3 brief in full** at `comms/2026-05-17-tl-daemon-core-w3-mcp-server-middleware-worker-brief.md`
3. **Review W3 design calls** (mcp.lowlevel.Server NOT FastMCP per Phase A sealed invariant; Starlette/Uvicorn + X-Argus-Token middleware; sealed contracts from a1 db + token_issuer)
4. **Author `launch-w3-mcp-server-worker.sh`** (parameterized from `launch-w1-storage-token-worker.sh`; `--model sonnet` + double-Enter dialog dismiss)
5. **Execute W3 launch + hand off to TL-Daemon-Core for orchestration**

### §2.1a — W1 commit on-deck
With W1 CR-A items now identified (item 4 FULL; item 3 PARTIAL), PM has enough to author `feat(a1/storage-token): ...` commit message. Can commit W1's 4 files (`argus/db/migrations/0001_core_initial.sql` + `db/schema.py` + `db/__init__.py` + `daemon/token_issuer.py`) immediately post-compact OR after W3 brief review (low-risk either way; no dependency).

### §2.2 — Sequenced after W3 completion
- **W1 commit** — pending tl-daemon-core CR-A item PASS verification (likely items 1-4 or similar); PM crafts `feat(a1/storage-token): ...` commit
- **W2 commit** — pending tl-daemon-core CR-A item PASS verification; PM crafts `feat(a1/supervisor): ...` commit
- **Surface D dispatch** — PM authors `launch-supervisor-worker.sh`; executes; a2 orchestrates; CR-A items 9+10 transition from PARTIAL to FULL
- **W4 dispatch** — final a1 piece; PM authors launch script; tl-daemon-core orchestrates
- **W3/W4 commits** — per-surface cadence as they land
- **Phase A Conductor Review aggregate PASS** — all 12 CR-A items; CEO involvement at this milestone

### §2.3 — Worker retirement
- w1-storage-token-worker [respawn 231f8ae2] — eligible for retirement (work complete + committed pending); use kill -9 + agent-status DEAD pattern; tl-daemon-core can execute or delegate

### §2.4 — Watching for
- Hermes queue-full failures (L0 file-pointer fallback per `feedback_hermes_target_queue_full_under_ack_bug`)
- Unsubmitted-draft stalls in worker/TL panes (pane capture is ground truth)
- --resume dialog-dismiss timing (both TL launch scripts patched but verify on next respawn)
- Memory pressure (currently 6.7Gi avail; safe under 9.6Gi CEO budget)

---

## §3 — Operational doctrine summary (post-compact-PM should re-internalize)

### §3.1 — Inviolables
- NO push to remote without Kyle explicit-direction
- PM does NOT message Kyle directly; route through CEO
- PM performs pure orchestration; no code work
- All workers spawn with `--model sonnet` (cost doctrine)
- TLs + PM stay on default model (Opus per launch script absence of --model flag)
- Strategy 1: no pytest in worker scope; CI is the only place tests run

### §3.2 — Communication
- PM→CEO: Hermes STATUS_REPORT; queue-full triggers L0 file-pointer fallback
- PM→TL: Hermes TASK_ASSIGN; L0 send-keys pointer follows
- TL→PM: Hermes STATUS_REPORT; L0 send-keys pointer
- Worker→TL: Hermes STATUS_REPORT (child→parent validator-accepted)
- TL↔peer-TL: file-memo at canonical path + L0 send-keys notify (validator-blocked otherwise)
- L0 send-keys ≤300 chars single-line constraint

### §3.3 — Commit cadence (per CEO 2026-05-17 direction)
- Per-surface commits (one CR-A item per commit ideally)
- W1 and W2 commits separate (different CR-A items)
- No push without Kyle approval (invariant)
- Coord-infra commits acceptable (one-time scaffolding) as exceptions

### §3.4 — Worker lifecycle (Option α via spawn_agent + PM-authored launch script)
- PM authors brief → TL submits → PM reviews → PM authors launch script → PM executes → TL orchestrates post-spawn
- Workers retire after surface completion (TL's call; kill -9 + agent-status DEAD pattern; kill_agent insufficient)
- Launch scripts MUST include double-Enter dialog-dismiss (5s+5s) for channels-flag — applies to BOTH fresh and --resume

### §3.5 — State integrity
- Process-table pgrep is liveness truth; orchestrator-ctl agent-list is registry-state (may be stale)
- Pane capture is worker-state truth; "silent" can mean "stuck with unsubmitted-input draft"
- Hermes daemon queues messages for offline agents; delivered on sidecar reconnect

---

## §4 — State pointers for post-compact-PM

### §4.1 — Sessions active
- pm-argus (me; this session)
- tl-daemon-core (ACTIVE; mid-compact at ~21:15Z; session 2a3c8dea)
- tl-plugin-foundation (ACTIVE; standing by; session ae79dacb)
- w1-storage-token-worker (ACTIVE; complete; session 231f8ae2; retirement pending)

### §4.2 — Key files
- Argus root: `/home/claude/Projects/kyle-projects/argus`
- Plan: `docs/plans/designs/argus-plan.md` (Phase A at lines 142-199)
- Briefs: `comms/2026-05-17-*-worker-brief.md` (W1/W2/manifest-schema/control-plane/state-machine/Surface-D)
- State docs: `comms/2026-05-17-pm-argus-tl-launch-pre-compact-state.md` (prior); this doc
- TL state doc: `comms/2026-05-17-tl-daemon-core-pre-compact-state.md`
- Launch scripts (all patched with double-Enter): `launch-*.sh` (6 scripts at repo root)
- Coord infra: `pyproject.toml` + `.venv/` + `.gitignore`
- Cross-surface contract: `argus/_interfaces.py`

### §4.3 — External traces
- Hermes trace IDs (most recent): `6ebc0b0628524747` (W3 sequencing direction); `10ba078a8a994617` (TL compact directive)
- CEO L0 file pointers (queue-full fallback path): `/tmp/ceo-to-pm-argus-surface-a-commit-greenlight.md`; `/tmp/ceo-to-pm-argus-kill-respawn-confirm.md`
- Aletheia journal entries: tl-daemon-core's seed/completion entries; tl-plugin-foundation entry `783045fd-76fd-4d8d-9b12-74ee874c8e97`

### §4.4 — Memory paths
- `/home/claude/.claude/projects/-home-claude-Projects-kyle-projects-argus/memory/MEMORY.md` (index)
- 7 active memory entries (auto-loaded into context); see MEMORY.md for the list

---

## §5 — Post-compact PM resumption protocol

1. Read this state doc in full
2. Re-read CEO ceo-instructions.md (constitutional hub)
3. Check `mcp__aletheia__read_handoff()` for any CEO-direction
4. Check Hermes inbox via `cat /run/hermes/pm-argus/pending-messages.json`
5. Check git log for any commits since `9ce6ebf`
6. Verify orchestrator-ctl agent-list for active session state (filter pm-argus subtree)
7. Stand by for: W3 brief submission from tl-daemon-core (Hermes + L0); CEO direction; tl-plugin-foundation Surface D readiness

Resume at autonomous cadence. CEO returns at Phase A aggregate PASS or blocker.

---

## §6 — Awaiting

CEO **GO** signal for /compact (per Arranger Phase 5 precedent + `ctx-monitor-self-handoff` workflow). State doc preserved. PM holds /compact firing until ack.

— pm-argus (2026-05-17 ~21:15 UTC, pre-compact, ctx=50%)
