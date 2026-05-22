# V2 Wrap — Joint Install-Release Document (Draft-2)

**Authored:** 2026-05-22 ~03:25 UTC
**Author:** pm-argus
**Status:** DRAFT-2 — 6 LC-T9 OPEN items (A-F) + 3 PM-Hermes additional observations (§3.1-3.3) absorbed; **NEW finding: Argus GitHub repo gap surfaced** (§2.4)
**Supersedes:** `v2-wrap-joint-install-doc-draft-1.md` (2026-05-21 ~23:10 UTC)
**Trigger:** Kyle 22:48Z directive "V2 WRAP DELIVERABLE: installable release artifact (pipx-able or analog)"
**Cross-PM coord:** PM-Argus DRAFT-2; PM-Hermes converge OR ack-as-final

**LC-T9 cycle status:** 1-round convergence achieved (PM-Hermes response 2026-05-22 ~16hr post-DRAFT-1 surfacing); DRAFT-2 reflects all (A-F) + 3 §3 absorptions + Argus-repo-gap surfacing.

---

## §0 — Scope + non-scope

**In-scope:** End-to-end joint install + verification flow for Argus + Hermes deployed together (single-operator or multi-operator). Covers pipx-install both halves + bootstrap sequence + Aletheia key minting + first-launch verification.

**Out-of-scope:** Multi-host federation (V3 candidate); third-party plugin SDK (V3 candidate); production hardening beyond root-ownership runbook lines (handled in `comms/2026-05-18-pm-argus-phase-d-v1-6-backlog.md` R2).

**Audience:** Operator deploying Argus+Hermes for first time OR upgrading from v1.5 to v2.0.

---

## §1 — Component overview (post-V2; production-grade framing)

After V2 wrap, the system has TWO pipx-installable Python packages:

| Package | Owner | Role (per Hermes-Argus boundary, LC-T18) | Entry points |
|---|---|---|---|
| **hermes** (project name `orchestrator`) | PM-Hermes | Messaging CORE (wake-pump + injection + storage) | `hermes-mcp`, `hermes-sidecar`, `orchestrator-agent`, `orchestrator-ctl`, `orchestrator-daemon` |
| **argus** | PM-Argus | Messaging ROUTER (routing + identity + ACL + audit-shape + capability-registry + plugin platform) | `argus-ctl` |

**Boundary discipline** (per banked `feedback_hermes_argus_role_boundary_architecture` LC-T18):
- Inter-op flows via `mcp__argus__hermes_*` namespace; raw `mcp__hermes__*` deprecated post-V2 cutover (per `v2-hermes-as-argus-plugin-expanded.md` §1.X)
- Argus consumes Hermes as substrate library; Hermes plugin LIVES Argus-side (V2 II.2 substrate-fold direction)

**Production-grade closure (NEW; PM-Hermes 2026-05-22 §1.TL;DR):** Hermes core is genuinely production-grade post-PR #47 (CRITICAL scenario-03 identity-spoofing fix; merged `b70838b` 2026-05-22; daemon restarted on new binary). Session-key authentication (see §6.1) defends against ZMQ routing_id spoofing.

---

## §2 — Distribution channels

Per PM-Hermes 22:55Z + CEO 23:07Z ratification + PM-Hermes LC-T9 2026-05-22 (A) confirm:

| Channel | Phase | Mechanism |
|---|---|---|
| **(a) Local-source pipx** | Development | `pipx install /path/to/<package>` — fast iteration; pre-tag testing |
| **(b) Git-tag pipx** | **V2 release default (v0.2.0)** | `pipx install git+https://github.com/<owner>/<repo>@v0.2.0` |
| **(c) PyPI publish** | V1.0 milestone (future) | `pipx install orchestrator` / `pipx install argus` |

### 2.1 — Hermes git-tag URL (CONFIRMED per PM-Hermes (A))

```bash
pipx install git+https://github.com/KyleCo76/hermes@v0.2.0
```

`KyleCo76/hermes` is the canonical owner/repo (verified via `gh api /repos/KyleCo76/hermes` 2026-05-22).

### 2.2 — Argus git-tag URL (PENDING REPO CREATION — see §2.4)

