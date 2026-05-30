# Artemis V3 — Full-System E2E Test Harness

**Status:** BUILD COMPLETE — RUN GATED until [KYLE-GO]

**DO NOT RUN** until all of the following are met:
1. Patches A, B, C are merged + gate-2-clean
2. This harness passes TL-Argus gate-1 (isolation + litmus non-vacuity)
3. PM-Artemis gate-2 (isolation safety independent verification)
4. CEO/Kyle explicit go

---

## Directory structure

```
e2e-fullsystem/
  setup.sh               # Phase 1: create $E2E/$E2E_HOME, seed auth, export isolation env
  preflight.sh           # Phase 1.5: FAIL-CLOSED isolation guard (MUST pass before anything)
  install_litmus.sh      # Phase 2: A-S1 fresh install + artemis init + 3-bug litmus
  spawn_taxonomy.py      # Phase 4: A-S2/9/10/11 full topology spawn + verify
  stressors/             # Phase 5: A-S3..S8, S12 stress matrix
    hermes_seam.py       # Hermes seam contract (H-rows — PM-Hermes implements driver)
    a_s3_hooks_fire_e2e.py
    a_s4_routergate_acl.py
    a_s5_budget_ladder.py
    a_s6_supervisor_crash.py
    a_s7_lifecycle.py
    a_s8_audit_log.py
    a_s12_mcp_resources.py
  assert_clean_gate.py   # Phase 6: evaluate 15 criteria (plan §7 ①–⑮)
  teardown.sh            # Phase 7: kill all + scrub auth + remove $E2E + diff-check
  run_e2e.sh             # Top orchestrator (all phases, fail-closed)
  .gitignore             # Excludes .run/ and venv
  README.md              # This file
```

`.run/` is the runtime scratch directory (gitignored, never committed).

---

## Running

```bash
# Full run (gates must be met first — see above):
cd /home/claude/Projects/kyle-projects/argus
bash e2e-fullsystem/run_e2e.sh

# Isolated dry-validates (safe NOW — no install/spawn):
bash e2e-fullsystem/preflight.sh   # requires env from setup.sh
bash e2e-fullsystem/teardown.sh    # requires E2E set to a throwaway path
```

---

## BUILD/RUN boundary

| Phase | What | Safe now? |
|---|---|---|
| Static validation | ruff + pyright + bash -n | YES |
| preflight dry-validate | abort on live-~ probe | YES |
| teardown dry-validate | zero-residue on throwaway $E2E | YES |
| Full run | install + init + spawn + stressors + gate | GATED ([KYLE-GO]) |

---

## Isolation architecture

All E2E activity is confined to `$E2E = e2e-fullsystem/.run` (gitignored, temporary).

| Concern | Lever | E2E value |
|---|---|---|
| `~/.artemis`, `~/.claude`, `~/.local/bin` | `HOME=$E2E_HOME` | `$E2E/home` |
| `artemis.db` data dir | `ARTEMIS_DATA_DIR` | `$E2E/data` |
| Config root | `ARTEMIS_CONFIG_DIR` | `$E2E/.artemis` |
| Daemon TCP port | `ARTEMIS_PORT` | `8799` (NOT live 8765) |
| settings.json | `ARTEMIS_SETTINGS_PATH` | `$E2E_HOME/.claude/settings.json` |
| Plugins dir | `ARTEMIS_PLUGINS_DIR` | `<repo>/plugins` (read-only) |
| tmux session | dedicated | `artemis-e2e` (NOT live `claude`) |
| Hermes server | port `9898` + own data | harness-owned (start P3.5 / stop teardown) |

**The catch-all is `HOME=$E2E_HOME`**: statusline.py uses bare `Path.home()`, so
every bare-`~` reference is redirected into the throwaway home.

**NEVER touch:** live `~/.claude`, `~/.artemis`, `~/.local/bin`, ports 8765/9876,
or the `claude` tmux session. The `preflight.sh` abort catches any mis-configuration.

---

## Clean-gate criteria (plan §7 ①–⑮)

