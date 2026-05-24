# Tier D Wave-3 Worker Brief — §2.2 Sudo / Mock FS (tier-c-36)

**Worker:** `tier-d-w3-sudo-mock-fs`
**Class:** sonnet 4.6 PR-A worker (Kyle directive 22:20Z: sonnet DEFAULT for code workers)
**Parent:** pm-argus
**Date:** 2026-05-24
**Authorization:** CEO #5 Wave-3 COMBINED PARALLEL 2026-05-24 ~00:50Z
**Predecessor:** Tier D forward scope handoff §2.2; tier-c-36 ENV-LIMIT FAIL (requires sudo for mount)
**Mission:** Unblock `tier-c-36-chaos-filesystem-readonly-mid-write` via mock filesystem-readonly approach (tmpfs + bind-mount; no sudo needed). Target: tier-c-36 PASS → Tier C effective 39/42 = 92.9%.

---

## §0 — Aletheia bootstrap (LC-T14)

1. Read `~/.aletheia/keys/tier-d-w3-sudo-mock-fs.key` content + `mcp__aletheia__claim(key=<content>)`. A5 SEALED — never log/print key bytes.
2. Bootstrap-ack STATUS_REPORT to pm-argus within 5-10min.
3. Workdir: `/home/claude/Projects/kyle-projects/argus/tier-d-w3-sudo-mock-fs/`

---

## §1 — Pre-flight (5 checks)

1.1 `which mount tmpfs grep` + python imports
1.2 tier-c-36 script readable: `[ -f /home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-36-chaos-filesystem-readonly-mid-write-run.sh ]`
1.3 Daemon healthy (Wave-1 systemd supervisor): `systemctl --user status orchestrator-livetest > /dev/null 2>&1 && echo "supervisor active"`
1.4 Iter-5 driver Phase D (tier-c-36 evidence): `[ -f tier-c-iter-5-driver-w1/tier-c-iter-5-results.md ]`
1.5 Verify no `sudo` available: `sudo -n true 2>&1 | grep -q "password"` (expect no-sudo confirmed)

---

## §2 — Investigation scope (per Tier D handoff §2.2)

### §2.1 Known evidence
- tier-c-36 chaos: mount-readonly mid-write to test argus survives EROFS during state persistence
- Current script uses `sudo mount -o remount,ro <path>` → fails ENV-LIMIT (no sudo in livetest env)
- Recommendation per handoff: mock filesystem-readonly via tmpfs + bind-mount (no sudo needed)

### §2.2 Investigation hypotheses (per iter-N §13 HYPOTHESES DOCTRINE n=11+)

**H1:** tmpfs mount in user namespace works without sudo
- `mount -t tmpfs tmpfs <path>` may work in unprivileged user namespace OR with `unshare -r`
- If works: mount tmpfs at target dir + write data + then remount-ro → simulates EROFS

**H2:** chmod -w directory sufficient as mock
- Target dir = sidecar state dir; chmod a-w on dir prevents new file creation
- Lower-fidelity mock but no mount needed at all
- May not trigger same EROFS path as real mount-ro

**H3:** Python-level mock via `os.open` wrapper or FUSE
- Heaviest scope; defer unless H1+H2 both fail

**H4 (NEW):** Test re-architecture — skip mount entirely; trigger EROFS via fcntl/ioctl
- Simulate by opening file for write then closing fd; argus error-handling path NOT exercised
- Documents tier-c-36 as fundamentally requires-mount-test → keep as ENV-LIMIT
- Acceptable outcome if H1+H2+H3 not viable

### §2.3 Discovery method
1. Read tier-c-36 script + identify chaos-inject mechanism
2. Apply H1 first (tmpfs + unshare): verify no-sudo path works
3. If H1 fails, apply H2 (chmod -w): document fidelity gap
4. If H2 fails, apply H4 (acceptance as ENV-LIMIT with documentation upgrade)
5. LC-T28 awareness: cascade resolution may unmask additional issues
6. LC-T34 awareness: any new mount = teardown parity required (umount in teardown)

---

## §3 — Implementation

After H selected:
- Fix tier-c-36 script (likely `chaos-inject.sh` modification)
- LC-T32 revert-prove if fix touches `chaos-inject.sh` (shared infrastructure)
- LC-T34 teardown parity: new mount requires umount in teardown OR teardown-script update
- Document fix + revert-prove in `tier-d-w3-sudo-mock-fs/RESULTS.md`

---

## §4 — Acceptance criteria

- tier-c-36 PASS with no-sudo path (chaos triggers EROFS-equivalent during write)
- LC-T34 teardown parity restored (no stale mount/tmpfs persisting)
- LC-T32 revert-prove if shared-infrastructure fix
- OR: H4 documentation upgrade if mount-fundamental (acceptable outcome)

---

## §5 — Commit + §13 surface

- `git commit -o <paths>` discipline (PM commit -o flag DOCTRINE)
- Likely commit to livetest repo (chaos-inject.sh OR tier-c-36 script)
- Write `tier-d-w3-sudo-mock-fs/RESULTS.md`
- §13 STATUS_REPORT to pm-argus: "§2.2 sudo/mock fs ROOT CAUSE: <H#>; fix landed at <layer>; commit <SHA>; tier-c-36 <PASS|deferred-with-doc>."
- Worker post-§13 explicit-exit DOCTRINE: after §13 surface, send `exit` send-keys (PM will fire).

---

## §6 — Sealed disciplines (ALL banked DOCTRINEs apply per worker-self-applies n=8+)

A5 SEALED, LC-T1, LC-T14, LC-T21 (carrier), LC-T22 + EXTENSION (carrier), **LC-T28 DOCTRINE n=3 (cascade unmask)**, **LC-T32 DOCTRINE n=2 (revert-prove if shared infrastructure)**, **LC-T34 DOCTRINE n=2 (teardown parity for any new mount)**, **iter-N §13 HYPOTHESES DOCTRINE n=11+ (4 hypotheses; investigate before locking)**, worker-self-applies DOCTRINE n=8+, sonnet velocity DOCTRINE n=11+, PM commit -o flag, worker post-§13 explicit-exit, **sonnet default for code workers (Kyle directive)**.

---

## §7 — Timeline + budget

**Estimated scope:** Investigation + ~10-30 LoC fix at chaos-inject layer (OR documentation upgrade if H4)

**Estimated time (sonnet velocity DOCTRINE n=11+):** ~15-30min wall-clock

**Stall threshold:** 60min without commit progress = STAGE-STATE doc + Hermes ESCALATION

---

## §8 — References

- Tier D forward scope handoff: `comms/2026-05-23-pm-argus-tier-d-forward-scope-handoff.md` §2.2
- tier-c-36 script: `/home/claude/Projects/argus-v2-livetest/scenarios/tier-c/tier-c-36-chaos-filesystem-readonly-mid-write-run.sh`
- chaos-inject.sh: `/home/claude/Projects/argus-v2-livetest/bin/chaos-inject.sh`
- Wave-1 results (systemd parity reference): `tier-d-w1-daemon-supervisor/results.md`
- Wave-2 §2.6 results (similar chaos investigation pattern): `tier-d-w2-sidecar-kill-investigation/RESULTS.md`

---

— pm-argus, 2026-05-24 ~00:55Z (Tier D Wave-3 §2.2 sudo/mock fs; sonnet 4.6 PR-A; ETA ~15-30min; parallel with §2.3)

🟡 TIER D W3 §2.2 BRIEF READY — sonnet 4.6 — mock fs (4 hypotheses) — tier-c-36 unblock target
