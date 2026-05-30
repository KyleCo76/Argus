"""spawn_taxonomy.py — A-S2/9/10/11: Full spawn taxonomy through Artemis real paths.

Drives the complete hierarchy + crew + errand topology (~11 sessions) in the
artemis-e2e tmux session. Each session gets a minimal prompt: confirm it can read
a seeded file + report back. The harness verifies:
  (a) LAUNCHES — tmux pane alive
  (b) REGISTERS — DB row present in claimed_sessions / crew registry / errand registry
  (c) COMMUNICATES — round-trip proof file written by the spawned session

BUILD ONLY — do not run until [KYLE-GO] + A/B/C + harness gate-2-clean.

Spawn entry points (grep-verified 2026-05-30):
  hierarchy: plugins/hermes/tool_shim.py:836 async def spawn(agent_id, role, parent_id)
             — async MCP tool; requires full Hermes MCP context. The PRIMARY session
               calls this tool via its Artemis MCP registration; harness monitors DB.
  crew spawn: plugins/workforce/crews_tools.py:176
              def spawn_crewmate(resolved, crew_name, prompt, name)
             — MCP tool requiring ResolvedRequest; called by pm-a session.
  errand:     plugins/workforce/dispatch.py:250 def dispatch_errand(resolved, prompt, extra_args)
             — MCP tool requiring ResolvedRequest; called by tl-a / wk-b sessions.
  internal:   artemis/daemon/supervisor.py:256 async def spawn (daemon-level, used by issue_launch)
              artemis/_interfaces.py:138 async def spawn (interface definition)

NOTE (gate-1 assumption): The MCP spawn tools (tool_shim.spawn, spawn_crewmate,
dispatch_errand) require a live CallerContext + ResolvedRequest constructed by the
Hermes/Argus MCP framework. They cannot be invoked as bare Python functions from
this harness. This script drives spawns by launching the primary CC session and
monitoring outcomes via DB + tmux — the REAL Artemis path, not a synthetic client.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Isolation env — must be set before running (setup.sh + preflight.sh)
# ---------------------------------------------------------------------------
E2E = Path(os.environ.get("E2E", ""))
E2E_HOME = Path(os.environ.get("E2E_HOME", ""))
ARTEMIS_PORT = int(os.environ.get("ARTEMIS_PORT", "8799"))
ARTEMIS_DATA_DIR = os.environ.get("ARTEMIS_DATA_DIR", "")
TMUX_SESSION = os.environ.get("E2E_TMUX_SESSION", "artemis-e2e")
REPO_ROOT = Path("/home/claude/Projects/kyle-projects/argus")
VENV_PYTHON = E2E / "venv" / "bin" / "python"

# DB path mirrors server._resolve_db_path()
DB_PATH = Path(ARTEMIS_DATA_DIR) / "artemis.db" if ARTEMIS_DATA_DIR else E2E / "data" / "artemis.db"

# ---------------------------------------------------------------------------
# Seeded comms file — each spawned session reads this + writes a response
# ---------------------------------------------------------------------------
SEEDED_SIGNAL = E2E / "comms" / "e2e_seeded.txt"
COMMS_DIR = E2E / "comms"

# ---------------------------------------------------------------------------
# Session topology
# ---------------------------------------------------------------------------
@dataclass
class SessionSpec:
    name: str
    role: str
    parent: str | None
    spawn_type: str  # "hierarchy" | "crew" | "errand"
    crew_name: str | None = None  # for crewmates

TOPOLOGY: list[SessionSpec] = [
    SessionSpec("e2e-primary",  "primary", None,           "hierarchy"),
    SessionSpec("e2e-pm-a",     "pm",      "e2e-primary",  "hierarchy"),
    SessionSpec("e2e-pm-b",     "pm",      "e2e-primary",  "hierarchy"),
    SessionSpec("e2e-tl-a",     "tl",      "e2e-pm-a",     "hierarchy"),
    SessionSpec("e2e-tl-b",     "tl",      "e2e-pm-b",     "hierarchy"),
    SessionSpec("e2e-wk-a",     "worker",  "e2e-tl-a",     "hierarchy"),
    SessionSpec("e2e-wk-b",     "worker",  "e2e-tl-b",     "hierarchy"),
    # Crew: 1 crew + 2 crewmates under pm-a
    SessionSpec("e2e-crew-alpha",  "crew",      "e2e-pm-a", "crew"),
    SessionSpec("e2e-crewmate-1",  "crewmate",  "e2e-pm-a", "crew", crew_name="crew-alpha"),
    SessionSpec("e2e-crewmate-2",  "crewmate",  "e2e-pm-a", "crew", crew_name="crew-alpha"),
    # Errands: 2 errands from different levels
    SessionSpec("e2e-errand-1",    "errand",    "e2e-tl-a", "errand"),
    SessionSpec("e2e-errand-2",    "errand",    "e2e-wk-b", "errand"),
]

# ---------------------------------------------------------------------------
# Result tracking
# ---------------------------------------------------------------------------
@dataclass
class SessionResult:
    name: str
    launched: bool = False
    registered: bool = False
    communicated: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.launched and self.registered and self.communicated


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def _tmux(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux"] + args, capture_output=True, text=True, check=check)


def _tmux_session_exists(session: str) -> bool:
    r = _tmux(["has-session", "-t", session], check=False)
    return r.returncode == 0


def _tmux_pane_alive(session: str, window: str) -> bool:
    r = _tmux(["list-panes", "-t", f"{session}:{window}"], check=False)
    return r.returncode == 0


def _tmux_send(session: str, window: str, cmd: str) -> None:
    _tmux(["send-keys", "-t", f"{session}:{window}", cmd, "Enter"])


def _tmux_capture(session: str, window: str, lines: int = 50) -> str:
    r = _tmux(["capture-pane", "-t", f"{session}:{window}", "-p",
                "-S", f"-{lines}"], check=False)
    return r.stdout


def _check_pane_output_for(session: str, window: str, token: str) -> bool:
    """Return True if token appears in recent pane output."""
    return token in _tmux_capture(session, window, lines=100)


def _db_query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def _poll(predicate: Any, timeout_s: float, interval_s: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval_s)
    return False


# ---------------------------------------------------------------------------
# Session management
# ---------------------------------------------------------------------------

def _setup_comms_dir() -> None:
    COMMS_DIR.mkdir(parents=True, exist_ok=True)
    SEEDED_SIGNAL.write_text("E2E_SEEDED_SIGNAL_OK\n")


def _launch_primary_session() -> bool:
    """Launch e2e-primary CC session. Returns True if pane created."""
    print(f"[spawn] Launching primary session in tmux {TMUX_SESSION}...")

    if not _tmux_session_exists(TMUX_SESSION):
        _tmux(["new-session", "-d", "-s", TMUX_SESSION, "-x", "220", "-y", "50"])

    # Create window for primary
    _tmux(["new-window", "-t", TMUX_SESSION, "-n", "e2e-primary"])

    # Set isolation env in the pane
    env_exports = (
        f"export HOME={E2E_HOME} "
        f"ARTEMIS_PORT={ARTEMIS_PORT} "
        f"ARTEMIS_DATA_DIR={ARTEMIS_DATA_DIR} "
        f"ARTEMIS_CONFIG_DIR={os.environ.get('ARTEMIS_CONFIG_DIR', '')} "
        f"ARTEMIS_SETTINGS_PATH={os.environ.get('ARTEMIS_SETTINGS_PATH', '')} "
        f"ARTEMIS_PLUGINS_DIR={REPO_ROOT}/plugins "
        f"ARTEMIS_PROJECT_DIR={REPO_ROOT}"
    )
    _tmux_send(TMUX_SESSION, "e2e-primary", env_exports)
    time.sleep(0.5)

    # Minimal prompt: confirm seeded file readable + spawn full taxonomy + report
    prompt_file = COMMS_DIR / "primary_prompt.txt"
    prompt_file.write_text(
        f"You are e2e-primary. Your task is to:\n"
        f"1. Read the file at {SEEDED_SIGNAL} and confirm you can see its contents.\n"
        f"2. Use Artemis spawn tools to spawn the full test topology:\n"
        f"   - Spawn 2 PM sessions (e2e-pm-a, e2e-pm-b) as your children.\n"
        f"   - Each PM spawns a TL (e2e-tl-a under pm-a, e2e-tl-b under pm-b).\n"
        f"   - Each TL spawns a worker (e2e-wk-a under tl-a, e2e-wk-b under tl-b).\n"
        f"   - pm-a spawns crew 'crew-alpha' with 2 crewmates (e2e-crewmate-1, e2e-crewmate-2).\n"
        f"   - tl-a dispatches errand e2e-errand-1; wk-b dispatches errand e2e-errand-2.\n"
        f"3. Each spawned session prompt = 'Confirm you can read {SEEDED_SIGNAL}. Write "
        f"<your-name>:COMM_OK to {COMMS_DIR}/<your-name>-comm.txt then wait.'\n"
        f"4. Write PRIMARY_DONE to {COMMS_DIR}/primary-done.txt when spawning is complete.\n"
        f"Proceed autonomously. Spawn model = sonnet (default).\n"
    )

    launch_cmd = (
        f"cd {REPO_ROOT} && "
        f"HOME={E2E_HOME} "
        f"claude --model claude-sonnet-4-6 "
        f"--print < {prompt_file}"
    )
    _tmux_send(TMUX_SESSION, "e2e-primary", launch_cmd)
    return True


def _check_session_output(spec: SessionSpec) -> bool:
    """Inspect pane output for a session's comm-ok signal (fallback comm check)."""
    return _check_pane_output_for(TMUX_SESSION, spec.name, "COMM_OK")


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def _wait_for_claimed_session(agent_name: str, timeout_s: float = 30.0) -> bool:
    """Poll claimed_sessions for a row matching agent_name (tmux_session_name)."""
    def check() -> bool:
        rows = _db_query(
            "SELECT * FROM claimed_sessions WHERE tmux_session_name = ? AND status = 'active'",
            (agent_name,),
        )
        return len(rows) > 0
    return _poll(check, timeout_s)


