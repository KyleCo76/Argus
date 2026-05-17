# Worker Brief — Surface E: argus-ctl upgrade-plugin / rollback-plugin (a2 / Phase A.a2)

**Author:** tl-plugin-foundation
**Date:** 2026-05-17
**Status:** DRAFT for PM-Argus review-before-launch-script-author (per interim Argus doctrine)
**Worker identity:** `argus-ctl-worker` (per PM convention)
**Spawn:** Option α (Hermes `spawn_agent` + PM-Argus-authored launch script with `--model sonnet`)
**Parent:** tl-plugin-foundation
**Wall-clock estimate:** ~1-1.5 worker-days (per CEO note; ~150-200 LOC across 4 small files; lightest a2 surface)

---

## Surface E in context

Surface E is the final a2 deliverable — the operator-facing admin CLI for plugin upgrade-with-rollback. It creates the `argus-ctl` CLI entry point (no existing one on disk; a1 supervises via systemd-managed wrapper later) and adds two subcommands:
- `argus-ctl upgrade-plugin <plugin_id> [--manifest <new-manifest-path>]` — graceful: drain → swap manifest → restart → verify healthy
- `argus-ctl rollback-plugin <plugin_id>` — drain → restore previous manifest → restart → verify

Future TLs add their own argus-ctl subcommands (claim-session, release-session, break-glass, etc. — Phase B/D scope). The structure must be extensible: each subcommand is its own file under `argus/ctl/`; dispatcher discovers + registers them.

