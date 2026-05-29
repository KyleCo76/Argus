# Artemis

> Artemis — tmux + Claude Code session orchestrator + first-class plugin platform.

## What it is

Artemis is the umbrella platform: a generic, heavily-extensible plugin host that
orchestrates tmux + Claude Code sessions. At its center is **Artemis-core**, a
deliberately integration-blind pipeline executor and event bus — it routes calls,
fires events, runs the instructions plugins hand back, and returns. Around it sit
three first-class pieces: **Argus** (the monitoring core), **Plugins** (external
extensions, framed as Castorian Hounds), and the standalone **Hermes** message
server, which Artemis touches only through its dedicated plugin.

The data flow reads as a classical hunt: system operations → **Argus** (the
hundred-eyed watcher, generating telemetry) → **Artemis-core** (the orchestrator
digesting the stream and applying rules) → **Plugins** (specialized hounds
dispatched on hunting missions) → system mutations. Argus spots the anomaly.
Artemis hears the alarm. She unleashes the specific hound designed to track down,
intercept, and correct that exact system behavior.

The project began as **Argus**, a pure monitoring tool, and grew into **Artemis**
when a `-p` / extra-usage cost model forced a `-p`-free active-orchestration layer —
a pivot, not a replacement (Argus lives on as the monitoring core).

## Architecture

Operations → **Argus** → **Artemis-core** → **Plugins** → system mutations.

### Artemis-core

The umbrella platform and orchestrator. It is intentionally "dumb" about any
specific integration: it resolves friendly names, exposes the plugin tool ABI,
enforces the cross-plugin permission model, runs the shared event bus and
pipeline, maintains the session registry, and owns the security primitives —
claim-session, break-glass auth, the row-hash audit chain, HMAC `CallerContext`,
the Pydantic plugin manifest, and the `artemis-ctl` CLI. It routes calls, fires
events, executes returned instructions, and returns. It does not know what those
instructions mean.

### Argus (monitoring core)

The monitoring / observation domain — a set of *internal* Artemis-core functions,
not a separate system. Argus is the all-seeing watcher: it produces observational
telemetry without mutating state. It absorbs the former Sentinel roles and maps to
the session-state MCP resource, the budget statusline, and the bash-call audit
trail. All the watching.

### Plugins — the Castorian Hounds

*External* extensions that teach Artemis new tools, behaviors, and events. A plugin
subscribes to the event bus in one of two modes:

- **Listener** — side-effect, fire-and-forget.
- **Transformer** — in-path; returns structured instructions that Artemis
  aggregates and executes.

Hounds are dispatched on-demand when an event matches a subscription ("scent") —
they are not background daemons. The first reference plugin is **ctx-monitor**, a
per-session 5h / 7d context/budget alert listener migrated from the old
`ctx-monitor.sh`.

### Hermes + the Hermes-plugin seam

**Hermes** is a separate, standalone, minimal MCP message server owned by another
team (PM-Hermes / CEO) — not this plugin team. It is transport-only: ZMQ plumbing,
the QUEUED → ROUTED → DELIVERED message ladder, ACK semantics, session-binding, and
`--channels`. No smarts. Artemis integrates it *only* through the **Hermes-plugin**
(one Castorian Hound), which adds routing, registration, and scheduled/delayed
messages on top of Hermes transport. Litmus test: "Artemis + Hermes but no plugin ≈
Hermes solo."

## Naming conventions

- **Artemis** is the umbrella / project name. **Argus** is the monitoring core (and
  only ever that). **Plugins** are the Castorian Hounds.
- Session-facing **tools** take the `artemis_*` prefix (action / intervention); MCP
  **resources** take the `*_argus` suffix (observation / reports). The split is by
  surface *kind*, not semantic effect — a query-only tool is still `artemis_`.
  Examples: tools `artemis_bash`, `artemis_relaunch`; resources `session_state_argus`,
  `team_membership_argus`.
- Event-bus namespaces: `artemis.*` (core / native), `argus.*` (monitoring / health /
  state), `<plugin>.*` (plugin domain).
- Config root `~/.artemis/`; CLI `artemis-ctl`.
- Preserved external names: `mcp__hermes__*` tool names are **not** renamed.

## Status

V3 build — development / pre-release (pyproject version `0.1.0.dev0`, branch
`v3-build`). This README is a **stub**: it fixes the project naming and lays out the
architecture skeleton. Full README authorship is deferred to Kyle (or a later
session); the checklist below records what that pass must still cover.

## Further reading / Design references

- **`Artemis-Naming-Context.md`** — framing + mythology (the authority for the
  naming rules above).
- **`Plugin-Architecture-Philosophy.md`** — plugin-author guidance (how to build a
  Castorian Hound).
- `2026-05-27-artemis-core-architecture-design.md` — core architecture design.
- `2026-05-25-argus-v3-design.md` — V3 design.

The two foundational docs currently live at
`/home/claude/Projects/ideas/kyle/argus-v3/`; they should be copied into the repo's
`docs/` at rename time.

## What this README must still cover (§13.7 done-criteria checklist)

The full README pass lands once the rename is complete. These are the rename
done-criteria the stub records:

- [ ] repo named `artemis`
- [ ] Python package `artemis` (with `argus` as the monitoring-core sub-package)
- [ ] CLI `artemis-ctl`
- [ ] config root `~/.artemis/` (all sub-paths migrated)
- [ ] ALL session-facing tools use the `artemis_*` prefix
- [ ] ALL MCP resources use the `*_argus` suffix
- [ ] ALL monitoring-core events use the `argus.*` prefix
- [ ] `Argus` in prose ONLY as the monitoring core
- [ ] `Artemis` as the umbrella name throughout README/docs
- [ ] README references `Artemis-Naming-Context.md` + `Plugin-Architecture-Philosophy.md`
- [ ] `rename-pending.md` log empty
