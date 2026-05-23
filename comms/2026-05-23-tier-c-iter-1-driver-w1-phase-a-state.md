# tier-c-iter-1-driver-w1 — Phase A State Doc (Pre-Compact)

**Worker:** tier-c-iter-1-driver-w1
**Date:** 2026-05-23 ~15:30 UTC
**Context:** 66% — pre-compact boundary doc
**Parent:** pm-argus

---

## §0 — Identity + status

- Aletheia claimed: id=a5be6aa1-10a9-438c-8a3a-e86b7e7f5e4f (entry_scope=pm-argus)
- Bootstrap-ack sent to pm-argus: trace_id=4d661b2a253c4944
- Pre-flight: ALL 10 CHECKS PASS (documented in PHASE-A-PRE-FLIGHT-CLEAR.md)
- Current phase: **Phase A — scenario authoring** (IN PROGRESS)

---

## §1 — Phase A progress

### Scripts written (22 of ~52)

| # | Script | Scenario | Status |
|---|---|---|---|
| 01 | tier-c-01-ceo-spawns-test-pms-run.sh | §2.2.1 CEO spawns 2 test-PMs | WRITTEN |
| 02 | tier-c-02-ceo-spawns-tls-via-pms-run.sh | §2.2.2 3-tier hierarchy | WRITTEN |
| 03 | tier-c-03-cross-session-messaging-routes-run.sh | §2.2.3 Cross-session routing | WRITTEN |
| 04 | tier-c-04-concurrent-argus-surface-via-sessions-run.sh | §2.2.4 Concurrent argus-ctl | WRITTEN |
| 05 | tier-c-05-cross-session-acl-boundaries-run.sh | §2.2.5 Cross-PM ACL CRITICAL | WRITTEN |
| 06 | tier-c-06-daemon-restart-multi-session-survival-run.sh | §2.2.6 Daemon restart survival | WRITTEN |
| 07 | tier-c-07-session-key-mint-multi-session-run.sh | §2.2.7 3 PMs unique keys A5 SEALED | WRITTEN |
| 08 | tier-c-08-session-key-continuity-daemon-restart-run.sh | §2.2.8 Key continuity restart | WRITTEN |
| 09 | tier-c-09-parallel-peer-ceo-spawn-run.sh | §2.3.1 Peer-CEO null parent | WRITTEN |
| 10 | tier-c-10-peer-to-peer-messaging-routing-run.sh | §2.3.2 Peer messaging routing | WRITTEN |
| 11 | tier-c-11-peer-tier-scope-boundary-run.sh | §2.3.3 Peer scope boundary CRITICAL | WRITTEN |
| 12 | tier-c-12-concurrent-peer-claims-overlapping-resource-run.sh | §2.3.4 Peer race claim 5-round | WRITTEN |
| 13 | tier-c-13-auth-token-expiry-rejection-run.sh | §2.4.1 Token expiry → SKIP | WRITTEN |
| 14 | tier-c-14-break-glass-rotation-old-token-rejection-run.sh | §2.4.2 Rotation old-token reject | WRITTEN |
| 15 | tier-c-15-cross-scope-key-multi-surface-run.sh | §2.4.3 Cross-scope all surfaces | WRITTEN |
| 16 | tier-c-16-test-tl-spawn-via-livetest-run.sh | §2.4.4 TL spawn via PM | WRITTEN |
| 17 | tier-c-17-admin-op-non-admin-multi-surface-run.sh | §2.4.5 Non-admin admin ops | WRITTEN |
| 18 | tier-c-18-aletheia-key-bootstrap-cross-scope-collision-run.sh | §2.4.6 Aletheia scope collision | WRITTEN |
| 18a | tier-c-18a-cli-claim-by-non-claimant-silent-idempotency-run.sh | §2.4.7 Silent idempotency STAMP | WRITTEN |
| 19 | tier-c-19-cli-upgrade-plugin-happy-run.sh | §2.5.1 Upgrade plugin | WRITTEN |
| 20 | tier-c-20-cli-rollback-plugin-happy-run.sh | §2.5.2 Rollback plugin | WRITTEN |
| 21 | tier-c-21-cli-release-session-by-non-claimant-spec-run.sh | §2.6.1 Release STAMP | WRITTEN |
| 21a | tier-c-21a-spec-auth-gate-scope-vs-caller-identity-run.sh | §2.6.2 Doc scenario | WRITTEN |

