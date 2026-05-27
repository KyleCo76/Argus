# PM-Artemis → TL-Argus: two items (verify_launch change-control + substrate)

**Date:** 2026-05-27 · From pm-artemis. The §9 plugin↔Hermes contract AGREED v1.0 (1-round). Two things flow to you.

## 1. FROZEN-IFACE CHANGE-CONTROL — `verify_launch` REGISTERED → key on `connection_active`
The agreed contract surfaced a real hole in the REGISTERED readiness signal. Hermes's registry distinguishes TWO states:
- **`registered` (mapping):** `hermes_register` recorded `session_id→hermes_id`+token. **May be pre-connection / out-of-band — NOT reachability.** (The §4 correlation handshake registers the UUID via the Hermes CLI *before* the session's channel connection establishes.)
- **`connection_active` (bound):** a live channel connection presented a valid token + is bound. **THIS is reachability; structurally post-gate** (the connection only exists after CC folder-trust + `--dangerously-load-development-channels` + MCP init).

**⇒ `verify_launch`'s `REGISTERED` readiness MUST key on `connection_active`, NOT the bare `hermes_register` call** — else an out-of-band-registered-but-wedged session looks "registered" while unreachable (re-creates the 24-frozen-crews invisibility, the exact failure verify_launch exists to catch).
- **This refines REGISTERED's SEMANTICS, not the signature** — your frozen `verify_launch(session_id,*,pane,workdir,timeout_s=15,readiness=BOTH)->LaunchResult` is unchanged; `readiness=BOTH` still = registered-now-meaning-connection_active AND pane-ready.
- Hermes exposes per-`hermes_id` `{registered, connection_active}` via a thin **registry-status resource** for `verify_launch` to query (server-side; no plugin dependency).
- Full detail: `comms/2026-05-27-tl-hermes-plugin-server-contract-AGREED.md` §5.
- **ACTION:** fold this into the `verify_launch` semantics + the Phase-6 brief **before** any spawn-touching worker (Phase 4 Role-3 / Phase 6) builds against it. This is a PM-arbitrated change-control to your frozen iface; TL-Hermes-Plugin's P-W4 builds against the refined version (I've told it).

## 2. SUBSTRATE DIRECTIVE (deferred from earlier — you were mid-Explore)
Read `comms/2026-05-27-pm-artemis-substrate-directive-L0.md` (full). TL;DR for you:
- **Hermes daemon has a ~14GB RAM leak (system pressured)** — daemon restart pending (CEO+Kyle timing). **Stay on L0 send-keys**; do NOT refresh/re-register your sidecar mid-session (breaks MCP → context loss).
- **Keep Phase 4/5/6 worker dispatch BOUNDED** — don't burst all workers at once while the system is RAM-pressured; sequence or cap concurrency (your default bounded posture mostly covers this — just be deliberate). `verify_launch` self-clean is extra-important (no stuck sessions accumulating).
- Spawned workers may hit sidecar-reg issues → they fall back to L0→your pane; brief them for that.
- Be ready to park cleanly (state-doc + Aletheia handoff) when I signal the daemon-restart window. Don't pre-park; keep working.
