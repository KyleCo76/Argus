# Cutover Drain & Session Hand-Back Runbook

**Context:** This runbook covers the managed-session hand-back step of a V1 → Artemis V3
daemon cutover. It is the operator guide for moving Argus-governed tmux sessions from the
V1 bash substrate into Artemis V3's `claimed_sessions` governance table.

---

## 1. Scope & Substrate Distinctions

### Two meanings of "drain"

**This runbook: managed tmux session hand-back.**
Plan §L1067's "drain" refers to transferring governance of named tmux sessions from the
V1 bash Sentinel substrate into Artemis V3's `ClaimManager` / `claimed_sessions` table.
The mechanism is `artemis-ctl claim-session` / `release-session` acting on the
`claimed_sessions` SQLite table (`artemis.db`).

**Out of scope: plugin-process drain.**
`ControlPlaneServer.send_drain` and `PluginSupervisor.shutdown_all` are daemon-internal
plugin lifecycle operations. Do **not** use them for session hand-back. They stop plugin
processes; they do not transfer tmux session governance.

### Two admin sockets

| Socket | Purpose |
|--------|---------|
| `ARTEMIS_CONTROL_SOCK` (path template: `/run/artemis/plugins/<name>/control.sock`) | Artemis V3 per-plugin UDS — used by the Artemis daemon and `artemis-ctl upgrade-plugin` / `rollback-plugin`. **Not used for session hand-back.** |
| `ipc:///run/orchestrator/admin.ipc` | V1 Hermes ZMQ admin socket, consumed by `artemis/hermes/admin_socket_client.py`. Relevant only to the V1-Hermes-retire path. **Do not use for session hand-back.** |

---

## 2. Preconditions

Before starting the drain:

1. **Artemis V3 daemon installed and migrated.**
   Install via `pipx install artemis` and confirm `artemis.db` has been initialised
   (migrations `0003_claimed_sessions` and `0010_claimed_sessions_launch_command` applied).

2. **Aletheia key present in environment.**
   `artemis-ctl claim-session`, `release-session`, and `force-release-primary` all call
   `verify_aletheia_key_from_env()` and exit 4 if the key is absent (LC-T21 zero-key-auth
   doctrine). Ensure `ALETHEIA_KEY` (or the configured env var) is set in the operator
   shell before running any ctl commands.

3. **tmux session names unchanged across cutover.**
   The claim key in `claimed_sessions` is `tmux_session_name`. `claim-session` runs
   `tmux has-session -t <name>` by default to verify existence. Session names **must not**
   be renamed between the V1 inventory snapshot (Step 1) and re-registration (Step 3).
   Use `--no-verify-tmux` only in automated contexts where the session was just created.

4. **Bash Sentinel and `ctx-monitor.sh` stopped and removed before installing Artemis V3.**
   There is no coexistence guard in the code. Running both substrates simultaneously will
   produce split-brain governance. Stop and remove the V1 Sentinel **before** the V3
   daemon starts.

---

## 3. Step 1 — Pre-Drain Inventory

Capture a snapshot of all currently-active managed sessions before quiescing anything.

**Option A — programmatic (preferred):**

```python
import asyncio
from artemis.claim.manager import ClaimManager
from artemis.db import get_db

async def list_sessions():
    db = await get_db()
    mgr = ClaimManager(db)
    for rec in await mgr.list_active():
        print(rec)

asyncio.run(list_sessions())
```

**Option B — read-only SQL:**

```sql
SELECT tmux_session_name, claim_type, status, claimed_by_agent_id, launch_command
FROM claimed_sessions
WHERE status = 'active';
```

Column provenance: `tmux_session_name`, `claim_type`, `claimed_at`, `released_at`,
`claimed_by_agent_id`, `status` from migration `0003_claimed_sessions`;
`launch_command` added by `0010_claimed_sessions_launch_command`.

Save the output to a file (e.g., `~/pre-drain-inventory.txt`) for the Step 4 verify
cross-check.

Note: there is no `artemis-ctl list-sessions` command. Use the SQL or programmatic path
above.

---

## 4. Step 2 — Quiesce

Stop new work from entering the old substrate:

