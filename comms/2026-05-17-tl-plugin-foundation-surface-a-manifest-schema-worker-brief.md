# Worker Brief — Surface A: Plugin Manifest Schema (a2 / Phase A.a2 / W1-equivalent)

**Author:** tl-plugin-foundation
**Date:** 2026-05-17
**Status:** DRAFT for PM-Argus review-before-launch-script-author (per interim Argus doctrine)
**Worker identity (proposed):** `w1-manifest-schema-worker` (final agent_id at PM-Argus' discretion)
**Spawn:** Option α (Hermes `spawn_agent` + PM-Argus-authored launch script with `--model sonnet`)
**Parent:** tl-plugin-foundation
**Wall-clock estimate:** 1.5 worker-days (single coherent file + reference TOML + minimal package skeleton)

---

## Surface A in context

This is a2's W1-equivalent — the lowest-dep, foundation-of-foundations file for Argus Phase A.a2. Every other a2 worker (Surface B control-plane, Surface C state machine, Surface D supervisor, Surface E argus-ctl) consumes the manifest types defined here. The reference TOML produced as a verification artifact is the Phase A acceptance gate for Conductor Review A item 8.

**Not in this worker's scope:**
- Aggregator code (Phase F's domain — Plugin-Extensions sub-TL)
- Per-capability detailed field schemas beyond the discriminator skeleton (Phase F extends each variant)
- Permission enforcement logic (Phase E's TL-Permissions; manifest only DECLARES required_relationship)
- Control-plane RPC server (Surface B's worker)
- Plugin sub-process lifecycle (Surfaces C+D's workers)
- argus-ctl admin CLI (Surface E's worker)

---

## 1. Identity + scope

| | |
|---|---|
| **Agent ID** | `w1-manifest-schema-worker` (or PM-Argus override) |
| **Role** | sonnet implementation WORKER (achieved via launch script `--model sonnet`) |
| **Parent** | `tl-plugin-foundation` (you report up to me) |
| **Hermes target for STATUS_REPORTs** | `tl-plugin-foundation` (parent; STATUS_REPORT direction is validator-accepted child→parent) |
| **Working directory** | per PM-Argus convention (likely `argus/workers/w1-manifest-schema-worker/` or workdir-bind to repo root — PM-Argus decides at launch) |
| **Spawn mechanism** | Option α — `mcp__hermes__spawn_agent` from PM-Argus, who authors + executes the launch script |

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

**Additional doctrine for this brief:**
- LSP-vs-CLI provenance: only escalate on CLI tool failures (`ruff` / `pyright` invoked from your shell). Claude Code's harness-level LSP pyright surfaces hints (e.g., `reportUnusedParameter`) that the CI-run CLI pyright does NOT flag. CI uses CLI. LSP-only diagnostics are editor convenience — IGNORE them.
- Hermes message_type for your STATUS_REPORTs: `STATUS_REPORT` (validator-accepted child→parent direction; works because tl-plugin-foundation is your parent).
- L0 send-keys discipline: after every Hermes `send_message` to `tl-plugin-foundation`, follow up with `tmux send-keys -t claude:tl-plugin-foundation '#SEND-KEYS <one-line pointer>' Enter` (≤300 chars single-line). PM-Argus will retire L0 for your link if/when L1 channel-notify proves reliable.

---

## 3. Bootstrap order (read in this order — DO NOT skip)

1. **This brief in full** (you're reading it).
2. **Plan §Phase-A `<mandatory>` block + the a2 paragraph (sealed):** `docs/plans/designs/argus-plan.md` lines 142–199. The `<mandatory>` block is non-negotiable; if you feel tempted to deviate, escalate to tl-plugin-foundation.
3. **The sealed interface contracts:** `argus/_interfaces.py` — specifically the a2-owned section. You will `from argus._interfaces import` the spawning-timeout bounds + `ARGUS_CONTROL_SOCK_PATH_TEMPLATE` (for docstring reference).
4. **Conductor Review A item 8** (your acceptance gate): `docs/plans/designs/argus-plan.md` lines 217–218 — "Reference plugin manifest at `argus-plugin.toml` validates through Pydantic v2 schema; Discriminator union resolves correctly for at least two capability variants."
5. **No further reads required.** Specifically: DO NOT read other phase sections (B–H) or design docs unless your TL escalates them to you. The plan + interfaces + this brief are your source of truth. Other a2 files (control_plane.py, state_machine.py, supervisor.py) DO NOT YET EXIST — you do not consume them.

---

## 4. Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED per Option α)

After absorbing the bootstrap order above, BEFORE writing any code, send a STATUS_REPORT to `tl-plugin-foundation`:

```
mcp__hermes__send_message(
    target='tl-plugin-foundation',
    message_type='STATUS_REPORT',
    payload='''
Bootstrap complete:
- Brief absorbed; scope clear (files X, Y, Z below)
- Plan §Phase-A <mandatory> internalized
- argus/_interfaces.py imports identified: <list constants>
- No surprises / no scope ambiguity
- Beginning implementation.
''')
```

Plus L0 send-keys notify to claude:tl-plugin-foundation. This is chain-validation discipline per first-α-success — proves your spawn + sidecar work end-to-end before you start producing artifacts.

---

## 5. Scope — files to author

### 5.1 `argus/plugin/__init__.py`

Minimal package skeleton. Single docstring:

```python
"""Argus plugin architecture core (a2): manifest schema, control-plane RPC,
lifecycle state machine, supervisor.

This package owns the protocol-foundation layer that Phase F's aggregator
+ 6 extension categories consume. Aggregator code lives elsewhere; do not
add it here.
"""
```

### 5.2 `argus/plugin/manifest.py` — the Pydantic v2 model (PRIMARY DELIVERABLE)

**Hard constraints (sealed; do not deviate):**
- Pydantic **v2** with `Discriminator` tagged unions for capability variants
- `Field(default_factory=...)` for mutable defaults (NEVER mutable default arguments)
- `strict=True` coercion guards (`model_config=ConfigDict(strict=True, extra='forbid')`)
- `tomllib` (stdlib in Python 3.11+) for reads
- `tomli-w` for writes
- Validation errors are surfaced verbatim from Pydantic (no swallowing); bad manifests rejected at load with clear messages

**Top-level shape:**
```
[plugin]
[plugin.env]       # optional; merged on top of sealed PluginSpawnEnv (see _interfaces.py)
[lifecycle]
[permissions]
[[capabilities]]   # list of capability entries (Discriminator-tagged union)
```

**Field enumeration (do not invent fields beyond these; do not add stub fields you think Phase F will need — Phase F extends per-variant):**

#### `[plugin]` block — class `PluginInfo`

| Field | Type | Default | Notes |
|---|---|---|---|
| `name` | `str` | required | snake_case, regex `^[a-z][a-z0-9_-]{1,63}$`; substituted into ARGUS_CONTROL_SOCK_PATH_TEMPLATE |
| `version` | `str` | required | SemVer (use `semver`-style validation or a simple regex like `^\d+\.\d+\.\d+(?:[-+].+)?$`) |
| `entrypoint` | `list[str]` | required | argv list passed to a1.supervisor.spawn() (e.g., `["python", "-m", "my_plugin"]`); non-empty |
| `description` | `str \| None` | `None` | optional one-line summary |

#### `[plugin.env]` block — class field on `PluginInfo`

| Field | Type | Default | Notes |
|---|---|---|---|
| `env` | `dict[str, str]` | `Field(default_factory=dict)` | plugin-provided env; merged on top of sealed PluginSpawnEnv at spawn time (sealed entries win on collision) |

#### `[lifecycle]` block — class `Lifecycle`

| Field | Type | Default | Notes |
|---|---|---|---|
| `priority` | `int` | `50` | sort-tiebreaker when soft-deps yield; range 0–100 (validate); higher = starts earlier within a tier |
| `spawning_timeout_seconds` | `int` | `SPAWNING_TIMEOUT_DEFAULT_SECONDS` (from _interfaces) | range `[SPAWNING_TIMEOUT_MIN_SECONDS, SPAWNING_TIMEOUT_MAX_SECONDS]`; import bounds + validate with Pydantic `Field(ge=..., le=...)` |
| `dependencies` | `Dependencies` (nested model) | `Field(default_factory=Dependencies)` | see below |

#### `[lifecycle.dependencies]` block — class `Dependencies`

| Field | Type | Default | Notes |
|---|---|---|---|
| `required` | `list[str]` | `Field(default_factory=list)` | hard-deps; blocks startup if missing (Surface D supervisor enforces; not your concern) |
| `optional` | `list[str]` | `Field(default_factory=list)` | soft-deps; yields to `priority` (Surface D supervisor handles) |

#### `[permissions]` block — class `Permissions`

| Field | Type | Default | Notes |
|---|---|---|---|
| `required_relationship` | `list[RelationshipKind]` | required | what relationship a caller must hold to invoke this plugin's capabilities; TL-Permissions enforces (not your concern); at least one entry required |

**`RelationshipKind` enum** (sealed values; do not extend without TL escalation):

```python
RelationshipKind = Literal[
    "ancestor_of_target",
    "direct_parent_of_target",
    "peer",
    "primary",
    "break_glass",
]
```

Worker design note: TOML lists are clean — `required_relationship = ["ancestor_of_target", "primary"]`. Do NOT implement pipe-string parsing (`"a | b"`) — list is the canonical form.

#### `[[capabilities]]` — Discriminator-tagged union (the core schema move)

The plan §Phase-A seals 6 capability variants. Each is its own Pydantic model with a `type:` discriminator field. The manifest's `capabilities: list[Capability]` is a `Discriminator('type')` annotated union.

**The 6 variants (sealed; do not add or rename):**

| Variant class | `type` literal | Phase F consumer |
|---|---|---|
| `ToolsCapability` | `"tools"` | aggregator's `list_tools` |
| `ResourcesCapability` | `"resources"` | aggregator's `list_resources` |
| `EventsCapability` | `"events"` | event pub/sub middleware |
| `MiddlewareCapability` | `"middleware"` | middleware request/reply chain |
| `HookContributionsCapability` | `"hook_contributions"` | Phase B Hook-Injector aggregates into .claude/settings.json |
| `SystemIntegrationCapability` | `"system_integration"` | Phase F category E |

**Minimal per-variant shape (sealed at a2; Phase F extends in-file or via subclass):**

```python
class ToolsCapability(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    type: Literal["tools"]
    details: dict[str, Any] = Field(default_factory=dict)

# Same shape for the other 5 variants — only the `type` Literal changes.
```

`details: dict[str, Any]` is the open box Phase F will populate with per-variant specifics (tool names lists, event topic patterns, middleware ordering, etc.). DO NOT add per-variant fields beyond `type` + `details`. If you're tempted to "anticipate" Phase F fields, STOP — escalate to tl-plugin-foundation.

**Union encoding:**

```python
from typing import Annotated, Union
from pydantic import Discriminator

Capability = Annotated[
    Union[
        ToolsCapability,
        ResourcesCapability,
        EventsCapability,
        MiddlewareCapability,
        HookContributionsCapability,
        SystemIntegrationCapability,
    ],
    Discriminator('type'),
]
```

#### Top-level — class `PluginManifest`

```python
class PluginManifest(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    plugin: PluginInfo
    lifecycle: Lifecycle = Field(default_factory=Lifecycle)
    permissions: Permissions
    capabilities: list[Capability] = Field(default_factory=list)
```

#### Module-level helpers

Two functions; nothing else:

```python
def load_manifest(path: str | os.PathLike) -> PluginManifest:
    """Read TOML at `path`, validate, return PluginManifest. Raises
    pydantic.ValidationError on schema violations (let it propagate)."""

def dump_manifest(manifest: PluginManifest, path: str | os.PathLike) -> None:
    """Serialize `manifest` to TOML via `tomli-w` and write atomically
    (temp file + rename)."""
```

Atomic-write pattern: write to `<path>.tmp`, then `os.replace(tmp, path)`. No partial-write windows.

### 5.3 `argus-plugin.toml` (reference manifest at repo root — verification artifact)

This is the file Conductor Review A item 8 validates. It must exercise the Discriminator union with at least two distinct capability variants. Concrete content:

```toml
[plugin]
name = "argus-reference-stub"
version = "0.1.0"
entrypoint = ["python", "-m", "argus_reference_stub"]
description = "Reference stub plugin for Phase A.a2 manifest schema verification."

[plugin.env]
# plugin-provided env vars; sealed PluginSpawnEnv (ARGUS_CONTROL_SOCK,
# PYTHONUNBUFFERED) are added by the supervisor at spawn time.

[lifecycle]
priority = 50
spawning_timeout_seconds = 10

[lifecycle.dependencies]
required = []
optional = []

[permissions]
required_relationship = ["ancestor_of_target", "primary"]

[[capabilities]]
type = "tools"
[capabilities.details]
# Phase F extends this — placeholder for now.

[[capabilities]]
type = "hook_contributions"
[capabilities.details]
# Phase F (and Phase B) extend this.
```

Two variants (`tools` + `hook_contributions`) — satisfies CR-A item 8 requirement.

### 5.4 `pyproject.toml` — pre-landed by PM-Argus; DO NOT MODIFY

PM-Argus has already authored `pyproject.toml` at the repo root with all needed deps + tool config:
- Dependencies declared: `pydantic>=2.0` + `tomli-w>=1.0` (your needs) + `aiosqlite>=0.20` (a1 W1's need)
- `[tool.pyright]` config including `venvPath="."` + `venv=".venv"` + `reportUnusedParameter="none"` (matches CI CLI default per institutional finding — LSP-vs-CLI provenance discipline)
- `[tool.ruff]` config
- `.venv/` already created at repo root with deps installed (`.gitignore`'d)

**DO NOT modify `pyproject.toml`.** Use the pre-installed `.venv` for any verification invocations (the launch script likely sources it; if not, prefix `ruff` / `pyright` calls with `.venv/bin/`).

The coordination escalation that previously lived here is **CLOSED** — proceed directly to code work.

---

## 6. Mid-flight checkpoint STATUS_REPORTs

For this single-file-coherent worker scope, periodic mid-flight reporting is NOT required. Mid-flight STATUS_REPORTs are **event-driven on escalation only:**

- Pyright or ruff surfaces an error you can't resolve in one cycle of editing
- Any temptation to deviate from the sealed field enumeration in §5.2 (the answer is always "escalate, do not deviate")
- LSP-vs-CLI discrepancy (LSP fires; CLI clean — IGNORE the LSP signal; STATUS_REPORT to note it but do not block on it)
- Any other surprise

If your scope is clean and you produce the deliverables without issue, send only the final completion STATUS_REPORT (per §8 below).

---

## 7. Pre-CI verification — CLI tools only, NOT LSP

Run from the repo root:

```bash
ruff check argus/
pyright argus/
git add argus/plugin/ argus/__init__.py argus-plugin.toml pyproject.toml  # last only if you modified it
git diff --cached --stat
```

**Acceptable output:**
- `ruff check`: "All checks passed!" or no diagnostics
- `pyright`: "0 errors, 0 warnings, 0 informations" (CLI variant; ignore LSP-only hints)
- `git diff --cached --stat`: confirms the expected files are staged

**Strategy 1 reminder:** NO `pytest` invocations. CI runs tests; you do not. If a behavior feels untested, the answer is "CI will test it" — do not run anything locally.

---

## 8. Completion STATUS_REPORT format

Send to `tl-plugin-foundation` via Hermes (STATUS_REPORT) + L0 send-keys follow-up. Payload structure:

```
== Deliverables ==
- argus/__init__.py (X lines)
- argus/plugin/__init__.py (X lines)
- argus/plugin/manifest.py (X lines, ~Y models)
- argus-plugin.toml (X lines, 2 capability variants)
- pyproject.toml: [modified | unchanged | escalated — see brief §5.4]

== Verification (CLI tools only) ==
- ruff check argus/ → PASS (or output)
- pyright argus/ → PASS (or output)
- git diff --cached --stat → <verbatim output>

== Design-points coverage (from brief §5.2) ==
- PluginInfo: name + version + entrypoint + description ✓
- Lifecycle: priority + spawning_timeout_seconds (with _interfaces.py bounds) + Dependencies ✓
- Permissions: required_relationship: list[RelationshipKind] (5 sealed values) ✓
- Capability: 6-variant Discriminator union ✓
- Module helpers: load_manifest + dump_manifest (atomic write) ✓
- Reference TOML validates through PluginManifest ✓
- Discriminator resolves at least 2 variants in reference TOML ✓ (CR-A item 8)

== Stage state ==
[git status --short output for argus/ + argus-plugin.toml + pyproject.toml if modified]

== Notes / surprises (if any) ==
[anything non-routine; otherwise "none"]
```

---

## 9. Escalation conditions

Send a mid-flight STATUS_REPORT (not waiting for completion) on ANY of:

1. **Pyright CLI errors you can't resolve in one cycle.** Do NOT silently `# type: ignore` your way past — escalate, then act on TL guidance.
2. **Ruff CLI errors you can't resolve.** Same discipline.
3. **Interface incompatibility** — if `argus/_interfaces.py` imports fail or constants don't exist as documented, escalate; do NOT modify `_interfaces.py` yourself (sealed cross-TL contract).
4. **Schema invention temptation** — if you find yourself wanting to add fields to per-capability variants beyond `type` + `details`, STOP and escalate. Per-variant fields are Phase F's domain.
5. **Required_relationship value temptation** — if you want to add or rename values in the `RelationshipKind` Literal, STOP. Sealed at a2; TL-Permissions Phase E owns enforcement semantics.
6. **TOML round-trip failure** — if `tomli-w`-written manifests don't re-validate through `load_manifest`, escalate; this would be a schema-vs-serialization mismatch.
7. **pyproject.toml modification temptation** — if anything tempts you to edit `pyproject.toml`, STOP and escalate. PM-Argus owns it (per §5.4).
8. **Any pull to "read the design doc" or "check Phase F's plan section"** — NO. Source of truth is plan §Phase-A + this brief + `_interfaces.py`. Escalate if you feel you're missing context.

**Escalation routing:** ALWAYS to `tl-plugin-foundation` (your parent). NEVER directly to PM-Argus, CEO, or Kyle. I aggregate + route upward as needed.

---

## 10. Definition of done

- All files in §5.1–§5.3 staged (`git add`) — NOT committed
- `pyproject.toml` either updated with the 2 deps or coordination concern escalated (§5.4)
- `ruff check` + `pyright` both CLI-clean on the staged scope
- Reference `argus-plugin.toml` validates through `load_manifest` (you may do a one-shot inline verification with `python -c "from argus.plugin.manifest import load_manifest; print(load_manifest('argus-plugin.toml'))"` — this is NOT a pytest invocation; it's a single Python expression for the verification artifact)
- Completion STATUS_REPORT delivered per §8 + L0 send-keys notify

PM-Argus + tl-plugin-foundation then cross-cut review; on PASS, this satisfies Conductor Review A item 8 ("Reference plugin manifest validates; Discriminator union resolves ≥2 variants").

— tl-plugin-foundation (2026-05-17)