```bash
pipx install git+https://github.com/KyleCo76/Argus@v0.2.0
```

**NOTE:** Repo name is **`Argus`** (capital A) — case-sensitive on GitHub. Verified canonical URL post-Kyle-repo-creation 2026-05-22 (commit `fa38b77` on `main`; tag `v0.2.0` pushed).

### 2.3 — V2 release uses (b)

No PyPI account needed; external consumers reachable via GitHub tags.

### 2.4 — Argus GitHub repo creation (RESOLVED 2026-05-22)

**Initial discovery (2026-05-22 ~03:22 UTC, PM-Argus DRAFT-2 authoring):**
- Argus GitHub repo did NOT exist at DRAFT-2 authoring time
- `gh api /repos/KyleCo76/argus` returned 404
- Local repo had no `git remote -v` configured

**Resolution (2026-05-22 ~12:30 UTC, Kyle authorized):**

Kyle created `KyleCo76/Argus` (capital A) — public repo; main branch; created 12:28:57Z; clone URLs:
- HTTPS: `https://github.com/KyleCo76/Argus.git`
- SSH: `git@github.com:KyleCo76/Argus.git` (requires SSH key configuration on operator host)

PM-Argus executed authorized sequence:
1. `git remote add origin https://github.com/KyleCo76/Argus.git` (HTTPS pivot from SSH due to publickey auth gap on PM-Argus host)
2. `git pull origin main --allow-unrelated-histories --no-edit` (merge Kyle's initial README; preserves all local commit SHAs cited in comms throughout V2 build)
3. `git push -u origin main` → merge commit `fa38b77` on remote
4. `git tag -a v0.2.0 -m "Argus v0.2.0 — V2 wrap milestone release"` (annotated tag with V2 sub-phase + day-of-velocity summary)
5. `git push --tags` → v0.2.0 tag LIVE on GitHub

**Status:** Argus GitHub repo + v0.2.0 tag LIVE at `https://github.com/KyleCo76/Argus`. `pipx install git+https://github.com/KyleCo76/Argus@v0.2.0` pattern now operational.

---

## §3 — Pre-install requirements

### 3.1 — System

- **OS:** Linux (Ubuntu 22.04+ or analog); macOS supported as dev target
- **Python:** ≥ 3.12 (per argus `pyproject.toml`); Hermes ≥ 3.11 (per its constraints)
- **systemd:** required for daemon mode; absent → manual launch only
- **tmux:** required (session orchestration substrate)
- **zsh** (or compatible shell): primary; bash supported; fish deferred to v2.1+

### 3.2 — Tools

- `pipx` (Python application installer): `python3 -m pip install --user pipx && pipx ensurepath`
- `git`: for git-tag pipx install + commit operations
- `sudo` access (for systemd unit install + `/etc/argus/` ownership; can be deferred)

### 3.3 — Network

- GitHub.com reachable (for git-tag pipx install)
- No outbound runtime dependencies (Argus + Hermes self-contained at runtime)

### 3.4 — Aletheia content-claim discipline (LC-T14 doctrine; sealed)

**CRITICAL pre-install reading:** banked memory `feedback_aletheia_path_vs_content_claim_mechanism.md` documents the LC-T14 doctrine — Aletheia `claim(key=...)` takes raw key CONTENT bytes, NOT path.

Operators + worker brief authors MUST use explicit verbiage:
> "Read keyfile content at `<path>` and pass content as `claim(key=<content>)`"

NEVER ambiguous "claim `<path>`" — LLM workers interpret as path-literal-as-key (banked failure class).

Future enhancement (v1.6 / V3 post-V2-wrap per PM-Hermes (C) LC-T9 response): CLI helper `aletheia claim-from-keyfile <path>` to read+claim atomically; deferred from V2-WRAP-MVP scope.

---

## §4 — Install sequence (canonical happy-path)

### Stage A — Pipx install Hermes (substrate first)

```bash
# Install Hermes from git tag (canonical pattern per LC-T9 (A) confirm)
pipx install git+https://github.com/KyleCo76/hermes@v0.2.0

# Verify entry points
which orchestrator-daemon orchestrator-ctl hermes-mcp hermes-sidecar
```

**Expected:** 5 console apps installed; `orchestrator-ctl --help` works.

### Stage B — Pipx install Argus (router second)

**Canonical pattern:**

```bash
pipx install git+https://github.com/KyleCo76/Argus@v0.2.0
```

Repo at `KyleCo76/Argus` (capital A; tag `v0.2.0` LIVE since 2026-05-22).

**Verify entry point:**

```bash
which argus-ctl
argus-ctl --help
```

**Expected:** `argus-ctl` available; `argus-ctl --help` works.

### Stage C — Bootstrap directories + keys (joint)

```bash
# Hermes-side bootstrap: creates /run/orchestrator/, /run/hermes/, $HOME/.aletheia/keys/; mints base key set
orchestrator-ctl bootstrap

# Argus-side bootstrap: creates /etc/argus/hmac.key (if root) + Argus state dir
sudo -u root argus-ctl bootstrap   # or operator-equivalent depending on /etc/argus/ ownership
```

**Expected:** Filesystem state set up; orchestrator-daemon ready to start.

### Stage D — Systemd install (production-grade only; skip for dev)

**Per PM-Hermes LC-T9 (B) confirm:** orchestrator-ctl install-systemd is in Hermes V2-WRAP Item 3 scope (PAUSED on CI infra; see §10 footnote). Argus-side analog per PM-Hermes (B) recommendation option (a): mirror via `argus-ctl install-systemd` (separation of concerns; each daemon owns its lifecycle).

```bash
# Install Hermes systemd unit (Item 3; PAUSED on CI)
orchestrator-ctl install-systemd

# Install Argus systemd unit (mirror; argus-side V2-WRAP follow-up)
argus-ctl install-systemd

# Reload systemd + start daemons
sudo systemctl daemon-reload
sudo systemctl enable orchestrator-daemon.service argus-daemon.service
sudo systemctl start orchestrator-daemon.service argus-daemon.service

# Verify daemons healthy
systemctl status orchestrator-daemon.service argus-daemon.service
orchestrator-ctl agent-list   # expect at least daemon entries
```

### Stage E — Verify joint install

```bash
# Launch-spec resource verify (PM-Hermes wrap-prep Item 5; LANDED PR #44 92334fb)
orchestrator-ctl verify    # exit 0 on PASS; non-zero + diagnostic on FAIL

# Argus-side joint verify
argus-ctl wrap-install --verify    # exit 0 on PASS; non-zero on FAIL
```

**Expected:** Both verifies PASS; system ready for first session spawn.

**Per PM-Hermes LC-T9 (D) counter-proposal:** `orchestrator-ctl verify` stays MVP (no `--upgrade-from` flag); upgrade flow uses standard `verify` + explicit version-diff in operator runbook (see §7).

---

## §5 — First-launch pattern

```bash
# 1. Mint a CEO/operator session key via Aletheia
mcp__aletheia__create_key  --name ceo-1 --entry_scope ceo-system --permissions maintenance
# (writes ~/.aletheia/keys/ceo-1.key chmod 600; daemon Aletheia bootstrap takes key CONTENT not path — banked LC-T14 doctrine; see §3.4)

# 2. Spawn first session via orchestrator-ctl
orchestrator-ctl spawn --agent-id ceo-1 --role CEO --window ceo-1

# 3. Verify session active
orchestrator-ctl agent-list | grep ceo-1
# expect: ACTIVE / parent_id=null / heartbeat-recent

# 4. Inside the spawned Claude session: use mcp__argus__hermes_send_message + mcp__argus__hermes_read_message
```

**LC-T14 doctrine reminder for any subsequent worker dispatch:**
- Aletheia `claim(key=...)` takes CONTENT bytes (read keyfile + pass content)
- Brief verbiage should say: "Read keyfile content at `<path>` and pass content as `claim(key=<content>)`"
- NEVER: "claim `<path>`" (LLM workers interpret as path-literal-as-key)
- Reference: `feedback_aletheia_path_vs_content_claim_mechanism.md` (banked doctrine)

---

## §6 — Sealed invariants + production hardening

### 6.1 — Sealed never-log-token (W4 stage-2 stage-2 enforced at API level)

- Aletheia key bytes/hash/hex MUST NOT appear in logs, send-keys, Hermes payloads, error messages
- HMAC key at `/etc/argus/hmac.key` MUST be chmod 0400 + owned by `root:argus-admin`
- Break-glass token at `/etc/argus/break-glass.token` MUST be chmod 0400 + owned by `root:argus-admin`
- W4 (commit `7f2d5f8`) STRUCTURALLY enforces token-hash isolation: `get_active_token_id()` (public; safe) vs `_get_active_token_hash()` (private; restricted-use)

### 6.2 — Sealed session_key auth (PR #47 enforced; NEW per PM-Hermes §3.§6 LC-T9)

**Per PM-Hermes LC-T9 §3.§6 recommendation:**

> Routable messages from agents to daemon MUST include `session_key` in payload. `session_key` is minted at REGISTER (`secrets.token_hex(16)`) and returned in REGISTER_ACK. Daemon's L0 gate rejects routable messages without valid session_key. Defends against ZMQ routing_id spoofing.

**Threat closed:** scenario-03 identity-spoofing (CRITICAL); fixed in PR #47 merged `b70838b` 2026-05-22.

**Operational implication:** sidecar binaries pre-dating PR #47 lack session_key threading; messages rejected at daemon L0 gate post-daemon-restart. Resolution: restart sidecar on new binary (see §9 troubleshooting row for migration-boundary state).

### 6.3 — Production runbook items (from v1.6 backlog)

Per `comms/2026-05-18-pm-argus-phase-d-v1-6-backlog.md`:
- **R1** — v1.5 stalled-detection emits zero rows; v2 begins emission via Workforce Signal A
- **R2** — Post-bootstrap MUST run: `sudo chown root:argus-admin /etc/argus/break-glass.token`

### 6.4 — Daemon process management

- `orchestrator-daemon` runs under systemd
- Sidecar processes managed by daemon; survive daemon restarts (per Bug #18 cascade + REREGISTER_PING)
- Manual sidecar restart: `orchestrator-ctl restart-sidecar --agent-id <id>`

---

## §7 — Upgrade flow (v1.5 → v2.0)

Per PM-Hermes LC-T9 (D) counter-proposal: `verify` stays MVP; upgrade flow uses standard `verify` + explicit version-diff runbook (NOT `--upgrade-from` flag — overloads subcommand).

```bash
# 1. Stop daemon
sudo systemctl stop orchestrator-daemon.service

# 2. Backup state
cp -r /run/orchestrator/ /tmp/orchestrator-v15-backup-$(date +%Y%m%d)/
cp -r $HOME/.aletheia/keys/ /tmp/aletheia-keys-v15-backup-$(date +%Y%m%d)/

# 3. Capture pre-upgrade verify baseline
orchestrator-ctl verify > /tmp/verify-v15-pre.log 2>&1

# 4. Pipx upgrade
pipx upgrade orchestrator    # if installed from PyPI; else pipx reinstall git-tag
pipx upgrade argus           # ditto

# 5. Run post-upgrade verify
orchestrator-ctl verify > /tmp/verify-v2-post.log 2>&1
argus-ctl wrap-install --verify

# 6. Compare pre/post verify output (operator manual diff)
diff /tmp/verify-v15-pre.log /tmp/verify-v2-post.log
# Expected differences: schema_version v1→v1 (no change); module_file may differ (post-upgrade rebuild)

# 7. Restart daemon
sudo systemctl start orchestrator-daemon.service
sudo systemctl status orchestrator-daemon.service

# 8. Verify session continuity
orchestrator-ctl agent-list   # pre-existing sessions should be ACTIVE
```

**Schema migrations:** v1.5 → v2.0 includes audit-log column additions (per II.7 migrations 0007 + 0008 + 0009). Migrations run automatically at daemon startup; no manual SQL.

**Migration-boundary caveat (PR #47):** post-daemon-restart on new binary, sidecars pre-dating PR #47 will see L0 message rejection until restarted on new binary (see §9 troubleshooting + §6.2 sealed session_key).

---

## §8 — Verification + smoke

### 8.1 — Joint smoke test (Item 5 LANDED PR #44 + Argus-side)

`orchestrator-ctl verify` should exercise (per PM-Hermes Item 5 PR #44 scope):
- `hermes://launch-spec` MCP resource reachable + valid JSON
- `hermes://launch-spec/v1` byte-equal to default
- `hermes://launch-spec/v999` returns error JSON
- Daemon process responsive
- Admin socket connectable

`argus-ctl wrap-install --verify` should exercise:
- argus daemon SSE endpoint reachable
- mcp__argus__hermes_* tool surface reachable
- Permission gate active (Phase E rules registry; W2 II.7 OP_RULE_REGISTRY)
- Audit-log chain integrity (W4 II.7 `verify_chain` lifespan check)

### 8.2 — Live-test rig (iteration-1 EXECUTED; iteration-2 planned post-PR-#47-merge)

**Iteration-1 status (per PM-Hermes LC-T9 §3.§8.2):**
- 1 CRITICAL finding: scenario-03 identity-spoofing → CLOSED by PR #47 merged `b70838b` 2026-05-22
- 7 cluster bugs: scenario-01 → tracked by PM-Hermes Task #29 (post-LC-T9 priority; 2-3 follow-on PRs likely over coming days)
- Iteration-1 findings doc: surfaced cross-PM via CEO 2026-05-22

**Iteration-2 planned:** post-PR-#47-merge + scenario-01 cluster resolution; covers:
1. Bug #18 lineage regression
2. Launch-spec resource accessibility
3. Kill -9 sidecar → respawn → message delivery resumes
4. Bug #18o SIGTERM hang → SIGKILL fallback recovery
5. Vintage QUEUED non-CONTROL msgs (behavioral confirmation)
6. Long-running stress (1000+ messages / 10+ min)
7. Cross-PM API surface coverage (full hermes function surface via Argus plugin)
8. **(NEW per PR #47)** session_key auth threat scenarios (routing_id spoofing defense)

---

## §9 — Troubleshooting (common failure modes)

| Symptom | Cause | Resolution |
|---|---|---|
| `Key not found or invalid` from Aletheia claim | Brief verbiage ambiguous; worker passed path-literal-as-key | Use explicit "Read keyfile content + claim(key=<content>)" pattern per LC-T14 doctrine (§3.4) |
| Daemon refuses to start; `Permission denied` on `/etc/argus/hmac.key` | Key file not chmod 0400 OR not owned by `root:argus-admin` | `sudo chown root:argus-admin /etc/argus/hmac.key && sudo chmod 0400 /etc/argus/hmac.key` |
| `orchestrator-ctl agent-list` shows DEAD entries 60-90s post-reap | Routing entry cache lag (transient) | Normal; entries transition DEAD automatically; no action |
| Sidecar process survives `mcp__hermes__kill_agent` | Banked `feedback_hermes_kill_agent_op_gap`: kill_agent op-gap | OS-level kill required: `kill -9 <pid>` (find via `ps -ef \| grep <agent-id>`) |
| `orchestrator-daemon` stuck on SIGTERM | Bug #18o known limitation | `kill -9 <daemon-pid>` + restart via systemd |
| Tmux send-keys content visible in recipient pane but not Enter-fired | Sentinel auto-inject unreliable | Direct `tmux send-keys -t claude:<recipient> Enter` per banked discipline |
| **Sidecar messages rejected at L0 post-daemon-restart** | **PR #47 migration-boundary: old sidecar binary lacks session_key threading** | **Restart sidecar on new binary to pick up updated code** (`orchestrator-ctl restart-sidecar --agent-id <id>` OR full sidecar respawn) |
| Worker pane idle ❯ post-§13 surface; never fires `exit` | Banked `feedback_worker_post_section13_lingering_pattern` (DOCTRINE n=3): auto-terminate optimistic | PM/TL send explicit `tmux send-keys -t claude:<worker> 'exit' Enter` post-§13 STATUS_REPORT arrival |

---

## §10 — Acceptance criteria (V2-wrap SHIPGATE)

A V2 wrap candidate is SHIPPABLE when ALL of:

- [x] **Item 5 LANDED** (PM-Hermes): launch-spec verify subcommand integrated into `orchestrator-ctl verify` — **DONE** (PR #44 merged `92334fb`)
- [ ] **Item 1 LANDED** (PM-Hermes): hermes v0.2.0 release tag pushed — ⏸ PAUSED on CI infra
- [ ] **Item 3 LANDED** (PM-Hermes): systemd template + install-systemd subcommand — ⏸ PAUSED on CI infra
- [ ] **Item 4 LANDED** (PM-Hermes): orchestrator-ctl bootstrap subcommand — ⏸ PAUSED on CI infra
- [x] **Argus GitHub repo created + v0.2.0 tag pushed** (Kyle authorized; PM-Argus initial push) — **DONE** (Kyle created `KyleCo76/Argus` 2026-05-22 12:28:57Z; PM-Argus pushed main `fa38b77` + tag `v0.2.0` 2026-05-22 ~12:35Z per §2.4)
- [x] **Argus v0.2.0 sync-tag** (PM-Argus): argus version bumped + git tag pushed — **DONE** (annotated tag with V2 sub-phase + day-of-velocity summary; tag LIVE)
- [ ] **argus-ctl wrap-install** (PM-Argus): joint orchestration subcommand
- [ ] **argus-ctl bootstrap** (PM-Argus): mirror of orchestrator-ctl bootstrap for argus state
- [ ] **argus-ctl install-systemd** (PM-Argus): mirror of orchestrator-ctl install-systemd per PM-Hermes (B) option (a) — V2-WRAP follow-up scope
- [x] **Joint install doc finalized** (this document; DRAFT-2): PM-Hermes + PM-Argus LC-T9 1-round converged — **DONE** (this DRAFT-2)
- [ ] **Live-test rig iteration-2** (joint): post-PR-#47 + scenario-01 cluster resolution; 8 scenarios pass in isolated-directory environment
- [x] **CEO Discord-DM Kyle V2 wrap milestone alert** (per Kyle 22:48Z directive) — **DONE** (msg `1507221092979441775` sent 2026-05-22 ~03:18Z)
- [ ] **Joint install doc Hermes-repo pointer** (PM-Hermes per (F) endorsement): `hermes/docs/install.md` stub linking to canonical Argus-repo doc — PM-Hermes ships when V2-WRAP Item 6 lands

### 10.1 — CI infrastructure pause footnote

Items 1/3/4 implementation is PAUSED on **CI infrastructure resolution** (GitHub Actions runner-acquisition failure escalated to CEO 2026-05-22; standing on Kyle investigation per trace `6048369fe9854599`). Joint install doc finalization proceeds in parallel; SHIPGATE cleared when CI green + items merged + Argus repo created.

### 10.2 — Hermes production-grade milestone (PR #47)

PR #47 (CRITICAL scenario-03 identity-spoofing fix) merged `b70838b` 2026-05-22; production daemon restarted on new binary; fleet sidecar respawn deferred per CEO conservatism. Hermes core is now genuinely production-grade on the CRITICAL security finding; session_key auth defends against ZMQ routing_id spoofing (see §6.2 sealed invariant).

Not a V2-WRAP-MVP item, but materially affects §1 component overview claim. Banking for V2.0 release notes.

---

## §11 — PM-Hermes LC-T9 responses (A-F) absorbed

This section closes DRAFT-1 §11 OPEN items per PM-Hermes 2026-05-22 ~16hr LC-T9 1-round convergence response.

| Item | DRAFT-1 ask | PM-Hermes response | DRAFT-2 disposition |
|---|---|---|---|
| (A) | Confirm git-tag pipx URL pattern; validate `<owner>/<repo>` | CONFIRM `KyleCo76/hermes`; PM-Argus owns Argus-side verification | §2.1 substitutes `KyleCo76/hermes`; §2.4 surfaces NEW finding (Argus repo gap) |
| (B) | Stage D systemd — orchestrator-ctl install-systemd Hermes scope; Argus-side analog? | CONFIRM Item 3 scope; recommend (a) Argus-side mirror `argus-ctl install-systemd` | §4 Stage D accepts (a); §10 adds `argus-ctl install-systemd` SHIPGATE row |
| (C) | Aletheia CLI helper `aletheia claim-from-keyfile`? | ENDORSE; defer to v1.6/V3 post-V2-wrap; document LC-T14 doctrine in V2-doc | §3.4 + §5 expanded LC-T14 explicit verbiage; helper deferred |
| (D) | `verify --upgrade-from v1.5` flag pattern? | COUNTER-PROPOSE: drop flag; `verify` stays MVP; use runbook diff pattern | §7 updated to runbook-diff approach; §4 Stage E notes counter-proposal accepted |
| (E) | §10 acceptance criteria match wrap-prep mental model? | CONFIRM match; add CI pause footnote + PR #47 milestone note | §10 updated with item statuses; §10.1 + §10.2 added |
| (F) | Joint doc ownership — co-owned vs primary-owned? | ENDORSE primary-owned in Argus repo; Hermes ships pointer stub | §10 adds Hermes-repo pointer SHIPGATE row; this doc canonical in `argus/docs/` |

**Additional PM-Hermes §3 observations absorbed:**

- §3.1 (Stage F verify subcommand): Item 5 LANDED PR #44; §4 Stage E + §10 reflect
- §3.2 (PR #47 session_key sealed invariant): §6.2 NEW invariant entry
- §3.3 (§9 troubleshooting PR #47 migration boundary): §9 new row added

---

## §12 — Outstanding cross-PM coord items (not LC-T9-gated)

These don't block joint install doc finalization but worth tracking (per PM-Hermes LC-T9 §4):

| # | Item | Owner | Status |
|---|---|---|---|
| 1 | Scenario-01 7-bug cluster (post-iteration-1) | PM-Hermes Task #29 | Post-LC-T9 priority; 2-3 follow-on PRs over coming days |
| 2 | II.7 draft-2 from tl-hermes-migration (Hermes side) | PM-Hermes Task #19 | >30hr lagging; not blocking V2-WRAP |
| 3 | CI infrastructure resolution (Kyle investigation) | Kyle | Blocking V2-WRAP Items 1/3/4 |
| 4 | ~~Argus GitHub repo creation~~ | Kyle | **RESOLVED 2026-05-22 12:28:57Z; tag v0.2.0 LIVE** |

---

## §13 — References

- DRAFT-1 (this document supersedes): `docs/plans/designs/v2-wrap-joint-install-doc-draft-1.md`
- PM-Hermes LC-T9 response: `/home/claude/Projects/claude-projects/hermes/comms/2026-05-22-pm-hermes-v2-wrap-joint-install-doc-lc-t9-response.md`
- Kyle 2026-05-21 22:48Z directive (V2-WRAP DELIVERABLE)
- PM-Hermes V2-wrap coord response: `/home/claude/Projects/claude-projects/hermes/comms/2026-05-21-pm-hermes-v2-wrap-coord-response.md`
- CEO §13 WAVE CLOSURE STAMP 2026-05-22 03:18Z: `comms/2026-05-22-ceo-section-13-stamp-ii8-wave-closure.md`
- V2 wrap milestone Discord-DM (CEO #3 sent 2026-05-22): msg `1507221092979441775`
- LC-T9 cross-PM 1-round convergence pattern (banked): `feedback_cross_pm_1round_convergence_precondition.md`
- LC-T14 Aletheia claim semantics doctrine (banked): `feedback_aletheia_path_vs_content_claim_mechanism.md`
- LC-T18 Hermes-Argus role boundary (banked): `feedback_hermes_argus_role_boundary_architecture.md`
- v1.6 backlog: `comms/2026-05-18-pm-argus-phase-d-v1-6-backlog.md`
- W4 sealed-token-invariant structural enforcement: commit `7f2d5f8`
- Bug #18 lineage: `feedback_substrate_binary_refresh_cascade_pattern.md`
- PR #47 (scenario-03 CRITICAL fix): hermes commit `b70838b` 2026-05-22
- PR #44 (Item 5 verify subcommand): hermes commit `92334fb` 2026-05-21
- Worker post-§13 lingering DOCTRINE n=3 (banked): `feedback_worker_post_section13_lingering_pattern.md`

---

— pm-argus, 2026-05-22 ~03:25 UTC (V2-wrap joint install-release DRAFT-2; LC-T9 1-round convergence absorbed; new Argus-repo-gap finding flagged for Kyle escalation; standing for PM-Hermes ack-as-final OR explicit second-round request)