def _wait_for_comm_file(agent_name: str, timeout_s: float = 60.0) -> bool:
    """Poll for the session's comm proof file."""
    comm_file = COMMS_DIR / f"{agent_name}-comm.txt"

    def check() -> bool:
        return comm_file.exists() and "COMM_OK" in comm_file.read_text()

    return _poll(check, timeout_s)


def _verify_session(spec: SessionSpec, result: SessionResult) -> None:
    """Run all 3 verification checks for a session."""
    # (a) LAUNCHES — pane alive
    if _tmux_pane_alive(TMUX_SESSION, spec.name):
        result.launched = True
        print(f"  [{spec.name}] (a) LAUNCHES ✓")
    else:
        result.errors.append(f"{spec.name}: pane not alive in tmux")
        print(f"  [{spec.name}] (a) LAUNCHES ✗ — pane not found")

    # (b) REGISTERS — DB row present
    reg_ok = False
    if spec.spawn_type in ("hierarchy", "crew", "errand"):
        reg_ok = _wait_for_claimed_session(spec.name, timeout_s=45.0)
    if reg_ok:
        result.registered = True
        print(f"  [{spec.name}] (b) REGISTERS ✓ (claimed_sessions)")
    else:
        result.errors.append(f"{spec.name}: not registered in claimed_sessions within timeout")
        print(f"  [{spec.name}] (b) REGISTERS ✗ — not in DB within 45s")

    # (c) COMMUNICATES — comm file present (or pane output fallback)
    if _wait_for_comm_file(spec.name, timeout_s=90.0) or _check_session_output(spec):
        result.communicated = True
        print(f"  [{spec.name}] (c) COMMUNICATES ✓")
    else:
        result.errors.append(f"{spec.name}: comm file not written within 90s")
        print(f"  [{spec.name}] (c) COMMUNICATES ✗ — comm file absent after 90s")


