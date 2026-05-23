# Worker Brief — Tier C Harness §2.1.7 Multi-Session Harness Docs (W1)

**Worker ID:** `tier-c-harness-docs-w1`
**Class:** Documentation (sonnet 4.6, 200k ctx)
**Estimated wall-clock:** 20–30min
**Parent:** pm-argus
**Authority:** CEO #4 §13 STAMP §3 (`/home/claude/Projects/kyle-projects/argus/comms/2026-05-23-ceo4-section-13-stamp-tier-c-draft-1-harness-dispatch-auth.md`)
**Source design:** Tier C DRAFT-1 §2.1.7 (`/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-surface-testing-tier-c-draft-1.md`)
**Wave:** 4 (depends on §2.1.1-§2.1.6 LANDED; may stub-then-fill alongside §2.1.6)

---

## §0 — Scope

Author `MULTI-SESSION-HARNESS.md` — operator + worker documentation for the Tier C multi-session test harness.

**Deliverable:** `/home/claude/Projects/argus-v2-livetest/MULTI-SESSION-HARNESS.md` (~300-500 lines target; comprehensive but concise)

## §1 — Required content (per DRAFT-1 §2.1.7)

### §1.1 — Component overview

- Scripts: `livetest-multi-spawn.sh` (§2.1.1 W1), `livetest-multi-coordinator.py` (§2.1.2 W1), `chaos-inject.sh` (§2.1.4 W1), `cross-pm-api-probe.py` (§2.1.5 W1), `verify_multi_session_harness.sh` (§2.1.6 W1)
- Diagram (ASCII): test-CEO → coordinator → 1..N test-PMs/test-TLs/peer-CEOs; each connects to single livetest daemon via own sidecar
- File paths (all absolute):
  - Aletheia keys: `~/.aletheia-livetest/keys/<name>.key`
  - tmux windows: `livetest:<name>` (single `livetest` session, multiple windows)
  - Sidecar IPC: `$LIVETEST_DIR/run/orchestrator-livetest/sidecars/<name>/`
  - Component scripts: `$LIVETEST_DIR/bin/<script>`

### §1.2 — Setup checklist

1. Livetest daemon HEALTHY (`livetest-daemon-start.sh` ran + PID file alive)
2. Aletheia DB initialized (`livetest-aletheia-init.sh` ran + root key minted)
3. `$LIVETEST_DATA_DIR` set (env.sh sourced); points to argus-v2-livetest path
4. tmux running; `livetest` session exists (auto-created on first multi-spawn)
5. `argus-ctl` + `orchestrator-ctl` binaries in PATH
6. Smoke test PASS via `verify_multi_session_harness.sh` (Tier C iter-1 hard gate)

### §1.3 — Usage examples (with copy-pasteable command blocks)

1. **Spawn 2 test-PMs:**
   ```bash
   echo '[{"role":"test-pm","name":"pm-a","parent_id":"test-ceo"},{"role":"test-pm","name":"pm-b","parent_id":"test-ceo"}]' > /tmp/specs.json
   $LIVETEST_DIR/bin/livetest-multi-coordinator.py spawn --specs-json /tmp/specs.json
   ```

2. **Spawn CEO + 2 PMs + 2 TLs hierarchy:**
   - (Document the spec.json shape for 5-agent hierarchy)
   - test-ceo spawns first; then 2 PMs as test-ceo children; then 2 TLs as PM children
   - Coordinator may need multi-step invocation (one wave per tier)

3. **Spawn 2 peer-CEOs:**
   - Specs with `"parent_id":null` (or omitted) and `"role":"peer-ceo"`

4. **Run chaos injection:**
   - `chaos-inject.sh daemon-kill --pid $LIVETEST_DAEMON_PID` (sealed-mandate-gated)
   - `chaos-inject.sh db-corrupt --variant truncate`
   - `chaos-inject.sh tmux-pane-sigterm --window livetest:pm-a`

5. **Run cross-PM API probe:**
   - `cross-pm-api-probe.py setup`
   - `cross-pm-api-probe.py probe-cross-scope --peer-key <path> --target-session <id>`
   - `cross-pm-api-probe.py probe-hermes --peer-id pm-a --target-id pm-b`
   - `cross-pm-api-probe.py teardown`

6. **Run smoke verify:**
   - `verify_multi_session_harness.sh all` (full smoke)
   - `verify_multi_session_harness.sh spawn-2` (minimal)
   - `verify_multi_session_harness.sh n10` (N=10 stress validation)