**Not in this worker's scope:**
- The argus-ctl ↔ daemon IPC mechanism (separate work; production argus-ctl will connect to running daemon over a UDS admin socket — post-Phase-A or in a future TL's scope; for THIS surface, argus-ctl instantiates PluginSupervisor in-process for verification + treats it as the production-equivalent orchestration)
- Other subcommands (claim-session, break-glass, etc. — Phase B/D's domain)
- systemd-managed wrapper script (a1's TL-Daemon-Core territory)
- Daemon connection / auth (no daemon-side admin socket exists yet)

**Scope simplification (sealed):** argus-ctl in v1 Phase A acts on a `PluginSupervisor` instance constructed in the CLI's own process. This satisfies CR-A item 11 ("upgrade-plugin / rollback-plugin round-trip on stub plugin succeeds") via in-process orchestration. Production daemon-attached argus-ctl is a future TL's coordination concern; this surface's argus-ctl is the orchestration LOGIC + CLI structure.

---

## 1. Identity + scope

| | |
|---|---|
| **Agent ID** | `argus-ctl-worker` |
| **Role** | sonnet implementation WORKER |
| **Parent** | `tl-plugin-foundation` |
| **Hermes target for STATUS_REPORTs** | `tl-plugin-foundation` |
| **Working directory** | per PM-Argus convention (likely `/tmp/argus-ctl-worker/`) |
| **Spawn mechanism** | Option α |

---

## 2. DOCTRINE BLOCK (verbatim — DO NOT paraphrase)

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer. PM-Argus's worker launch script passes `--model sonnet` to claude;
you spawn directly on sonnet from turn 1 — no action required from you.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Plugin-Foundation).

You may NOT modify .claude/settings.json or any user-global file.

You report completion via Hermes STATUS_REPORT to TL-Plugin-Foundation;
sub-task boundaries are TL-defined. Mid-flight escalation on non-trivial
findings (scope-drift, unexpected pyright/ruff errors, interface
incompatibility) is REQUIRED — do not silently push past.
```

**Additional doctrine:**
- LSP-vs-CLI provenance: only escalate on CLI tool failures.
- Hermes message_type: `STATUS_REPORT` (child→parent).
- L0 send-keys after every Hermes send to tl-plugin-foundation.
- Pre-flight import check at worker launch (already baked into PM's patched launch template — no action needed from you; just be aware that if imports fail you'll be told before token issuance).

---

## 3. Bootstrap order

1. **This brief in full** (you're reading it).
2. **Plan §Phase-A `<mandatory>` block + a2 paragraph + §6.E:** `docs/plans/designs/argus-plan.md` lines 142–199. §6.E specifically: "argus-ctl subcommands: upgrade-plugin, rollback-plugin (admin CLI living in the same argus-ctl entry point that a1's TL-Daemon-Core supervises)" — confirms a2 OWNS the upgrade/rollback subcommands.
3. **The completed Surface D supervisor:** `argus/plugin/supervisor.py`. Read in full. You will instantiate `PluginSupervisor` + call its `restart_plugin()`, `stop_plugin()`, `start_plugin()` methods. The verification flow uses `discover_and_start_all()` for initial plugin loading.
4. **The completed Surface A manifest:** `argus/plugin/manifest.py`. Read for `load_manifest()` + `dump_manifest()` (the upgrade-plugin subcommand swaps manifest files; rollback restores previous). PluginManifest's `dump_manifest` writes via tomli-w atomic temp+rename.
5. **The sealed interface contracts:** `argus/_interfaces.py` — informational; you don't instantiate Database/ProcessSupervisor directly (the verification harness does, mirroring Surface D's Option B stub approach).
6. **Conductor Review A item 11** (your acceptance gate): `docs/plans/designs/argus-plan.md` line 221 — "`argus-ctl upgrade-plugin / rollback-plugin` round-trip on the stub plugin succeeds."

**Forbidden reads:** other plan phase sections; design doc; Phase F materials.

---

## 4. Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED)

```
mcp__hermes__send_message(
    target='tl-plugin-foundation',
    message_type='STATUS_REPORT',
    payload='Bootstrap complete: brief absorbed; argus-ctl entry point creation scope clear (no existing entry; a2 creates structure for future subcommand extension); Surface A/D dependencies identified; CR-A item 11 verification approach (in-process supervisor orchestration mirroring Surface D Option B pattern) understood; beginning implementation.'
)
```

Plus L0 send-keys notify.

---

## 5. Scope — files to author

### 5.1 `argus/ctl/__init__.py` — main CLI dispatcher (~40 LOC)

Argparse-based main dispatcher. argparse from stdlib (no new dep). Subparser auto-discovery from this file's siblings (`upgrade.py`, `rollback.py`).

```python
"""argus-ctl admin CLI — main dispatcher.

Subcommand pattern: each subcommand file under argus/ctl/ exports
`register(subparsers)` that adds its subparser, and `run(args) -> int`
that executes. New subcommands (future TLs) just add a file + import.
"""

from __future__ import annotations

import argparse
import importlib
import pkgutil
import sys
from typing import Callable, Protocol


class _Subcommand(Protocol):
    def register(self, subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None: ...
    def run(self, args: argparse.Namespace) -> int: ...


def _discover_subcommands() -> dict[str, _Subcommand]:
    """Discover argus/ctl/<name>.py modules (excluding __init__ + __main__).
    Each must expose `register(subparsers)` + `run(args) -> int`."""
    import argus.ctl
    subcommands: dict[str, _Subcommand] = {}
    for module_info in pkgutil.iter_modules(argus.ctl.__path__):
        if module_info.name.startswith("_"):
            continue  # skip __init__, __main__, etc.
        mod = importlib.import_module(f"argus.ctl.{module_info.name}")
        if hasattr(mod, "register") and hasattr(mod, "run"):
            subcommands[module_info.name.replace("_", "-")] = mod
    return subcommands


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="argus-ctl", description="Argus admin CLI")
    subparsers = parser.add_subparsers(dest="subcommand", required=True)
    
    subcommands = _discover_subcommands()
    for sc in subcommands.values():
        sc.register(subparsers)
    
    args = parser.parse_args(argv)
    sc = subcommands[args.subcommand]
    return sc.run(args)


if __name__ == "__main__":
    sys.exit(main())
```

### 5.2 `argus/ctl/__main__.py` — module entry (`python -m argus.ctl`) (~3 LOC)

```python
from argus.ctl import main
import sys

sys.exit(main())
```

### 5.3 `argus/ctl/upgrade_plugin.py` — upgrade-plugin subcommand (~60-80 LOC)

Module name uses underscore (`upgrade_plugin.py`); subcommand name becomes `upgrade-plugin` via dispatcher's `name.replace("_", "-")`.

**Algorithm:**
```
upgrade-plugin <plugin_id> --manifest <new-manifest-path> [--plugins-dir <path>] [--grace-seconds <float>]:

1. Validate new-manifest-path exists + load_manifest validates it
2. Connect to a PluginSupervisor (in v1 Phase A scope: construct in-process via
   Option B stub ProcessSupervisor; future production: connect to running
   daemon — out of this surface's scope)
3. Verify plugin_id is currently HEALTHY (refuse upgrade on non-HEALTHY state;
   exit code 2 with clear error)
4. Read current manifest at <plugins-dir>/<plugin_id>/argus-plugin.toml as
   backup_manifest_data (in-memory dict; will be written to a temp backup file)
5. Write backup to <plugins-dir>/<plugin_id>/.argus-plugin.toml.backup
   (atomic via temp+rename)
6. Replace <plugins-dir>/<plugin_id>/argus-plugin.toml with new manifest
   (atomic via temp+rename; preserve PluginManifest validation)
7. Call supervisor.restart_plugin(plugin_id, grace_seconds=grace_seconds)
8. Verify state is HEALTHY (poll up to spawning_timeout_seconds + 1s slack)
9. If healthy: exit 0 with success message
   If not healthy by deadline: AUTOMATIC ROLLBACK:
     a. swap <plugins-dir>/<plugin_id>/.argus-plugin.toml.backup back to argus-plugin.toml
     b. supervisor.restart_plugin(plugin_id)
     c. exit 1 with rollback message
10. Delete .argus-plugin.toml.backup on successful upgrade (only after verify)
```

**Key constraints (sealed):**
- Atomic file writes via temp+rename (use `dump_manifest` from Surface A which already does this)
- Backup file MUST be created BEFORE writing new manifest (so we can rollback)
- AUTOMATIC ROLLBACK on verify failure — operator must explicitly request rollback-plugin if they want to roll back a SUCCESSFUL upgrade (different semantic)
- Exit codes: 0 = success; 1 = upgrade failed + rolled back; 2 = invalid input (manifest doesn't validate, plugin not HEALTHY); 3 = supervisor unavailable

### 5.4 `argus/ctl/rollback_plugin.py` — rollback-plugin subcommand (~50-70 LOC)

**Algorithm:**
```
rollback-plugin <plugin_id> [--plugins-dir <path>] [--grace-seconds <float>]:

1. Verify <plugins-dir>/<plugin_id>/.argus-plugin.toml.backup exists
   (if not: exit 2 with "no backup available; nothing to rollback")
2. Verify plugin_id is currently HEALTHY (or DEAD or DISABLED; refuse on
   transitional states like SPAWNING/DRAINING/FAILED_BACKOFF; exit 2)
3. Load backup manifest; validate via load_manifest
4. Atomic swap: rename argus-plugin.toml → .argus-plugin.toml.preupgrade-rollback
   (preserves the post-upgrade state in case the operator wants to recover)
   THEN rename .argus-plugin.toml.backup → argus-plugin.toml
5. Call supervisor.restart_plugin(plugin_id, grace_seconds=grace_seconds)
6. Verify state is HEALTHY (poll up to spawning_timeout_seconds + 1s slack)
7. If healthy: delete .argus-plugin.toml.preupgrade-rollback; exit 0
   If not healthy: keep .argus-plugin.toml.preupgrade-rollback for forensics;
   exit 1 with "rollback failed; manual recovery needed"
```

### 5.5 pyproject.toml: add `[project.scripts]` entry — COORDINATION CONCERN

```toml
[project.scripts]
argus-ctl = "argus.ctl:main"
```

PM-Argus owns pyproject.toml; worker should NOT modify it. If `[project.scripts]` section does NOT exist when worker checks, **escalate to tl-plugin-foundation immediately on first run**. PM will add the entry + pip install -e . (or equivalent) so the `argus-ctl` command appears in .venv/bin/.

### 5.6 Inline async verification harness (single `python -c` invocation)

For CR-A item 11 verification:

```python
import asyncio
import tempfile
import shutil
from pathlib import Path

from argus.plugin.manifest import PluginManifest, PluginInfo, Lifecycle, Permissions, ToolsCapability, load_manifest
from argus.plugin.state_machine import StateMachine, PluginState
from argus.plugin.supervisor import PluginSupervisor
from argus.ctl.upgrade_plugin import run as upgrade_run
from argus.ctl.rollback_plugin import run as rollback_run

# Re-use Surface D's Option B _StubProcessSupervisor pattern (adapt the harness
# code from argus/plugin/supervisor.py's verification — or define inline)

async def main():
    # Setup: temp plugins_dir with one plugin (argus-reference-stub)
    # Setup: temp /tmp/argus-verify/<name>/ for sockets
    # Construct StateMachine + _StubProcessSupervisor + _StubDB
    # Construct PluginSupervisor
    # Test 1: supervisor.discover_and_start_all() → plugin reaches HEALTHY
    # Test 2: Modify the manifest (e.g., bump version 0.1.0 → 0.1.1) → write to
    #         a temp new-manifest.toml
    #         Construct argparse.Namespace mirroring `upgrade-plugin <id> --manifest <new>`
    #         Call upgrade_run(args)
    #         Verify exit code == 0
    #         Verify supervisor.get_state(plugin_id) == HEALTHY
    #         Verify the on-disk argus-plugin.toml is now version 0.1.1
    #         Verify .argus-plugin.toml.backup is deleted (successful upgrade)
    # Test 3: Construct argparse.Namespace mirroring `rollback-plugin <id>`
    #         (No .backup now — should exit 2 since no backup; verify error message)
    # Test 4: Re-do upgrade-plugin (creates new backup) → rollback-plugin → verify
    #         exit 0 + version back to 0.1.0 + backup file lifecycle correct
    # Test 5: Upgrade-plugin with intentionally-broken new manifest (e.g., spawning_timeout
    #         out of bounds) → verify exit 2 with validation error BEFORE any
    #         file mutation
    # (Optional Test 6: simulate verify-after-upgrade failure → automatic rollback path)
    print("PASS: all upgrade-plugin + rollback-plugin tests")

asyncio.run(main())
```

**This is NOT pytest** — single `python -c` invocation per Strategy 1 discipline.

The verification harness is the trickiest part of Surface E (interacts with PluginSupervisor + supervisor's _StubProcessSupervisor + temp file lifecycle). Worker may CRIB the _StubProcessSupervisor code from `argus/plugin/supervisor.py`'s verification (worker's own prior work) — that's encouraged for consistency.

---

## 6. Mid-flight checkpoint STATUS_REPORTs

Event-driven on escalation + ONE planned mid-flight:

**Planned checkpoint:** "subcommand dispatcher + upgrade-plugin + rollback-plugin complete; beginning verification harness" — useful TL orchestration signal.

**Escalation-driven triggers (per §9):**
- pyproject.toml `[project.scripts]` add escalation (§5.5)
- Surface D supervisor.py API surface doesn't match assumptions (escalate; do NOT modify supervisor.py)
- Atomic file write semantics question (use Surface A's dump_manifest pattern)
- pyright/ruff CLI errors

---

## 7. Pre-CI verification

```bash
.venv/bin/ruff check argus/  # or ~/.local/bin/ruff per env discovery
.venv/bin/pyright argus/
git add argus/ctl/
git diff --cached --stat
```

Acceptable: ruff clean; pyright 0 errors / 0 warnings / 0 informations. NO pytest.

---

## 8. Completion STATUS_REPORT format

```
== Deliverables ==
- argus/ctl/__init__.py (X lines, main dispatcher + subcommand discovery)
- argus/ctl/__main__.py (X lines, python -m argus.ctl entry)
- argus/ctl/upgrade_plugin.py (X lines, upgrade-plugin subcommand)
- argus/ctl/rollback_plugin.py (X lines, rollback-plugin subcommand)
- pyproject.toml: [project.scripts] argus-ctl = "argus.ctl:main" (added by PM at escalation OR unchanged-if-PM-pre-landed)

== Verification (CLI tools only) ==
- ruff check argus/ → PASS
- pyright argus/ → PASS
- Inline async harness: ALL N tests PASS
  - Test 1: discover + start → HEALTHY ✓
  - Test 2: upgrade-plugin happy path → version bump verified ✓
  - Test 3: rollback-plugin without backup → exit 2 ✓
  - Test 4: full upgrade + rollback round-trip → exit 0 ✓
  - Test 5: invalid manifest → exit 2 before file mutation ✓
  - (Test 6 if implemented: auto-rollback on verify failure ✓)

== Design-points coverage ==
- Subcommand auto-discovery via pkgutil + register/run Protocol ✓
- Atomic file writes via dump_manifest (temp+rename) ✓
- Backup file lifecycle: created before upgrade; deleted on success; preserved on failure ✓
- Sealed exit code conventions (0/1/2/3) ✓
- Refuse upgrade on non-HEALTHY state ✓
- Refuse rollback without .backup file ✓
- AUTOMATIC ROLLBACK on upgrade verify-failure ✓
- Surface D supervisor API consumption (restart_plugin / get_state / state_machine.HEALTHY) ✓

== Stage state ==
[git status --short]

== Notes / surprises ==
[any non-routine items]
```

---

## 9. Escalation conditions

1. **pyproject.toml `[project.scripts]` add** (§5.5) — escalate immediately.
2. **pyright / ruff CLI errors** unresolvable in one cycle.
3. **Surface D supervisor.py API mismatch** — sealed; do NOT modify; escalate.
4. **Surface A manifest.py API mismatch** — sealed; do NOT modify; escalate.
5. **Atomic file write semantics confusion** — use Surface A's dump_manifest pattern (already proven; temp+rename via os.replace).
6. **Subcommand discovery + Protocol pattern confusion** — STOP and escalate.
7. **In-process Option B stub ProcessSupervisor reuse confusion** — crib from supervisor.py verification; if cribbing hits friction, escalate.
8. **pyproject.toml modification temptation beyond §5.5** — STOP and escalate.

**Escalation routing:** ALWAYS to `tl-plugin-foundation`.

---

## 10. Definition of done

- 4 files staged (`argus/ctl/__init__.py` + `argus/ctl/__main__.py` + `argus/ctl/upgrade_plugin.py` + `argus/ctl/rollback_plugin.py`)
- `pyproject.toml [project.scripts]` either updated by PM or unchanged if pre-landed
- `ruff check` + `pyright` both CLI-clean
- Inline async verification harness PASSES all 5+ tests
- Completion STATUS_REPORT delivered per §8

PM-Argus + tl-plugin-foundation cross-cut review; on PASS, this is **Surface E → CR-A item 11 PASS**. 

After Surface E PASS + a1 CR-A items 1-7+12 verified → Phase A aggregate conductor review → Phase A COMPLETE → Phases B+C+F parallel kickoff unlocks.

— tl-plugin-foundation (2026-05-17)