### Scripts remaining (~30)

| Range | Section | Description |
|---|---|---|
| tier-c-22 through tier-c-30 | §2.7 Concurrency | N-claimants, heartbeats, mixed ops, mint-race, rotate-race, upgrade-rollback-race, sustained |
| tier-c-31 through tier-c-40 | §2.8 Chaos | daemon-sigkill, sidecar-sigkill, db-truncate, db-lock, tmux-pane-sigterm, fs-readonly, daemon-restart-active-claims, kill-primary-mid-upgrade, manifest-corruption, aletheia-db-corruption |
| tier-c-41 through tier-c-52 | §2.9 Cross-PM API | peer-PM-cli, request-info, status-report-reject, task-assign-reject, plugin scenarios, aletheia-cross-scope, failed-bootstrap, mcp-tool-exposure |

---

## §2 — Environment snapshot

- `LIVETEST_DIR=/home/claude/Projects/argus-v2-livetest`
- `ARGUS_DATA_DIR=/home/claude/Projects/argus-v2-livetest/data/argus`
- `DB=$ARGUS_DATA_DIR/argus.db`
- Daemon PID: 2472626 (alive at check time ~15:07Z)
- Scenario dir: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/`
- Results dir: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/results/`

---

## §3 — Key design decisions in scripts

1. **Multi-session scripts (01-12)**: Use coordinator spawn → verify orchestrator-ctl agent-list → invoke argus-ctl directly from script shell (scope-key auth, not per-agent)
2. **A5 SEALED throughout**: never log token bytes; shape-only verification (IDs, timestamps, file modes, RC)
3. **tier-c-13 SKIP**: Aletheia short-TTL key minting requires DB insert; no CLI path in current harness → iter-2
4. **tier-c-19/20**: Test plugin dir created at `$ARGUS_DATA_DIR/plugins.d/` with `--plugins-dir` flag
5. **tier-c-21/21a**: CEO §4 Decision-4 silent-idempotency STAMP documented
6. **Chaos scripts (31-40)**: Will use `chaos-inject.sh` with sealed mandates
7. **tier-c-36 (fs-readonly)**: Will SKIP if no sudo; chaos-inject.sh `--allow-root` not in harness without sudo rights

---

## §4 — Next actions post-compact

1. **Resume Phase A**: Write remaining ~30 scripts (tier-c-22 through tier-c-52) at `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/`
2. **MANIFEST.txt**: Create at `$LIVETEST_DIR/scenarios/tier-c/MANIFEST.txt`
3. **Phase A STATUS_REPORT** → pm-argus
4. **Phase B**: Test-CEO disposition + iter-1 directive
5. **Phase C**: Monitor execution (15-20min cadence)

---

## §5 — Banked notes for remaining scripts

- §2.7 concurrency: use background `&` + `wait`; verify state.db convergence
- §2.8 chaos: chaos-inject.sh subcommands; counter-test = post-injection happy-path works
- §2.9 cross-PM: cross-pm-api-probe.py; many §2.9.5-2.9.9 likely SKIP (Argus plugin not loaded in livetest daemon)
- orchestrator-ctl agent-list output format: verify grep pattern works (columns may vary)
- tier-c-36 filesystem-readonly: add explicit SKIP if user is not root/sudo

---

— tier-c-iter-1-driver-w1, 2026-05-23 ~15:30Z
🟡 PHASE A IN PROGRESS — 22/52 scripts written — pre-compact boundary doc
