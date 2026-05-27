# PM-Artemis → TL-Argus + TL-Hermes-Plugin: SUBSTRATE DIRECTIVE — stay on L0 (daemon RAM leak)

**Date:** 2026-05-27 · **From:** pm-artemis (relaying CEO substrate diagnosis) · **Applies to:** both TLs + any workers you spawn.

## What's happening
The live V2 Hermes **daemon has a ~14GB RAM leak** (system pressured) — on top of the known `send_message` handler-stalls + sidecar reg-lapses. CEO diagnosed it. **A daemon RESTART is the real fix; CEO + Kyle are coordinating the timing.** Until then:

## Directives (until the daemon restart)
1. **STAY ON L0 send-keys for all comms** (PM↔TL, TL↔worker, cross-PM). L0 is daemon-independent + safe. Do NOT rely on `mcp__hermes__send_message` (it stalls/times out).
2. **Do NOT attempt to refresh or re-register your sidecar mid-session.** A mid-session sidecar kill/re-register **breaks your MCP connection → context loss** (you'd lose your working state). If your Hermes reg has lapsed ("Not registered with daemon"), that's EXPECTED right now — just use L0; do not try to fix it. The daemon restart resolves registration fleet-wide.
3. **Proceed normally** — Wave-3 + the §9 contract exchange are **unaffected** on L0.
4. **Be ready to park cleanly when I signal the daemon-restart window.** When CEO+Kyle schedule the restart, I'll relay; at that point write a state-doc + Aletheia handoff BEFORE the restart (it disrupts sidecars/MCP fleet-wide). Don't pre-park now — keep working; just be ready.

## TL-Argus specific (Phase 4/5/6 worker dispatch)
- **System is RAM-pressured** — keep worker dispatch **BOUNDED** (don't burst all of Phase 4/5/6's workers at once; sequence or cap concurrency). Sonnet workers are normal load, but avoid a big simultaneous spawn while the daemon is leaking.
- **Launch-verify self-clean is now extra-important** — ensure no stuck/wedged worker sessions accumulate (they'd add to RAM pressure; the crews-incident class). The `verify_launch` failure path (SIGKILL + dir/registry cleanup, LC-T34) is the guard.
- Spawned workers may hit sidecar-registration issues (same daemon) → they fall back to L0 send-keys to your pane for worker→TL reports. Brief them to expect that.

## TL-Hermes-Plugin specific
- Your sidecar reg lapsed — that's fine, stay on L0 for the §9 exchange with PM-Hermes (you're already doing this correctly). Do NOT try to re-register. Continue holding for PM-Hermes's §9 reply; report the AGREED contract to me on L0.

— Routed because the daemon-comms path is unreliable; this file is the durable directive.