### §1.4 — Teardown checklist

1. `livetest-multi-coordinator.py teardown --names "<comma-separated>"` (clean up specific children)
2. `livetest-teardown.sh` (full teardown of livetest env)
3. Verify: no orphan PIDs, no orphan tmux windows under `livetest`, no leftover Aletheia keyfiles under `~/.aletheia-livetest/keys/`
4. Optional: stop livetest daemon if rotating envs

### §1.5 — Known limitations

Cite from `/home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md`:

- **Concurrent sessions cap:** N≥10 validated (static analysis EXISTING-CAP-OK + smoke verify N=10 stress validates runtime); N≥50 NOT validated — re-check before scaling
- **agent_id uniqueness invariant:** ROUTER_HANDOVER=1 silently terminates prior sidecar if duplicate agent_id registers; harness MUST use distinct agent_ids per concurrent session (already enforced by launch scripts + coordinator dedup)
- **Admin REP serialization:** at N=50+ concurrent ctl invocations, the 5s default timeout could become tight (latency scales linearly); N=10 has 50x margin
- **Static-analysis-only sub-checks:** Linux IPC buffer limits, file-descriptor ulimit, FS latency — low-probability concerns at N=10; smoke validates runtime

### §1.6 — A5 SEALED operator reminders for chaos toolkit use

Reproduce verbatim from chaos-inject.sh sealed-mandate gates:

1. NEVER run chaos-inject.sh with `LIVETEST_DATA_DIR` unset
2. NEVER run if `LIVETEST_DATA_DIR` doesn't contain `argus-v2-livetest`
3. NEVER run with `--pid <PROD_DAEMON_PID>` — script refuses; operator must not bypass
4. NEVER run as root unless `--allow-root` (filesystem-readonly variant only)
5. NEVER capture session_key bytes/hash/hex/break-glass-token bytes in any operator log

## §2 — Disciplines

- **LC-T1:** all paths absolute.
- **LC-T4:** verify all referenced scripts exist + executable at documented paths.
- **A5 SEALED:** doc must NEVER contain example output that includes keyfile bytes/hex/token bytes.
- **Strategy 1:** docs are operator-facing; do NOT execute any commands as part of brief scope.
- **Brief-author full-consumption:** every command-block in §1.3 MUST be syntactically valid + path-checked (LC-T16 doctrine extends to docs).

## §3 — Pre-flight (step 1a)

```bash
test -f /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-spawn.sh && \
test -f /home/claude/Projects/argus-v2-livetest/bin/livetest-multi-coordinator.py && \
test -f /home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh && \
test -f /home/claude/Projects/argus-v2-livetest/bin/cross-pm-api-probe.py && \
test -f /home/claude/Projects/argus-v2-livetest/bin/verify_multi_session_harness.sh && \
test -f /home/claude/Projects/kyle-projects/argus/tier-c-harness-daemon-discovery-w1/DISCOVERY-VERDICT.md && \
echo "PRE-FLIGHT OK"
```

If any deliverable missing: STATUS_REPORT to pm-argus + halt (docs can't be authored without source deliverables to reference).

**STUB-THEN-FILL alternative:** if dispatched before §2.1.6 lands, author docs §1.1 + §1.2 + §1.4 + §1.5 + §1.6 stubs first; fill §1.3 §1.5 examples after §2.1.6 lands (parallel to §2.1.6 worker). PM-Argus decides dispatch sequencing.

## §4 — §13 surface

When MULTI-SESSION-HARNESS.md complete:
- **Primary:** Hermes STATUS_REPORT to pm-argus with file pointer.
- **Fallback:** L0 send-keys to `claude:pm-argus`: `#SEND-KEYS pm-argus §2.1.7 docs LANDED; Read /home/claude/Projects/argus-v2-livetest/MULTI-SESSION-HARNESS.md`

After STATUS_REPORT trace_id confirmed, `exit` clean.

## §5 — Out of scope

- Do NOT author §2.1.1-§2.1.6 (other workers).
- Do NOT execute any harness scripts.
- Do NOT modify daemon code.
- Do NOT spawn child agents.

## §6 — Commit discipline

`cd /home/claude/Projects/argus-v2-livetest && git commit -o MULTI-SESSION-HARNESS.md -m "docs(tier-c/harness/w1): MULTI-SESSION-HARNESS.md — operator + worker docs (§2.1.7 PR-A)"`
