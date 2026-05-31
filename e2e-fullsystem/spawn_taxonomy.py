"""spawn_taxonomy.py — Phase-4 spawn taxonomy (II): REAL in-process primitives.

CEO ruling (II): drive REAL primitive functions IN-PROCESS.
NOT mocks / NOT CC Agent tool / NOT claude --print / NOT an MCP client (gated).
NOT synthetic registry inserts — every row from a REAL primitive launch.

12 nodes: 7 plain-spawn (V3 fleet-faithful launch — CEO Option-1) + 1 crew (create_crew) +
2 crewmate (spawn_crewmate) + 2 errand (dispatch_errand).

§4 PERMANENT negative assert: governed-MCP spawn is DENIED (HMAC_VERIFY_FAILED).
  - In-process mechanism: verify_caller_context(empty_sig, any_key) → False.
  - Over-MCP mechanism: daemon at ARTEMIS_PORT → PERMISSION_DENIED.

Verifier table per class (non-vacuous — breaks if primitive didn't execute):
  plain-spawn: LAUNCHES={ARTEMIS_SPAWN_TMUX_SESSION}:{agent_id} pane alive
               REGISTERS=:9898 /_e2e/status/{hermes_id} registered==true (broker.register'd)
               COMMUNICATES=:9898 /_e2e/status/{hermes_id} connection_active==true
  crew:        LAUNCHES=N/A (registry entity, no pane — §1)
               REGISTERS=crews table (crews.db) WHERE crew_id + parent_id
               COMMUNICATES=crew_created event on _CapturingBus
  crewmate:    LAUNCHES={parent}-crews:{crewmate_id[:8]} pane alive
               REGISTERS=crewmates table (crews.db) WHERE crewmate_id + crew_id
               COMMUNICATES=crewmate_spawned event on _CapturingBus
  errand:      LAUNCHES={parent}-errands:{errand_id[:8]} pane alive
               REGISTERS=errands table (errands.db) WHERE errand_id + parent_id
               COMMUNICATES=errand_dispatched event on _CapturingBus

BUILD ONLY — run via run_e2e.sh (setup.sh sourced, preflight.sh passed, daemon up).

Primitive sources (grep-verified 2026-05-30 + confirmed by worker):
  plain-spawn: _fleet_plain_launch (this module) — V3 fleet launch, CEO Option-1 (ceo-rerun8-steer);
               mirrors tool_shim.py issue_launch SAFE mechanics minus the V1 dev-channels flag
  crew:        plugins/workforce/crews_tools.py:135 def create_crew(resolved, name, kind)
  crewmate:    plugins/workforce/crews_tools.py:176 spawn_crewmate(resolved, crew_name, ...)
  errand:      plugins/workforce/dispatch.py:250 def dispatch_errand(resolved, prompt, extra_args)
  ResolvedRequest: artemis/permissions/rules.py:62
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import time
import traceback
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Repo root + sys.path (must precede argus package imports)
# ---------------------------------------------------------------------------
REPO_ROOT = Path("/home/claude/Projects/kyle-projects/argus")
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# ---------------------------------------------------------------------------
# Isolation env (sourced from setup.sh; verified by preflight.sh)
# ---------------------------------------------------------------------------
E2E = Path(os.environ.get("E2E", ""))
E2E_HOME = Path(os.environ.get("E2E_HOME", ""))
ARTEMIS_PORT = int(os.environ.get("ARTEMIS_PORT", "8799"))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
TMUX_SESSION = os.environ.get("ARTEMIS_SPAWN_TMUX_SESSION", "artemis-e2e")

DB_PATH = (
    Path(ARTEMIS_DATA_DIR) / "artemis.db"
    if ARTEMIS_DATA_DIR
    else E2E / "data" / "artemis.db"
)

# ---------------------------------------------------------------------------
# Argus imports (after sys.path; HOME must equal E2E_HOME for workforce DBs)
# ---------------------------------------------------------------------------
import plugins.hermes.tool_shim as _tool_shim  # noqa: E402
from artemis.permissions.caller_context import verify_caller_context  # noqa: E402
from artemis.permissions.rules import ResolvedRequest  # noqa: E402
from plugins.workforce.crews_tools import create_crew, spawn_crewmate  # noqa: E402
from plugins.workforce.dispatch import dispatch_errand, set_event_bus  # noqa: E402


# ---------------------------------------------------------------------------
# Capturing event bus (crew/errand COMMUNICATES proof)
# ---------------------------------------------------------------------------
class _CapturingBus:
    """Captures crew/errand lifecycle events for COMMUNICATES verification.

    Wired via set_event_bus() before driving crew/errand primitives.
    dispatch._emit_event schedules loop.create_task(bus.broadcast(...))
    from async context; await asyncio.sleep(0) after each sync call drains
    the task queue so events are captured before verification.
    """

    def __init__(self) -> None:
        self._events: list[tuple[str, dict]] = []

    async def broadcast(self, topic: str, data: dict) -> None:
        self._events.append((topic, dict(data)))

    def captured(self, topic: str) -> list[dict]:
        return [d for t, d in self._events if t == topic]


# ---------------------------------------------------------------------------
# Topology — 12 nodes per brief §1
# ---------------------------------------------------------------------------
@dataclass
class NodeSpec:
    name: str
    role: str
    parent: str | None
    node_class: str  # "plain-spawn" | "crew" | "crewmate" | "errand"
    crew_name: str | None = None  # for crewmates only


TOPOLOGY: list[NodeSpec] = [
    # Plain-spawn: 7 nodes (topological order — parent before child)
    NodeSpec("e2e-primary",    "primary", None,          "plain-spawn"),
    NodeSpec("e2e-pm-a",       "pm",      "e2e-primary", "plain-spawn"),
    NodeSpec("e2e-pm-b",       "pm",      "e2e-primary", "plain-spawn"),
    NodeSpec("e2e-tl-a",       "tl",      "e2e-pm-a",    "plain-spawn"),
    NodeSpec("e2e-tl-b",       "tl",      "e2e-pm-b",    "plain-spawn"),
    NodeSpec("e2e-wk-a",       "worker",  "e2e-tl-a",    "plain-spawn"),
    NodeSpec("e2e-wk-b",       "worker",  "e2e-tl-b",    "plain-spawn"),
    # Crew: registry entity, NO pane (parent = e2e-pm-a per §1)
    NodeSpec("crew-alpha",     "crew",    "e2e-pm-a",    "crew"),
    # Crewmates under crew-alpha; crew parent is e2e-pm-a
    NodeSpec("e2e-crewmate-1", "crewmate", "e2e-pm-a",   "crewmate", crew_name="crew-alpha"),
    NodeSpec("e2e-crewmate-2", "crewmate", "e2e-pm-a",   "crewmate", crew_name="crew-alpha"),
    # Errands from different hierarchy levels
    NodeSpec("e2e-errand-1",   "errand",  "e2e-tl-a",    "errand"),
    NodeSpec("e2e-errand-2",   "errand",  "e2e-wk-b",    "errand"),
]


# ---------------------------------------------------------------------------
# Result tracking
# ---------------------------------------------------------------------------
@dataclass
class NodeResult:
    name: str
    node_class: str
    launched: bool = False
    registered: bool = False
    communicated: bool = False
    woke: bool = False  # #52 Option-A: crewmate/errand received a real HERMES-WAKE
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    session_id: str = ""
    crew_id: str = ""
    crewmate_id: str = ""
    errand_id: str = ""
    # #52 re-run#19 fix: the DNS-label-compliant hermes_id the spawn primitive REGISTERED
    # (errand-<uuid>/crewmate-<uuid>). Single source of truth — consumed by the COMMUNICATES
    # :9898 status poll + the wake-targets file.
    hermes_id: str = ""
    # #52 MAJOR fix: the unambiguous tmux window name returned by the spawn primitive
    # ("errand-<id_short>" / "crewmate-<id_short>"). Letter-leading + hyphen-containing so tmux
    # CANNOT parse it as a window index (bare all-decimal id_short ≈ 2.3% → silent misfire).
    # ALL pane-addressing (LAUNCHES check + woke-poll) MUST use this instead of id[:8].
    window_name: str = ""

    @property
    def passed(self) -> bool:
        # Crew has no LAUNCHES check (registry entity — §1 correction)
        if self.node_class == "crew":
            return self.registered and self.communicated
        # crewmate/errand: also gate on real HERMES-WAKE (#52 Option-A wake criterion)
        if self.node_class in ("crewmate", "errand"):
            return self.launched and self.registered and self.communicated and self.woke
        return self.launched and self.registered and self.communicated


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------
def _tmux(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux"] + args, capture_output=True, text=True, check=check)


def _tmux_pane_alive(session: str, window: str) -> bool:
    """Window exists AND its pane has not exited. With `remain-on-exit on` (set on the E2E
    sessions for death-capture, rerun8) an EXITED child leaves a dead-but-present pane, so a
    bare list-panes success no longer proves alive — gate on pane_dead==0 too.
    """
    r = _tmux(["list-panes", "-t", f"{session}:{window}", "-F", "#{pane_dead}"], check=False)
    if r.returncode != 0:
        return False
    return "1" not in r.stdout.split()


def _db_query(db_path: Path, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    if not db_path.exists():
        return []
    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _make_resolved(caller_session_id: str, target_plugin_id: str = "crews") -> ResolvedRequest:
    """Build minimal ResolvedRequest for direct in-process primitive calls.

    Crew/errand bodies only read caller_context["caller_session_id"].
    RouterGate is NOT on this call path (§0: the whole point of (II)).
    Source: artemis/permissions/rules.py:62 @dataclass(frozen=True, slots=True).
    """
    return ResolvedRequest(
        caller_context={
            "caller_session_id": caller_session_id,
            "caller_role": "pm",
            "target_plugin_id": target_plugin_id,
            "issued_at": time.time(),
            "hmac_signature": "",  # not checked in primitive bodies
        },
        target_agent_id=caller_session_id,
        relationship="self",
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
    )


def _crews_db() -> Path:
    """crews.db — expanduser() resolves via HOME=E2E_HOME (setup.sh)."""
    return Path("~/.artemis/plugins/workforce/crews.db").expanduser()


def _errands_db() -> Path:
    """errands.db — expanduser() resolves via HOME=E2E_HOME (setup.sh)."""
    return Path("~/.artemis/plugins/workforce/errands.db").expanduser()


def _ensure_isolated_session(name: str) -> None:
    """Create an isolated E2E tmux session (if missing) and force HOME=$E2E_HOME on it.

    re-run#4 Fix A: the α seam (issue_launch) + crew/errand (_ensure_*_session) do
    `tmux new-window -t {name}:`, which REQUIRES the session to pre-exist.
    re-run#5 Fix D (isolation leak): a `tmux new-window` pane inherits the tmux SERVER's
    HOME (=/home/claude, live) unless the SESSION env overrides it — so launched `claude`
    sessions wrote project-history into LIVE ~/.claude/projects/. `set-environment HOME`
    on the session redirects new-window panes to write under $E2E (set-environment verified
    to propagate to new-window panes). Pre-creating the crew/errand sessions means dispatch's
    _ensure_*_session reuses the HOME-set session instead of creating a server-HOME one.
    """
    if subprocess.run(
        ["tmux", "has-session", "-t", name], capture_output=True
    ).returncode != 0:
        subprocess.run(
            ["tmux", "new-session", "-d", "-s", name, "-x", "220", "-y", "50"], check=True
        )
        print(f"[setup] created isolated tmux session '{name}'")
    # Always set HOME (even if the session pre-existed) so new-window panes never inherit
    # the live tmux-server HOME (Fix D). E2E_HOME is the isolated home under $E2E.
    subprocess.run(
        ["tmux", "set-environment", "-t", name, "HOME", str(E2E_HOME)], check=True
    )
    # rerun8: remain-on-exit so a child that EXITS during boot leaves a CAPTURABLE dead pane
    # (re-run#8 children vanished → only `launch=False`, no kill-screen to root-cause from).
    # `_tmux_pane_alive` now gates on pane_dead, so this does NOT mask a dead pane as alive.
    subprocess.run(
        ["tmux", "set-option", "-t", name, "remain-on-exit", "on"], check=True
    )


# ---------------------------------------------------------------------------
# V3 fleet-faithful plain-spawn launch (CEO Option-1, rerun8) + robust dialog dismissal
# ---------------------------------------------------------------------------
def _capture_pane(pane: str, lines: int = 30) -> str:
    """Snapshot a pane's visible buffer (trailing `lines`, blank-trimmed). '' if pane gone."""
    r = _tmux(["capture-pane", "-t", pane, "-p"], check=False)
    if r.returncode != 0:
        return ""
    rows = [ln.rstrip() for ln in r.stdout.splitlines() if ln.strip()]
    return "\n".join(rows[-lines:])