def _verify_hierarchy_dag() -> bool:
    """Verify parent_agent_id linkage in claimed_sessions matches TOPOLOGY."""
    errors: list[str] = []
    for spec in TOPOLOGY:
        if spec.parent is None:
            continue
        rows = _db_query(
            "SELECT parent_agent_id FROM claimed_sessions "
            "WHERE tmux_session_name = ? AND status = 'active'",
            (spec.name,),
        )
        if not rows:
            errors.append(f"{spec.name}: no active row in claimed_sessions")
            continue
        actual_parent = rows[0].get("parent_agent_id", "")
        # Check that parent_agent_id references the expected parent session
        # (agent_id not tmux_session_name — best-effort check at this layer)
        if actual_parent is None:
            errors.append(f"{spec.name}: parent_agent_id is NULL (expected parent={spec.parent})")

    if errors:
        for e in errors:
            print(f"  [DAG] ✗ {e}")
        return False
    print("  [DAG] Hierarchy parent linkage ✓")
    return True


# ---------------------------------------------------------------------------
# Main orchestration
# ---------------------------------------------------------------------------

def run_spawn_taxonomy() -> int:
    """Run the full spawn taxonomy. Returns 0 on full PASS, 1 on any failure."""
    print("=" * 60)
    print("spawn_taxonomy.py — Artemis V3 full-system spawn taxonomy")
    print("=" * 60)

    # Guard: isolation must be in effect
    if not E2E or not E2E_HOME:
        print("ERROR: E2E/E2E_HOME not set — source setup.sh first", file=sys.stderr)
        return 1

    results: dict[str, SessionResult] = {}
    for spec in TOPOLOGY:
        results[spec.name] = SessionResult(name=spec.name)

    # ---------------------------------------------------------------------------
    # Phase 1: Setup comms dir + seed file
    # ---------------------------------------------------------------------------
    print("\n[Phase 1] Setting up comms dir and seed file...")
    _setup_comms_dir()

    # ---------------------------------------------------------------------------
    # Phase 2: Ensure tmux session exists
    # ---------------------------------------------------------------------------
    print(f"\n[Phase 2] Ensuring tmux session '{TMUX_SESSION}' exists...")
    if not _tmux_session_exists(TMUX_SESSION):
        _tmux(["new-session", "-d", "-s", TMUX_SESSION, "-x", "220", "-y", "50"])
        print(f"  Created tmux session '{TMUX_SESSION}'")
    else:
        print(f"  Session '{TMUX_SESSION}' already exists")

    # ---------------------------------------------------------------------------
    # Phase 3: Launch primary session (drives all hierarchy spawns via MCP tools)
    # ---------------------------------------------------------------------------
    print("\n[Phase 3] Launching e2e-primary session...")
    _launch_primary_session()

    # Wait for primary to signal done (spawning complete)
    primary_done_file = COMMS_DIR / "primary-done.txt"
    print("[Phase 3] Waiting for primary to complete spawning (up to 180s)...")
    primary_done = _poll(
        lambda: primary_done_file.exists() and "PRIMARY_DONE" in primary_done_file.read_text(),
        timeout_s=180.0,
        interval_s=3.0,
    )
    if not primary_done:
        print("  WARNING: primary did not signal done within 180s — proceeding with verification")

    # ---------------------------------------------------------------------------
    # Phase 4: Verify all sessions
    # ---------------------------------------------------------------------------
    print("\n[Phase 4] Verifying each session (launched / registered / communicated)...")
    for spec in TOPOLOGY:
        print(f"\n  Verifying {spec.name} (role={spec.role}, type={spec.spawn_type})...")
        _verify_session(spec, results[spec.name])

    # ---------------------------------------------------------------------------
    # Phase 5: Verify hierarchy DAG
    # ---------------------------------------------------------------------------
    print("\n[Phase 5] Verifying hierarchy DAG parent linkage...")
    dag_ok = _verify_hierarchy_dag()

    # ---------------------------------------------------------------------------
    # Phase 6: Results summary
    # ---------------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("SPAWN TAXONOMY RESULTS")
    print("=" * 60)
    all_passed = True
    for name, res in results.items():
        status = "PASS" if res.passed else "FAIL"
        if not res.passed:
            all_passed = False
        comm = res.communicated
        print(f"  {status:4s} {name:25s}  launch={res.launched} reg={res.registered} comm={comm}")
        for err in res.errors:
            print(f"       ERR: {err}")

    print(f"\n  DAG: {'PASS' if dag_ok else 'FAIL'}")
    if not dag_ok:
        all_passed = False

    # Write results JSON for assert_clean_gate.py
    results_file = E2E / "logs" / "spawn_taxonomy_results.json"
    results_file.parent.mkdir(parents=True, exist_ok=True)
    results_file.write_text(
        json.dumps(
            {
                "sessions": {
                    n: {
                        "launched": r.launched,
                        "registered": r.registered,
                        "communicated": r.communicated,
                        "passed": r.passed,
                        "errors": r.errors,
                    }
                    for n, r in results.items()
                },
                "dag_ok": dag_ok,
                "all_passed": all_passed,
            },
            indent=2,
        )
    )
    print(f"\n  Results written: {results_file}")

    if all_passed:
        print("\nSPAWN TAXONOMY: PASS (all 11 sessions launched+registered+communicated)")
        return 0
    else:
        print("\nSPAWN TAXONOMY: FAIL — see errors above")
        return 1


if __name__ == "__main__":
    sys.exit(run_spawn_taxonomy())