All 15 must pass for E2E CLEAN (any ❌ = FAIL = not cutover-ready):

1. ① settings.json `/doctor`-clean (Bug A fixed)
2. ② statusline renders under sh+bash, seeded original preserved (Bug C fixed)
3. ③ daemon boots clean, no admin-socket reconnect loop (Bug B fixed)
4. ④ every hook fires end-to-end (all 6 types)
5. ⑤ all spawned children governed (claimed + hierarchy + role)
6. ⑥ wake-push delivered to ≥1 live child (H-S5, Hermes seam)
7. ⑦ push-only: durable+no-auto-redeliver+pull-recoverable (H-S6)
8. ⑧ privilege gates fail-closed, zero slips (A-S4/H-S8)
9. ⑨ status single-source: uuid4 ids, contiguous seq, zero loss (H-S4)
10. ⑩ zero daemon errors under concurrency
11. ⑪ bounded RSS both daemons
12. ⑫ audit_log consistent + audit_query correct
13. ⑬ teardown parity: zero live-system writes, auth-cred scrubbed (LC-T34)
14. ⑭ every spawned session/crew/errand LAUNCHES+REGISTERS+COMMUNICATES at every level
15. ⑮ MCP resources caller-scoped+correct from every hierarchy level+crew, zero leakage

---

## Hermes seam contract

H-rows (H-S1..H-S8) are owned by **PM-Hermes**. This harness provides a clean
coordination seam in `stressors/hermes_seam.py`:

- `E2E_HERMES_URL` (default `http://127.0.0.1:9898`): isolated Hermes server URL
- `E2E_HERMES_DRIVER`: path to PM-Hermes broker-side driver (must be set before stressors)
- Driver must implement: `evict <session_name>` / `wake <session_name> <payload>` / `inbox <session_name>`
- H-S6 evict: driver closes `e2e-wk-a`'s SSE connection server-side; child process stays alive to reconnect

The Artemis-side stressors call `hermes_seam.evict_session()`, `hermes_seam.send_wake()`,
`hermes_seam.query_inbox()` to coordinate timing. PM-Hermes supplies the driver
and isolated server; this harness provides the interface.

---

## Spawn entry points (verified 2026-05-30)

| Primitive | Location | Signature | Notes |
|---|---|---|---|
| hierarchy spawn | `plugins/hermes/tool_shim.py:836` | `async def spawn(agent_id, role, parent_id=None)` | Async MCP tool; requires Hermes MCP context + live CallerContext |
| crew crewmate | `plugins/workforce/crews_tools.py:176` | `def spawn_crewmate(resolved, crew_name, prompt, name)` | MCP tool; requires ResolvedRequest |
| errand | `plugins/workforce/dispatch.py:250` | `def dispatch_errand(resolved, prompt, extra_args=None)` | MCP tool; parent_agent_id sealed from CallerContext |
| daemon internal | `artemis/daemon/supervisor.py:256` | `async def spawn(...)` | Used internally by `issue_launch` |
| interface def | `artemis/_interfaces.py:138` | `async def spawn(...)` | Protocol definition |

**Gate-1 assumption:** MCP spawn tools require a live CC session with Artemis
registered as MCP — they cannot be called as bare Python functions from this
harness. `spawn_taxonomy.py` drives spawns via the PRIMARY e2e-primary CC session,
which calls the tools naturally, and monitors outcomes via DB + tmux.

---

## Teardown guarantee (LC-T34)

`teardown.sh` must always run (via EXIT trap in `run_e2e.sh`). It:
1. Kills test daemon + Hermes + all `artemis-e2e` tmux children
2. **Scrubs** `$E2E_HOME/.claude/.credentials.json` (zero-overwrites then removes)
3. Removes `$E2E` and `$E2E_HOME` entirely
4. Runs a before/after fingerprint diff of live `~/.claude`, `~/.artemis`, `~/.local/bin`
5. Reports `DIFF_CLEAN` or `LIVE_WRITE_DETECTED` to `$E2E/logs/teardown_diff.txt`

The teardown refuses to run against the live home (hardened guard).