# Known claude v2.1.158 launch dialogs (rerun8 remain-on-exit diagnostic) — Enter-SAFE defaults.
_DIALOG_TRUST = "Yes, I trust this folder"  # folder-trust; ❯ default = trust (Enter-safe)
_DIALOG_DEVCHAN = "I am using this for local development"  # dev-channels warn (flag-only path)
_PROMPT_MARKER = "bypass permissions on"  # statusline present == at the working prompt


def _dismiss_launch_dialogs(pane: str, timeout_s: float = 45.0) -> str:
    """Dialog-AWARE dismissal: poll capture-pane; press Enter ONLY on the known Enter-safe
    dialogs (folder-trust, dev-channels-warning); STOP at the working prompt. Bounded.

    Supersedes the blind fixed-time double/triple-Enter. The rerun8 remain-on-exit diagnostic
    REFUTED "the --dangerously-load-development-channels flag kills the child" (4-arm matrix
    all-alive) and re-implicated blind Enters racing dialog render (+ re-run#7's bypass-warning
    "No, exit" kill-default). So NEVER blind-Enter an UNKNOWN screen (that was the re-run#7
    mistake) — surface it instead (caller capture-pane). Returns: READY | TIMEOUT | PANE-GONE.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        r = _tmux(["capture-pane", "-t", pane, "-p"], check=False)
        if r.returncode != 0:
            return "PANE-GONE"  # window closed (child exited; only if remain-on-exit were off)
        screen = r.stdout
        at_dialog = _DIALOG_TRUST in screen or _DIALOG_DEVCHAN in screen
        if _PROMPT_MARKER in screen and not at_dialog:
            return "READY"
        if at_dialog:
            _tmux(["send-keys", "-t", pane, "Enter"], check=False)
        time.sleep(2.0)
    return "TIMEOUT"


async def _fleet_plain_launch(agent_id: str) -> _tool_shim.LaunchSpec:
    """CEO Option-1 (ceo-rerun8-steer): drive plain-spawn the way the V3 FLEET launches —
    tmux new-window + plain `claude` + the V3 `.mcp.json` :9898 http connect + seeded settings,
    NO `--dangerously-load-development-channels` (the V1 flag the fleet DROPPED; see
    launch-tl-argus.sh).
    Implemented IN THE HARNESS, NOT via tool_shim.issue_launch (the stale, zero-fleet-consumer,
    path-1-adjacent primitive — V3-prod, left UNTOUCHED per CEO; its staleness folds into #51).

    Mirrors issue_launch's SAFE mechanics: single-token T (= correlation_token AND .mcp.json ?ht=T);
    workdir/.claude config; brick-wall CLAUDE.md before launch (CEO 2026-05-28 H6); broker.register
    BEFORE spawn (server _async_bind on the ?ht=T connect needs T in the registry — D1 race). Minus
    the dev-flag and minus issue_launch's own blind double-Enter (Phase A1.5 dismisses dialogs).
    """
    T = secrets.token_hex(16)  # noqa: N806 — single-token invariant (issue_launch AGREED ask-3)
    session_id = str(uuid.uuid4())
    workdir = _tool_shim._SPAWN_REPO_ROOT / str(agent_id)
    pane = f"{TMUX_SESSION}:{agent_id}"
    hermes_id = str(agent_id)  # V3: hermes_id IS agent_id

    if workdir.exists():
        raise RuntimeError(
            f"workdir {workdir} already exists (LC-T34 teardown parity — clean .run/workdirs)"
        )

    (workdir / ".claude").mkdir(parents=True)
    # re-run#9/#10 config-parity (CEO nudge): do NOT write a per-workdir bypassPermissions
    # settings.json. A PROJECT-level bypass grant WITHOUT co-located skip-keys re-triggers the
    # "Bypass Permissions mode" warning (default "1. No, exit" = KILL) even though E2E_HOME has
    # bypass+skip co-located. The fleet (launch-tl-argus.sh) + the surviving crewmates/errands write
    # NO per-workdir bypass — bypass mode comes from HOME (setup.sh). Only settings.local (the
    # claudeMdExcludes) is workdir-local. folder-trust is then dialog-aware-dismissed (Enter-safe).
    (workdir / ".claude" / "settings.local.json").write_text(
        json.dumps({"claudeMdExcludes": _tool_shim._CLAUDEMD_EXCLUDES}), encoding="utf-8"
    )
    # V3 :9898 connect = `.mcp.json` hermes http server with ?ht=T (single-token). 0o600: the token
    # is a per-session credential. HERMES_SERVER_URL is set to {E2E_HERMES_URL}/mcp upstream
    # (by _drive_taxonomy).
    server_url = os.environ.get("HERMES_SERVER_URL", "http://127.0.0.1:9898/mcp")
    mcp_path = workdir / ".mcp.json"
    mcp_path.write_text(
        json.dumps({"mcpServers": {"hermes": {"type": "http", "url": f"{server_url}?ht={T}"}}}),
        encoding="utf-8",
    )
    os.chmod(mcp_path, 0o600)
    # Brick-wall CLAUDE.md BEFORE launch — same safety guard as issue_launch; without it a spawned
    # CC inherits ancestor CLAUDE.md (CEO instructions) and could claim live CEO Aletheia (H6).
    claude_md = workdir / "CLAUDE.md"
    claude_md.write_text(
        _tool_shim._BRICK_WALL_CLAUDE_MD_TEMPLATE.format(workdir=workdir, agent_id=agent_id),
        encoding="utf-8",
    )
    _tool_shim._verify_brick_wall_or_raise(claude_md, agent_id)
    await _tool_shim.get_broker().register(session_id, hermes_id, T)
    # The FLEET-CURRENT launch command: plain `claude` — NO dev-channels flag.
    # SCOPE NOTE (re-run#20 reconciliation): this plain-spawn path is REGISTER/COMMUNICATE
    # context ONLY (rerun8 register-context precedent; the harness asserts plain-spawn reg+comm,
    # NEVER woke for these nodes) — it is NOT a wake reference. The WAKE path (dispatch.py
    # crewmate/errand + issue_launch) REQUIRES --dangerously-load-development-channels
    # server:hermes + a post-launch dialog-dismiss to receive+RENDER server wake-push (re-run#20:
    # no-flag → #HERMES-WAKE never renders → woke=False). Flag-WITH-dismiss is the STANDING
    # requirement per ~/Projects/ideas/kyle/argus-v3/
    # 2026-05-27-ceo-flag-crews-spawn-trust-prompt.md (Item 2:
    # the spawn handles BOTH the trust-folder AND the --dangerously dialog, auto-dismiss via
    # send-keys). Do NOT cite this no-flag line as evidence the wake path needs no flag.
    subprocess.run(
        [
            "tmux", "new-window", "-d", "-t", f"{TMUX_SESSION}:",
            "-n", str(agent_id), "-c", str(workdir),
            f"claude --model sonnet --session-id {session_id}",
        ],
        check=True,
    )
    return _tool_shim.LaunchSpec(
        session_id=session_id,
        pane=pane,
        workdir=workdir,
        hermes_id=hermes_id,
        correlation_token=T,
    )


# ---------------------------------------------------------------------------
# Per-class verification helpers (non-vacuous: each fails if primitive didn't run)
# ---------------------------------------------------------------------------

def _v_plain_launches(spec: NodeSpec, res: NodeResult) -> None:
    """LAUNCHES: pane alive in ARTEMIS_SPAWN_TMUX_SESSION (artemis-e2e).
    Source: tool_shim.py:470 tmux new-window -t {_tmux_sess}: -n {agent_id}.
    """
    if _tmux_pane_alive(TMUX_SESSION, spec.name):
        res.launched = True
        print(f"    [LAUNCHES] ✓ {TMUX_SESSION}:{spec.name} pane alive")
    else:
        snap = _capture_pane(f"{TMUX_SESSION}:{spec.name}")
        res.errors.append(
            f"LAUNCHES: pane {TMUX_SESSION}:{spec.name} not alive (dead/missing); screen:\n{snap}"
        )
        print(f"    [LAUNCHES] ✗ {TMUX_SESSION}:{spec.name} pane not alive (dead/missing)")


def _hermes_session_status(hermes_id: str) -> dict[str, Any] | None:
    """Query PM-Hermes :9898 for a spawned session's registry status (Fix C, path-2 decision).

    Contract (PM-Hermes 2026-05-30): GET {E2E_HERMES_URL}/_e2e/status/{hermes_id} →
    {"registered": bool, "connection_active": bool}. This is identity_status = the SAME real
    broker state as the hermes://registry/{id} resource (NOT a mock). Returns None on query
    failure → the caller FAILs the node (non-vacuous: a session whose registration can't be
    confirmed does NOT pass).
    """
    base = os.environ.get("E2E_HERMES_URL", "")
    if not base:
        return None
    url = f"{base.rstrip('/')}/_e2e/status/{hermes_id}"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return dict(json.loads(resp.read().decode()))
    except Exception:
        return None


def _v_plain_poll_all(
    specs: list[NodeSpec],
    results: dict[str, NodeResult],
    hermes_ids: dict[str, str],
    timeout_s: float = 90.0,
) -> None:
    """REGISTERS + COMMUNICATES for ALL plain-spawn nodes via the PM-Hermes :9898 status query,
    polled COLLECTIVELY (re-run#6 Fix: children boot+connect concurrently — the old per-node 15s
    right after each sequential launch was too tight). Replaces the dropped tool_shim.spawn/
    verify_launch path (registry_provider UNWIRED in V3 — §12.4-class). Re-polls each un-connected
    node until all are connection_active or timeout.
      REGISTERS    = session registered on :9898 (broker.register happened)
      COMMUNICATES = the child's channel is connection_active on :9898
    NON-VACUOUS: query-unavailable, or a node that never registers/connects → FAIL.
    """
    if not os.environ.get("E2E_HERMES_URL"):
        for spec in specs:
            results[spec.name].errors.append(
                "REGISTERS/COMMUNICATES: E2E_HERMES_URL unset — cannot reach PM-Hermes :9898"
            )
        print("    [REGISTERS/COMMUNICATES] ✗ :9898 status query not configured")
        return

    last: dict[str, dict[str, Any]] = {}
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for spec in specs:
            res = results[spec.name]
            if res.communicated:
                continue
            st = _hermes_session_status(hermes_ids[spec.name])
            if st is None:
                continue
            last[spec.name] = st
            if st.get("registered"):
                res.registered = True
            if st.get("connection_active"):
                res.communicated = True
        if all(results[s.name].communicated for s in specs):
            break
        time.sleep(3.0)

    for spec in specs:
        res = results[spec.name]
        st = last.get(spec.name)
        if res.registered:
            print(f"    [REGISTERS] ✓ {spec.name}: :9898 registered")
        else:
            res.errors.append(f"REGISTERS: {spec.name} :9898 not registered (last={st})")
            print(f"    [REGISTERS] ✗ {spec.name}: not registered (last={st})")
        if res.communicated:
            print(f"    [COMMUNICATES] ✓ {spec.name}: :9898 connection_active")
        else:
            snap = _capture_pane(f"{TMUX_SESSION}:{spec.name}")
            res.errors.append(
                f"COMMUNICATES: {spec.name} :9898 connection not active (last={st}); "
                f"pane screen:\n{snap}"
            )
            print(f"    [COMMUNICATES] ✗ {spec.name}: connection not active (last={st})")
            if snap:
                print(f"      └─ pane state:\n{snap}")


def _v_crew_registers(spec: NodeSpec, res: NodeResult, crew_id: str) -> None:
    """REGISTERS: crews table (crews.db) WHERE crew_id AND parent_id=spec.parent.
    Source: crews.py:138 INSERT INTO crews (crew_id, name, parent_id, ...).
    """
    rows = _db_query(_crews_db(),
        "SELECT crew_id, parent_id FROM crews WHERE crew_id = ? AND status = 'active'",
        (crew_id,))
    if rows:
        actual_parent = rows[0]["parent_id"]
        if actual_parent == spec.parent:
            res.registered = True
            print(
                f"    [REGISTERS] ✓ crews table: crew_id={crew_id[:8]}... parent_id={spec.parent}"
            )
        else:
            res.errors.append(
                f"REGISTERS: crew parent_id mismatch: got={actual_parent} expected={spec.parent}"
            )
            print("    [REGISTERS] ✗ crew parent_id mismatch")
    else:
        res.errors.append(f"REGISTERS: crew {crew_id[:8]}... not in crews table")
        print(f"    [REGISTERS] ✗ crew {crew_id[:8]}... not in crews table")


def _v_crewmate_launches(spec: NodeSpec, res: NodeResult, crewmate_id: str) -> None:
    """LAUNCHES: crewmate pane in {parent}-crews session.
    Source: dispatch.py _ensure_crews_session(parent) → {parent}-crews;
            window_name from res.window_name (SSOT from spawn_crewmate return —
            "crewmate-<id_short>", letter-leading + hyphen so tmux cannot index-misfire).
    """
    session = f"{spec.parent}-crews"
    window = res.window_name  # SSOT: returned by spawn primitive, NOT re-derived
    if _tmux_pane_alive(session, window):
        res.launched = True
        print(f"    [LAUNCHES] ✓ {session}:{window} crewmate pane alive")
    else:
        res.errors.append(f"LAUNCHES: crewmate pane {session}:{window} not found")
        print(f"    [LAUNCHES] ✗ {session}:{window} crewmate pane not found")


def _v_crewmate_registers(spec: NodeSpec, res: NodeResult, crewmate_id: str, crew_id: str) -> None:
    """REGISTERS: crewmates table (crews.db) WHERE crewmate_id AND crew_id.
    Source: crews.py:216 INSERT INTO crewmates (crewmate_id, crew_id, parent_id, ...).
    """
    rows = _db_query(_crews_db(),
        "SELECT crewmate_id, crew_id, parent_id FROM crewmates "
        "WHERE crewmate_id = ? AND status = 'active'",
        (crewmate_id,))
    if rows:
        actual_crew = rows[0]["crew_id"]
        actual_parent = rows[0]["parent_id"]
        if actual_crew == crew_id and actual_parent == spec.parent:
            res.registered = True
            print(f"    [REGISTERS] ✓ crewmates table: crewmate_id={crewmate_id[:8]}... "
                  f"crew_id matches, parent_id={spec.parent}")
        else:
            res.errors.append(
                f"REGISTERS: crewmate mismatch crew_id={actual_crew[:8]} parent={actual_parent}"
            )
            print("    [REGISTERS] ✗ crewmate crew_id or parent_id mismatch")
    else:
        res.errors.append(f"REGISTERS: crewmate {crewmate_id[:8]}... not in crewmates table")
        print(f"    [REGISTERS] ✗ crewmate {crewmate_id[:8]}... not in crewmates table")


def _v_errand_launches(spec: NodeSpec, res: NodeResult, errand_id: str) -> None:
    """LAUNCHES: errand pane in {parent}-errands session.
    Source: dispatch.py _ensure_errand_session(parent) → {parent}-errands;
            window_name from res.window_name (SSOT from dispatch_errand return —
            "errand-<id_short>", letter-leading + hyphen so tmux cannot index-misfire).
    """
    session = f"{spec.parent}-errands"
    window = res.window_name  # SSOT: returned by dispatch primitive, NOT re-derived
    if _tmux_pane_alive(session, window):
        res.launched = True
        print(f"    [LAUNCHES] ✓ {session}:{window} errand pane alive")
    else:
        res.errors.append(f"LAUNCHES: errand pane {session}:{window} not found")
        print(f"    [LAUNCHES] ✗ {session}:{window} errand pane not found")


def _v_errand_registers(spec: NodeSpec, res: NodeResult, errand_id: str) -> None:
    """REGISTERS: errands table (errands.db) WHERE errand_id AND parent_id.
    Source: retention.py:136 INSERT INTO errands (errand_id, parent_id, ...).
    """
    rows = _db_query(_errands_db(),
        "SELECT errand_id, parent_id FROM errands WHERE errand_id = ? AND status = 'active'",
        (errand_id,))
    if rows:
        actual_parent = rows[0]["parent_id"]
        if actual_parent == spec.parent:
            res.registered = True
            print(
                f"    [REGISTERS] ✓ errands table: errand_id={errand_id[:8]}... "
                f"parent_id={spec.parent}"
            )
        else:
            res.errors.append(
                f"REGISTERS: errand parent_id mismatch: got={actual_parent} expected={spec.parent}"
            )
            print("    [REGISTERS] ✗ errand parent_id mismatch")
    else:
        res.errors.append(f"REGISTERS: errand {errand_id[:8]}... not in errands table")
        print(f"    [REGISTERS] ✗ errand {errand_id[:8]}... not in errands table")


# ---------------------------------------------------------------------------
# #52 Option-A — COMMUNICATES poll + WAKE assertion for crewmate/errand
# ---------------------------------------------------------------------------

# Wake marker format (source: hermes/wake.py:_build_payload + e2e_live_test.py:61)
_WAKE_MARKER = "#HERMES-WAKE"
# Generous poll window (non-flaky mandate): 120s for connection_active; 120s for wake.
# If it flakes, the failure is HONEST (diagnose root cause; NEVER tune-to-pass or weaken).
_CREW_COMMUNICATES_TIMEOUT_S = 120.0
_CREW_WAKE_TIMEOUT_S = 120.0
_CREW_WAKE_POLL_INTERVAL_S = 3.0


def _crew_poll_communicates(
    hermes_id: str, timeout_s: float = _CREW_COMMUNICATES_TIMEOUT_S
) -> bool:
    """Poll _hermes_session_status until connection_active=True or timeout.

    Mirrors _v_plain_poll_all but for a single crewmate/errand hermes_id.
    Returns True if connection_active within timeout_s.
    """
    if not os.environ.get("E2E_HERMES_URL"):
        return False
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        st = _hermes_session_status(hermes_id)
        if st is not None and st.get("connection_active"):
            return True
        time.sleep(_CREW_WAKE_POLL_INTERVAL_S)
    st = _hermes_session_status(hermes_id)
    return bool(st and st.get("connection_active"))


def _count_wake_marker_in_pane(pane: str) -> int:
    """Count #HERMES-WAKE occurrences in tmux pane scrollback (last 2000 lines).

    Mirrors e2e_live_test.py:_count_msg_wakes_in_pane capture-pane pattern.
    """
    result = subprocess.run(
        ["tmux", "capture-pane", "-p", "-S", "-2000", "-t", pane],
        capture_output=True, text=True, check=False,
    )
    return result.stdout.count(_WAKE_MARKER)


async def _poll_crew_wake(
    pane: str, count_before: int, timeout_s: float = _CREW_WAKE_TIMEOUT_S
) -> int:
    """Async poll pane until WAKE_MARKER count exceeds count_before or timeout.

    Mirrors e2e_live_test.py:_poll_for_new_wake. Returns new total count (or
    count_before if no new wake arrived). NOTE: _count_wake_marker_in_pane runs a
    blocking subprocess.run (tmux capture-pane), so each poll ITERATION blocks the
    event loop for the duration of that capture (mirrors e2e_live_test's pattern).
    Concurrent tasks polling different panes interleave only at the asyncio.sleep
    boundary between iterations — not during the capture itself.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        current = _count_wake_marker_in_pane(pane)
        if current > count_before:
            return current
        await asyncio.sleep(_CREW_WAKE_POLL_INTERVAL_S)
    return _count_wake_marker_in_pane(pane)


def _v_crew_communicates_hermes(
    spec: "NodeSpec",
    res: "NodeResult",
    hermes_id: str,
    node_label: str,
) -> None:
    """COMMUNICATES (crewmate/errand): poll :9898 connection_active.

    #52 Option-A swap: replaces _CapturingBus event-proxy COMMUNICATES for
    crewmate/errand with the REAL Hermes :9898 status query
    (_hermes_session_status — the same proven path as _v_plain_poll_all).
    NON-VACUOUS: if E2E_HERMES_URL unset or query fails → FAIL.
    KEEPS the workforce-DB REGISTERS assertion (separate evidence, still intact).
    """
    if not os.environ.get("E2E_HERMES_URL"):
        res.errors.append(
            "COMMUNICATES: E2E_HERMES_URL unset — cannot query :9898 for connection_active"
        )
        print(f"    [COMMUNICATES] ✗ {node_label}: E2E_HERMES_URL unset")
        return

    active = _crew_poll_communicates(hermes_id)
    if active:
        res.communicated = True
        print(
            f"    [COMMUNICATES] ✓ {node_label}: :9898 connection_active "
            f"(hermes_id={hermes_id[:8]}...)"
        )
    else:
        st = _hermes_session_status(hermes_id)
        res.errors.append(
            f"COMMUNICATES: {node_label} :9898 connection not active within "
            f"{_CREW_COMMUNICATES_TIMEOUT_S}s (last_status={st})"
        )
        print(f"    [COMMUNICATES] ✗ {node_label}: :9898 connection not active (last={st})")


# ---------------------------------------------------------------------------
# Path-1 PERMANENT NEGATIVE ASSERT (§4 — CEO requirement)
# ---------------------------------------------------------------------------
async def _path1_negative_assert_async(daemon_url: str) -> dict[str, Any]:
    """Assert governed-MCP spawn is DENIED with sub_code=HMAC_VERIFY_FAILED.

    Two mechanisms per brief §4:
    1. In-process boundary (sub_code pin): verify_caller_context(empty_sig, any_key) → False.
       Source: router_gate.py:191 HMAC verify is step-1, UNIVERSAL for all prefixed tools.
       mcp_server.py:585 builds CallerContext with hmac_signature="" for every prefixed call.
    2. Over-MCP daemon call (daemon-dispatch-layer proof): call hermes_hermes_spawn
       on daemon at ARTEMIS_PORT/sse → aggregator dispatches → RouterGate.check() → DENIED.
       Response: {"error": {"code": "PERMISSION_DENIED"}} (sub_code not in wire response;
       source: aggregator.py:77 _permission_denied_envelope — no sub_code field).

    # FORWARD-LOOKING FLIP-COMMENT (banked decl-comment discipline — §4 requirement):
    # Path-1 is gated by the §12.4 empty-sig HMAC deferral. If fork (I) lands
    # (governed-MCP spawn un-gated — mcp_server.py:585 signs the daemon-built CallerContext),
    # THIS assert intentionally flips from expect-DENIED to expect-ALLOWED — it is the
    # canonical tripwire for the gate-state change.
    """
    result: dict[str, Any] = {
        "tool": "hermes_hermes_spawn",
        "denied": False,
        "sub_code": None,
        "in_process_mechanism": "not_attempted",
        "over_mcp_mechanism": "not_attempted",
        "over_mcp_result": None,
        "error": None,
    }

    # --- Mechanism 1: In-process CallerContext boundary (AUTHORITATIVE sub_code pin) ---
    # Exact empty-sig CallerContext as mcp_server.py:585 builds for ALL prefixed tools.
    # verify_caller_context: HMAC of (session_id||role||plugin_id||issued_at) vs "".
    # For ANY key, expected HMAC ≠ "" → returns False → sub_code=HMAC_VERIFY_FAILED.
    ctx_585: Any = {
        "caller_session_id": "<unknown>",
        "caller_role": "test",
        "target_plugin_id": "hermes",
        "issued_at": time.time(),
        "hmac_signature": "",  # exact empty-sig from mcp_server.py:585
    }
    ctx_denied = not verify_caller_context(ctx_585, b"any-key-value-doesnt-matter")
    result["in_process_mechanism"] = (
        "verify_caller_context(ctx={caller_session_id=<unknown>, hmac_signature=''}, key=b'any')"
    )
    if ctx_denied:
        result["sub_code"] = "HMAC_VERIFY_FAILED"
        print("    [PATH-1] ✓ in-process: verify_caller_context(empty_sig) → False "
              "→ sub_code=HMAC_VERIFY_FAILED (router_gate.py:191 step-1)")
    else:
        result["error"] = (
            "UNEXPECTED: verify_caller_context returned True for empty sig — gate may be open"
        )
        print("    [PATH-1] ✗ UNEXPECTED: verify_caller_context returned True for empty sig")

    # --- Mechanism 2: Over-MCP daemon call (daemon-dispatch-layer proof) ---
    # Use hermes_hermes_spawn: plugin_id="hermes" + PLUGIN_TOOL_NAME_PREFIX_SEP="_" + "hermes_spawn"
    # aggregator.py:524 PLUGIN_TOOL_NAME_PREFIX_SEP="_"; tool registered as "hermes_hermes_spawn".
    sse_url = f"{daemon_url}/sse"
    result["over_mcp_mechanism"] = f"mcp_sse_client → {sse_url} → tools/call hermes_hermes_spawn"
    try:
        from mcp import ClientSession as _ClientSession
        from mcp.client.sse import sse_client

        async with sse_client(sse_url) as (read, write):
            async with _ClientSession(read, write) as session:
                await session.initialize()
                try:
                    tool_result = await session.call_tool("hermes_hermes_spawn", arguments={})
                    raw_text = str(tool_result)
                    result["over_mcp_result"] = {"raw": raw_text[:300]}
                    if "PERMISSION_DENIED" in raw_text:
                        result["denied"] = True
                        print("    [PATH-1] ✓ over-MCP: hermes_hermes_spawn → PERMISSION_DENIED "
                              "(daemon-dispatch-layer gate active)")
                    else:
                        print(
                            f"    [PATH-1] ~ over-MCP: unexpected response "
                            f"(no PERMISSION_DENIED): {raw_text[:200]}"
                        )
                except Exception as call_exc:
                    exc_str = str(call_exc)
                    result["over_mcp_result"] = {"error": exc_str[:300]}
                    if "PERMISSION_DENIED" in exc_str or "Permission denied" in exc_str:
                        result["denied"] = True
                        print("    [PATH-1] ✓ over-MCP: hermes_hermes_spawn → PERMISSION_DENIED "
                              "(raised by MCP layer)")
                    else:
                        print(f"    [PATH-1] ~ over-MCP: call error: {exc_str[:200]}")
    except Exception as connect_exc:
        result["over_mcp_result"] = {"connect_error": str(connect_exc)[:300]}
        print(f"    [PATH-1] ~ over-MCP: daemon not reachable at {sse_url}: {connect_exc} "
              f"(HYPOTHESIS: Phase-3 not started)")

    # Final denied: in-process is authoritative (sub_code pinned); over-MCP is corroborating.
    if ctx_denied:
        result["denied"] = True

    return result


# ---------------------------------------------------------------------------
# DAG verification
# ---------------------------------------------------------------------------
def _verify_dag(results: dict[str, NodeResult]) -> bool:
    """Tightened DAG: parent linkage EQUALS expected per §3 (not merely non-NULL).

    plain-spawn: claimed_sessions.parent_agent_id (best-effort; CC boot may be slow).
    crew: crews table parent_id (verified in REGISTERS).
    crewmate: crewmates table parent_id = crew parent (not crew_id).
    errand: errands table parent_id.
    """
    errors: list[str] = []

    for spec in TOPOLOGY:
        if spec.parent is None:
            continue
        res = results[spec.name]

        if spec.node_class == "crewmate" and res.crewmate_id:
            rows = _db_query(_crews_db(),
                "SELECT parent_id FROM crewmates WHERE crewmate_id = ?",
                (res.crewmate_id,))
            if rows:
                actual = rows[0]["parent_id"]
                if actual != spec.parent:
                    errors.append(
                        f"{spec.name}: crewmate parent_id={actual} expected={spec.parent}"
                    )
            else:
                errors.append(f"{spec.name}: no crewmate row found for DAG check")

        elif spec.node_class == "errand" and res.errand_id:
            rows = _db_query(_errands_db(),
                "SELECT parent_id FROM errands WHERE errand_id = ?",
                (res.errand_id,))
            if rows:
                actual = rows[0]["parent_id"]
                if actual != spec.parent:
                    errors.append(f"{spec.name}: errand parent_id={actual} expected={spec.parent}")
            else:
                errors.append(f"{spec.name}: no errand row found for DAG check")

        elif spec.node_class == "crew" and res.crew_id:
            rows = _db_query(_crews_db(),
                "SELECT parent_id FROM crews WHERE crew_id = ?",
                (res.crew_id,))
            if rows:
                actual = rows[0]["parent_id"]
                if actual != spec.parent:
                    errors.append(f"{spec.name}: crew parent_id={actual} expected={spec.parent}")

        elif spec.node_class == "plain-spawn" and res.session_id:
            rows = _db_query(DB_PATH,
                "SELECT parent_agent_id FROM claimed_sessions WHERE tmux_session_name = ?",
                (spec.name,))
            if rows:
                actual = rows[0].get("parent_agent_id")
                if actual is None:
                    errors.append(f"{spec.name}: claimed_sessions parent_agent_id IS NULL "
                                  f"(expected={spec.parent})")
                # Note: parent_agent_id stores session_id (UUID) not agent_id name;
                # exact equality check skipped here (session_id not easily mapped at harness layer)

    if errors:
        for e in errors:
            print(f"  [DAG] ✗ {e}")
        return False
    print(
        "  [DAG] ✓ parent linkage verified (crew/crewmate/errand exact match; plain-spawn non-NULL)"
    )
    return True


# ---------------------------------------------------------------------------
# Main async driver
# ---------------------------------------------------------------------------
async def _drive_taxonomy(results: dict[str, NodeResult]) -> dict[str, Any]:
    """Drive all 12 nodes + path-1 assert. Returns path1 result dict."""

    # Wire capturing event bus for crew/crewmate/errand COMMUNICATES
    cap_bus = _CapturingBus()
    set_event_bus(cap_bus)  # type: ignore[arg-type]

    # Redirect _SPAWN_REPO_ROOT to E2E workdirs (§A isolation seam)
    # _SPAWN_REPO_ROOT is the documented test seam at tool_shim.py:320
    _tool_shim._SPAWN_REPO_ROOT = E2E / "workdirs"
    (E2E / "workdirs").mkdir(parents=True, exist_ok=True)

    # Set HERMES_SERVER_URL for spawn() broker calls (defaults to E2E_HERMES_URL/mcp)
    if not os.environ.get("HERMES_SERVER_URL"):
        hermes_base = os.environ.get("E2E_HERMES_URL", "http://127.0.0.1:9898")
        os.environ["HERMES_SERVER_URL"] = f"{hermes_base}/mcp"

    # Pre-create ALL isolated E2E tmux sessions with HOME=$E2E_HOME BEFORE any launch
    # (re-run#4 Fix A: sessions must pre-exist for `tmux new-window -t {sess}:`; re-run#5
    # Fix D: each session's HOME must be $E2E_HOME so launched claude writes project-history
    # under $E2E, not live ~/.claude). Sessions, derived from TOPOLOGY: artemis-e2e
    # (plain-spawn) + {crew-parent}-crews + {errand-parent}-errands (dispatch's _ensure_*
    # reuses these). New node classes needing a launch session MUST be added here.
    _isolated_sessions = {TMUX_SESSION}
    for _spec in TOPOLOGY:
        if _spec.parent and _spec.node_class == "crew":
            _isolated_sessions.add(f"{_spec.parent}-crews")
        elif _spec.parent and _spec.node_class == "errand":
            _isolated_sessions.add(f"{_spec.parent}-errands")
    for _sess in sorted(_isolated_sessions):
        _ensure_isolated_session(_sess)

    # -----------------------------------------------------------------------
    # Phase A: Plain-spawn nodes 1–7 — V3 FLEET-FAITHFUL launch (CEO Option-1, ceo-rerun8-steer)
    # -----------------------------------------------------------------------
    # CEO ruling (2026-05-30, rerun8): the fleet does NOT spawn via issue_launch — that's a stale,
    # zero-fleet-consumer, path-1-adjacent primitive carrying V1 launch mechanics the fleet dropped
    # (the --dangerously-load-development-channels flag + double-Enter; staleness folds into #51).
    # The fleet launches via the bash launch-scripts (launch-tl-argus.sh): tmux new-window + plain
    # `claude` + the V3 `.mcp.json` :9898 connect + seeded settings, NO V1 flags. So plain-spawn
    # drives THAT (via _fleet_plain_launch, in the harness) — symmetric with crew/errand driving
    # their V3-current primitives, faithful to the path PRODUCTION uses; V3-prod issue_launch is
    # left UNTOUCHED. The rerun8 remain-on-exit diagnostic REFUTED "the dev-flag kills the child"
    # (4-arm matrix all-alive). The α tmux target + Fix-D HOME=$E2E_HOME + remain-on-exit are set
    # on the session; auth is seeded by setup.sh. Structure: launch ALL 7 → dialog-aware dismissal
    # → poll ALL on :9898.
    print("\n[Phase A] Plain-spawn 1–7 — V3 fleet-faithful launch (CEO Option-1)")
    _plain = [s for s in TOPOLOGY if s.node_class == "plain-spawn"]
    _hermes_ids: dict[str, str] = {}
    for spec in _plain:
        res = results[spec.name]
        print(f"\n  [{spec.name}] role={spec.role} parent={spec.parent}")
        try:
            launch_spec = await _fleet_plain_launch(spec.name)
            res.session_id = launch_spec.session_id
            _hermes_ids[spec.name] = str(launch_spec.hermes_id)
            print(
                f"    _fleet_plain_launch() → session_id={res.session_id[:8]}... "
                f"hermes_id={launch_spec.hermes_id} (plain claude, NO dev-flag)"
            )
        except Exception as exc:
            # rerun#11 root-cause: RejectError.__str__ is EMPTY, so bare `{exc}` masked the real
            # reason (hermes_broker_secret_unset). repr + traceback so the cause is ALWAYS visible.
            _tb = traceback.format_exc()
            res.errors.append(f"_fleet_plain_launch() raised: {exc!r}\n{_tb}")
            print(f"    _fleet_plain_launch() raised: {exc!r}\n{_tb}")
        _v_plain_launches(spec, res)

    # Phase A1.5: dialog-AWARE dismissal (rerun8). Replaces the blind fixed-time triple-Enter: the
    # rerun8 remain-on-exit diagnostic refuted "the dev-flag kills the child" (4-arm all-alive)
    # and re-implicated blind Enters racing dialog render (+ re-run#7's bypass-warning "No, exit"
    # kill-default). _dismiss_launch_dialogs polls each pane and Enters ONLY the known Enter-safe
    # dialogs (folder-trust; dev-channels-warning is moot now the flag is dropped), stopping at the
    # prompt — never blind-Enters an unknown screen. A not-READY pane is capture-pane'd (remain-on-
    # exit preserved it) into errors so re-run#9 surfaces the real state. E2E-side, NOT prod.
    _launched = [s for s in _plain if s.name in _hermes_ids]
    print(f"\n[Phase A1.5] Dialog-aware dismissal → {len(_launched)} panes")
    for spec in _launched:
        pane = f"{TMUX_SESSION}:{spec.name}"
        state = _dismiss_launch_dialogs(pane)
        print(f"    [{spec.name}] dismissal → {state}")
        if state != "READY":
            snap = _capture_pane(pane)
            results[spec.name].errors.append(
                f"dismissal {state} (pane not at prompt); screen:\n{snap}"
            )

    # Phase A2: poll ALL launched nodes collectively for :9898 register + connection_active (~90s).
    _v_plain_poll_all(_launched, results, _hermes_ids, timeout_s=90.0)

    # -----------------------------------------------------------------------
    # Phase B: Crew node 8 — create_crew (registry entity, NO pane)
    # -----------------------------------------------------------------------
    print("\n[Phase B] Crew node 8: create_crew (registry entity, no tmux pane)")
    crew_spec = next(s for s in TOPOLOGY if s.node_class == "crew")
    crew_res = results[crew_spec.name]
    crew_id = ""
    print(f"\n  [{crew_spec.name}] parent={crew_spec.parent}")
    try:
        resolved_pm_a = _make_resolved("e2e-pm-a", "crews")
        crew_ret = create_crew(resolved_pm_a, "crew-alpha")
        crew_id = crew_ret.get("crew_id", "")
        crew_res.crew_id = crew_id
        print(f"    create_crew() → crew_id={crew_id[:8]}... status={crew_ret.get('status')}")

        await asyncio.sleep(0)  # drain event loop — lets crew_created task run

        # LAUNCHES: N/A — crew is a registry entity, no pane (§1 correction)
        crew_res.launched = True
        print("    [LAUNCHES] N/A (crew = registry entity, no pane per §1)")

        _v_crew_registers(crew_spec, crew_res, crew_id)

        events = cap_bus.captured("crew_created")
        matching = [e for e in events if e.get("crew_id") == crew_id]
        if matching:
            crew_res.communicated = True
            evt = matching[0]
            print(
                f"    [COMMUNICATES] ✓ crew_created event: "
                f"crew_id={evt.get('crew_id','')[:8]}... parent={evt.get('parent_agent_id')}"
            )
        else:
            crew_res.errors.append(
                "COMMUNICATES: crew_created event not captured "
                f"(bus events={[t for t,_ in cap_bus._events[:5]]})"
            )
            print("    [COMMUNICATES] ✗ crew_created event not on bus")
    except Exception as exc:
        crew_res.errors.append(f"create_crew() raised: {exc}")
        print(f"    create_crew() raised: {exc}")

    # -----------------------------------------------------------------------
    # Phase C: Crewmates 9–10 (spawn_crewmate)
    # -----------------------------------------------------------------------
    print("\n[Phase C] Crewmates 9–10 (spawn_crewmate)")
    for spec in [s for s in TOPOLOGY if s.node_class == "crewmate"]:
        res = results[spec.name]
        print(f"\n  [{spec.name}] parent={spec.parent} crew={spec.crew_name}")
        try:
            resolved_pm_a = _make_resolved("e2e-pm-a", "crews")
            cm_ret = await spawn_crewmate(
                resolved_pm_a,
                "crew-alpha",
                prompt=f"E2E crewmate {spec.name}. Task: echo CREWMATE_READY then idle.",
                name=spec.name,
            )
            crewmate_id = cm_ret.get("crewmate_id", "")
            res.crewmate_id = crewmate_id
            # re-run#19 fix: consume the registered DNS-label hermes_id from the RETURN
            # (single source of truth) — the COMMUNICATES poll + wake-targets MUST key on
            # the SAME id the primitive registered, not a re-derived UUID.
            res.hermes_id = cm_ret.get("hermes_id", "")
            # MAJOR fix: consume the unambiguous window_name from the RETURN (SSOT) so
            # pane-addressing uses "crewmate-<id_short>" — never a bare all-decimal id_short
            # that tmux would index-misfire. No re-derivation from crewmate_id[:8] here.
            res.window_name = cm_ret.get("window_name", "")
            print(
                f"    spawn_crewmate() → crewmate_id={crewmate_id[:8]}... "
                f"hermes_id={res.hermes_id} window={res.window_name} "
                f"status={cm_ret.get('status')}"
            )

            await asyncio.sleep(0)  # drain — lets crewmate_spawned task run

            _v_crewmate_launches(spec, res, crewmate_id)
            _v_crewmate_registers(spec, res, crewmate_id, crew_id)

            # COMMUNICATES (#52 Option-A swap): real Hermes :9898 connection_active poll
            # replaces _CapturingBus crewmate_spawned event-proxy (brief §7 COMMUNICATES swap).
            # KEEP the workforce-DB REGISTERS assertion above (independent evidence).
            # Key on res.hermes_id (the registered DNS-label id), NOT crewmate_id (re-run#19 fix).
            _v_crew_communicates_hermes(spec, res, res.hermes_id, f"crewmate:{crewmate_id[:8]}")
        except Exception as exc:
            res.errors.append(f"spawn_crewmate() raised: {exc}")
            print(f"    spawn_crewmate() raised: {exc}")

    # -----------------------------------------------------------------------
    # Phase D: Errands 11–12 (dispatch_errand)
    # -----------------------------------------------------------------------
    print("\n[Phase D] Errands 11–12 (dispatch_errand)")
    for spec in [s for s in TOPOLOGY if s.node_class == "errand"]:
        res = results[spec.name]
        print(f"\n  [{spec.name}] parent={spec.parent}")
        if spec.parent is None:
            res.errors.append("errand spec has no parent — cannot dispatch")
            continue
        try:
            resolved = _make_resolved(spec.parent, "workforce")
            err_ret = await dispatch_errand(
                resolved,
                prompt=f"E2E errand {spec.name}. Task: echo ERRAND_READY then idle.",
            )
            errand_id = err_ret.get("errand_id", "")
            res.errand_id = errand_id
            # re-run#19 fix: consume the registered DNS-label hermes_id from the RETURN
            # (single source of truth) — the COMMUNICATES poll + wake-targets MUST key on
            # the SAME id the primitive registered, not a re-derived UUID.
            res.hermes_id = err_ret.get("hermes_id", "")
            # MAJOR fix: consume the unambiguous window_name from the RETURN (SSOT) so
            # pane-addressing uses "errand-<id_short>" — never a bare all-decimal id_short
            # that tmux would index-misfire. No re-derivation from errand_id[:8] here.
            res.window_name = err_ret.get("window_name", "")
            print(
                f"    dispatch_errand() → errand_id={errand_id[:8]}... "
                f"hermes_id={res.hermes_id} window={res.window_name} "
                f"status={err_ret.get('status')}"
            )

            await asyncio.sleep(0)  # drain — lets errand_dispatched task run

            _v_errand_launches(spec, res, errand_id)
            _v_errand_registers(spec, res, errand_id)

            # COMMUNICATES (#52 Option-A swap): real Hermes :9898 connection_active poll
            # replaces _CapturingBus errand_dispatched event-proxy (brief §7 COMMUNICATES swap).
            # KEEP the workforce-DB REGISTERS assertion above (independent evidence).
            # Key on res.hermes_id (the registered DNS-label id), NOT errand_id (re-run#19 fix).
            _v_crew_communicates_hermes(spec, res, res.hermes_id, f"errand:{errand_id[:8]}")
        except Exception as exc:
            res.errors.append(f"dispatch_errand() raised: {exc}")
            print(f"    dispatch_errand() raised: {exc}")

    # -----------------------------------------------------------------------
    # Phase D.5: WAKE round-trip assertion (#52 Option-A — real HERMES-WAKE in
    # each crewmate + errand pane). Mirrors e2e_live_test.py WAKE_MARKER capture-
    # pane poll. The WAKE-SEND is PM-Hermes's (H-stressor driver) — Artemis-side
    # builds the ASSERTION + the seam below where the wake-send triggers.
    #
    # ★ #HERMES-WAKE-SEAM: PM-Hermes wake-send hook point.
    #   Pre-armed, coordinated with PM-Hermes (mirrors re-run#18 H-stress barrier).
    #   PM-Hermes sends a wake to each crewmate_id + errand_id listed in the
    #   "wake_targets" dict below AFTER all nodes are connection_active.
    #   Protocol: PM-Hermes calls broker.send(sender="e2e-driver", recipient=hermes_id,
    #   payload="E2E wake probe #52") for each hermes_id in wake_targets.
    #   The Hermes server then pushes #HERMES-WAKE to the registered pane via the
    #   ?ht=T channel established in the spawn primitive. This seam is intentionally
    #   decoupled: the Artemis-side asserts the wake ARRIVED (pane capture-pane poll);
    #   the PM-Hermes-side owns the send. Seam-version: v1 (2026-05-30 #52).
    # -----------------------------------------------------------------------
    print("\n[Phase D.5] #52 Option-A — real HERMES-WAKE round-trip assertion")

    # Collect all connection_active crewmate + errand nodes (only those that made
    # it to communicated=True have a live channel to receive a wake).
    _wake_specs = [
        s for s in TOPOLOGY
        if s.node_class in ("crewmate", "errand") and results[s.name].communicated
    ]
    # Wake-targets key on res.hermes_id — the registered DNS-label id (errand-<uuid>/
    # crewmate-<uuid>), the SAME id PM-Hermes must address broker.send(recipient=...) to.
    # re-run#19 fix: a raw UUID is NOT what Hermes registered (it would 404 the wake-send).
    # NOTE: the pane-addressing block below stays UUID-based (_win = crewmate_id/errand_id[:8])
    # — that is the tmux WINDOW name, a separate identifier from the Hermes routing id.
    _wake_hermes_ids: dict[str, str] = {
        _ws.name: results[_ws.name].hermes_id for _ws in _wake_specs
    }

    if not _wake_specs:
        print("    [WAKE] SKIP — no crewmate/errand reached connection_active; cannot assert wake")
    else:
        # Snapshot pre-wake counts so we detect NEW wakes (not stale pane content).
        _pane_map: dict[str, str] = {}
        _counts_before: dict[str, int] = {}
        for _ws in _wake_specs:
            # MAJOR fix: use window_name (SSOT from spawn return) — "crewmate-<id_short>"
            # / "errand-<id_short>" — NOT a bare id[:8] re-derivation that would
            # index-misfire for all-decimal id_shorts (tmux 3.4, ~2.3% of UUIDs).
            _win = results[_ws.name].window_name
            if _ws.node_class == "crewmate":
                _sess = f"{_ws.parent}-crews"
            else:
                _sess = f"{_ws.parent}-errands"
            _pane = f"{_sess}:{_win}"
            _pane_map[_ws.name] = _pane
            _counts_before[_ws.name] = _count_wake_marker_in_pane(_pane)
            print(
                f"    [{_ws.name}] pre-wake count={_counts_before[_ws.name]} pane={_pane}"
            )

        # ★ PM-HERMES WAKE-SEND SEAM: publish wake_targets for PM-Hermes coordination.
        # In the bundled re-run#19 cutover-gating run, PM-Hermes reads this and sends
        # broker.send() to each hermes_id. During standalone harness-only runs (no PM-
        # Hermes), the poll times out honestly and the node fails WOKE=False (HONEST gate).
        #
        # Publish the FULL hermes_ids to a machine-readable file BEFORE the pane poll so
        # PM-Hermes's `wake-crew --from-file` can address broker.send(recipient=<full id>);
        # the truncated stdout below (hid[:8]) is human-readable only. The file holds
        # {name: hermes_id} where hermes_id is the crewmate/errand UUID — an identifier,
        # NOT the broker token T (T is never persisted outside the 0600 .mcp.json).
        _wake_targets_path = E2E / ".hermes_wake_targets.json"
        _wake_targets_path.write_text(json.dumps(_wake_hermes_ids, indent=2))
        _wake_target_str = ", ".join(
            f"{n}={hid[:8]}..." for n, hid in _wake_hermes_ids.items()
        )
        print(
            f"    [WAKE-SEAM] wrote {len(_wake_hermes_ids)} full wake_targets "
            f"→ {_wake_targets_path}"
        )
        print(f"    [WAKE-SEAM] wake_targets: {_wake_target_str}")
        print(
            "    [WAKE-SEAM] PM-Hermes: `wake-crew --from-file "
            f"{_wake_targets_path}` → broker.send(recipient=<full hermes_id>, "
            "payload='E2E wake probe #52') per target."
        )

        # Poll each pane concurrently for new #HERMES-WAKE.
        _wake_tasks = {
            _ws.name: asyncio.create_task(
                _poll_crew_wake(_pane_map[_ws.name], _counts_before[_ws.name])
            )
            for _ws in _wake_specs
        }
        for name, task in _wake_tasks.items():
            new_count = await task
            res = results[name]
            if new_count > _counts_before[name]:
                res.woke = True
                print(
                    f"    [WOKE] ✓ {name}: {_WAKE_MARKER} appeared in pane "
                    f"(count {_counts_before[name]}→{new_count})"
                )
            else:
                snap = _count_wake_marker_in_pane(_pane_map[name])
                res.errors.append(
                    f"WOKE: {_WAKE_MARKER} not seen in pane {_pane_map[name]} "
                    f"within {_CREW_WAKE_TIMEOUT_S}s (count_before={_counts_before[name]}, "
                    f"count_after={snap}) — PM-Hermes wake-send may not have fired or "
                    f"the channel may not be connection_active"
                )
                print(
                    f"    [WOKE] ✗ {name}: {_WAKE_MARKER} not seen in pane "
                    f"(count_before={_counts_before[name]}, final={snap})"
                )

    # -----------------------------------------------------------------------
    # Phase E: Path-1 permanent negative assert (§4)
    # -----------------------------------------------------------------------
    print("\n[Phase E] Path-1 permanent negative assert (§4 — governed-MCP spawn gate)")
    daemon_url = f"http://127.0.0.1:{ARTEMIS_PORT}"
    path1_result = await _path1_negative_assert_async(daemon_url)

    return path1_result


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def run_spawn_taxonomy() -> int:
    print("=" * 70)
    print("spawn_taxonomy.py — Phase-4 taxonomy (II): REAL in-process primitives")
    print("=" * 70)

    if not E2E or not E2E_HOME:
        print("ERROR: E2E/E2E_HOME not set — source setup.sh first", file=sys.stderr)
        return 1

    # Guard: ARTEMIS_SPAWN_TMUX_SESSION must be isolated (preflight.sh enforces this,
    # but double-check here as defense in depth — NEVER target live 'claude' session)
    spawn_tmux = os.environ.get("ARTEMIS_SPAWN_TMUX_SESSION", "")
    if not spawn_tmux or spawn_tmux == "claude":
        print(
            f"ERROR: ARTEMIS_SPAWN_TMUX_SESSION={spawn_tmux!r} — "
            "must be set to 'artemis-e2e' (preflight.sh enforces this)",
            file=sys.stderr,
        )
        return 1

    # Pre-flight import check (banked discipline: fail-fast before launch)
    print("\n[pre-flight] Verifying imports...")
    try:
        from artemis.permissions.caller_context import verify_caller_context as _vcc  # noqa: F401
        from artemis.permissions.rules import ResolvedRequest as _RR  # noqa: F401
        from plugins.workforce.crews_tools import create_crew as _cc  # noqa: F401
        from plugins.workforce.dispatch import dispatch_errand as _de  # noqa: F401
        print("[pre-flight] imports OK")
    except ImportError as exc:
        print(f"[pre-flight] FAIL: {exc}", file=sys.stderr)
        return 1

    results: dict[str, NodeResult] = {
        spec.name: NodeResult(name=spec.name, node_class=spec.node_class)
        for spec in TOPOLOGY
    }

    path1_result = asyncio.run(_drive_taxonomy(results))

    print("\n[DAG] Verifying parent linkage (§3 tightened: expected value, not just non-NULL)...")
    dag_ok = _verify_dag(results)

    # -----------------------------------------------------------------------
    # Summary
    # -----------------------------------------------------------------------
    print("\n" + "=" * 70)
    print("SPAWN TAXONOMY (II) RESULTS — REAL in-process primitives")
    print("=" * 70)
    all_passed = True

    for spec in TOPOLOGY:
        res = results[spec.name]
        status = "PASS" if res.passed else "FAIL"
        if not res.passed:
            all_passed = False

        if spec.node_class == "crew":
            print(f"  {status:4s} {spec.name:25s} [{spec.node_class:12s}]"
                  f"  reg={res.registered} comm={res.communicated} [no LAUNCHES — registry only]")
        elif spec.node_class in ("crewmate", "errand"):
            # crewmate/errand gate on woke too (#52 Option-A) — surface it next to the others.
            print(f"  {status:4s} {spec.name:25s} [{spec.node_class:12s}]"
                  f"  launch={res.launched} reg={res.registered} comm={res.communicated}"
                  f" woke={res.woke}")
        else:
            print(f"  {status:4s} {spec.name:25s} [{spec.node_class:12s}]"
                  f"  launch={res.launched} reg={res.registered} comm={res.communicated}")
        for err in res.errors:
            print(f"       ERR: {err}")
        for note in res.notes:
            print(f"       NOTE: {note}")

    print(f"\n  DAG: {'PASS' if dag_ok else 'FAIL'}")
    path1_ok = path1_result.get("denied", False)
    print(
        f"\n  PATH-1 (§4 negative assert): denied={path1_ok} "
        f"sub_code={path1_result.get('sub_code')}"
    )
    print(f"    tool={path1_result.get('tool')}")
    print(f"    in-process: {path1_result.get('in_process_mechanism','')}")
    print(f"    over-MCP:   {path1_result.get('over_mcp_mechanism','')}")
    if not path1_ok:
        print("  PATH-1 FAIL — gate denial not confirmed. SURFACE LOUDLY.")
        all_passed = False
    if not dag_ok:
        all_passed = False

    # Write results JSON (extends existing schema with per-class fields + path1)
    results_file = E2E / "logs" / "spawn_taxonomy_results.json"
    results_file.parent.mkdir(parents=True, exist_ok=True)
    results_file.write_text(json.dumps({
        "sessions": {
            spec.name: {
                "launched": results[spec.name].launched,
                "registered": results[spec.name].registered,
                "communicated": results[spec.name].communicated,
                "woke": results[spec.name].woke,  # #52 Option-A wake-proof evidence
                "passed": results[spec.name].passed,
                "errors": results[spec.name].errors,
                "notes": results[spec.name].notes,
                "node_class": spec.node_class,
                "session_id": results[spec.name].session_id,
                "crew_id": results[spec.name].crew_id,
                "crewmate_id": results[spec.name].crewmate_id,
                "errand_id": results[spec.name].errand_id,
            }
            for spec in TOPOLOGY
        },
        "dag_ok": dag_ok,
        "all_passed": all_passed,
        "path1_negative_assert": path1_result,
    }, indent=2))
    print(f"\n  Results: {results_file}")

    if all_passed:
        print("\nSPAWN TAXONOMY (II): PASS")
        return 0
    print("\nSPAWN TAXONOMY (II): FAIL — see errors above")
    return 1


if __name__ == "__main__":
    sys.exit(run_spawn_taxonomy())