1. Send the V1 bash Sentinel its stop signal (SIGTERM or your site's standard).
2. Stop `ctx-monitor.sh` if running separately.
3. **Do not kill tmux sessions.** Session names must remain alive and unchanged so that
   `claim-session` can verify them in Step 3.

The quiesce gate is the Sentinel stopping. Once it is down, no new sessions will be
auto-claimed by the V1 path.

---

## 5. Step 3 — Drain / Re-Register Per Session

Work through the pre-drain inventory list one session at a time.

### Sessions to carry forward (re-register governance)

```bash
artemis-ctl claim-session <tmux_session_name> [--agent-id <agent_id>]
```

- Exit 0: claim succeeded (new or idempotent re-activation).
- Exit 3: session previously vanished. Use `--force` only if you have verified the
  session is genuine (e.g., `tmux has-session -t <name>` confirms it is alive). The
  `vanished` safety guard prevents impostor sessions from silently reusing a trusted name.

Re-registering records governance in `claimed_sessions`. The `launch_command` column
will be NULL until the session re-launches under Artemis V3 (it is back-filled on a
future relaunch by Phases 2/4/8).

### Sessions to drain-not-carry (hand off and release)

```bash
artemis-ctl release-session <tmux_session_name>
```

- Exit 0: release succeeded (or idempotent if already released).
- Exit 2: no claim exists for this name (`NoActiveClaimError`).

### Primary lock

Re-establish the primary lock for the primary agent:

```bash
artemis-ctl acquire-primary --agent-id <primary_agent_id>
```

- Exit 0: primary claimed (new or idempotent re-claim).
- Exit 1: rejected (TTL not expired, suspended primary alive, or liveness probe failed).

If a stale or half-claimed primary lock blocks acquisition, clear it first:

```bash
artemis-ctl force-release-primary --by-agent-id <admin_agent_id> [--token <break_glass_hex>]
```

If `--token` is omitted, the command prompts interactively via `getpass`. Requires both
a valid Aletheia key (exit 4 if missing) and a valid break-glass token (exit 1 if
invalid). Then re-acquire:

```bash
artemis-ctl acquire-primary --agent-id <primary_agent_id>
```

Verify the primary heartbeat is accepted:

```bash
artemis-ctl heartbeat --agent-id <primary_agent_id>
```

- Exit 0: heartbeat accepted.
- Exit 1: agent_id does not match current primary (no-op).

### Note on `reclaim-session`

`reclaim-session` is a **break-glass PRIMARY takeover** command, not a generic
re-registration tool. It forcibly reassigns the primary session using a break-glass token
and `reclaim_session` logic from `artemis.lifecycle.yield_reclaim`. Do not use it in
place of `claim-session` for routine session re-registration.

---

## 6. Step 4 — Verify No Half-Claim

1. Re-run the Step 1 inventory SQL or `ClaimManager.list_active()`.
2. Confirm every carried session shows `status = 'active'` in `artemis.db`.
3. **Manual cross-check against V1 substrate inventory.** V1 and V3 are independent
   stores — there is no automated cross-substrate detector. Compare the pre-drain
   inventory (saved in Step 1) against the post-drain V3 inventory by hand to confirm
   all sessions are accounted for.

### `reconcile_on_daemon_restart` — NOT wired; do not rely on it

`artemis.state.observer.reconcile_on_daemon_restart` (observer.py:441) is an
in-daemon adoption walk that checks active claims against live tmux sessions on daemon
restart. Its docstring states it is "called once from server.py lifespan startup", but
this wiring has **not been implemented** (no import or call exists in the server lifespan
as of this writing). Do not rely on automatic startup adoption. Run the manual verification
above.

---

## 7. Step 5 — Rollback

### Code rollback

```bash
pipx install --force 'artemis==<prev_version>'
artemis-ctl restore-statusline [<ts>]
```

`restore-statusline <ts>` restores `~/.claude/settings.json` from a backup at
`~/.artemis/backups/` with the given epoch timestamp suffix. Omit `<ts>` to restore the
most recent backup.

### Session rollback realism

V1 has no `claimed_sessions` table. Sessions **cannot** be re-claimed back into V1's
governance model. Session rollback means:

1. Run `artemis-ctl release-session <name>` for each carried session (removes V3
   governance).
2. Restart the V1 bash Sentinel and `ctx-monitor.sh`.
3. Sessions continue running (tmux names are unchanged); V1 picks them up via its normal
   scan logic.

State is not fully symmetric: any `launch_command` data written to `claimed_sessions`
during the V3 window is lost on V1 restart (V1 has no equivalent column). This is
expected and acceptable during rollback.
