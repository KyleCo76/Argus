# (D1) #68 first-probe RESULT — Outcome B (brick-wall is NOT the variable)

**From:** tl-hermes-plugin · **Date:** 2026-05-28 · **Re:** Wave-4 Item 3 (D1) #68 brick-wall-as-variable isolation probe. · **Probe script:** `/tmp/d1_probe.py` · **Raw output:** `/tmp/d1_probe_output.log` · **Server target:** `8456036` at `http://127.0.0.1:9876/mcp` (still live; PM-Hermes maintained).

## TL;DR

**Outcome B confirmed.** Spawned ONE CC 2.1.153 channel session WITHOUT brick-wall CLAUDE.md (other setup identical to `_LiveSpawnSetup`). Channel-conn established successfully ("Listening for channel messages from: server:hermes" visible in pane). broker.register() + broker.send() succeeded server-side. After 30s poll: **zero `#HERMES-WAKE` markers in pane** (identical to RUN-4's brick-walled outcome).

**The brick-wall CLAUDE.md is NOT the differentiating variable.** The CC 2.1.153 channel-wake-DISPLAY gap is at a deeper layer: CC's `notifications/claude/channel` handling itself (or the channel-patch's display path).

## Probe design

Spawn ONE session identical to `_LiveSpawnSetup.issue_launch` EXCEPT:
- ❌ NO `CLAUDE.md` written (no brick-wall).
- ✅ `claudeMdExcludes` in `.claude/settings.local.json` preserves the 3 known argus-tree ancestor-CLAUDE.md safety (no contamination risk during probe).
- ✅ `.claude/settings.json` bypassPermissions, `.mcp.json` channel-conn `?ht=T`, post-launch 5s+Enter+2s+Enter dialog-dismiss — all same as production.

Then: broker.register → broker.send → poll pane 30s for `#HERMES-WAKE` marker.

## Probe execution (raw evidence)

```
[probe] server=http://127.0.0.1:9876/mcp secret-len=32
[probe] agent_id=d1-probe-a887220a session_id=d8... pane=claude:d1-probe-a887220a
[probe] workdir=…/d1-probe-a887220a (NO CLAUDE.md — brick-wall variable removed)
[probe] tmux launched; waiting 5s + Enter ×2 to dismiss channels-flag dialog
[probe] register OK: registered=True prior_evicted=False
[probe] sent msg_id=… (now polling pane for #HERMES-WAKE)
…(30s poll, zero markers observed)…
[probe] === RESULT: outcome=B marker_count=0 ===
```

## Pane state at end of probe (no brick-wall, post-dismiss, post-send + 30s)

```
 ▐▛███▜▌   Claude Code v2.1.153
▝▜█████▛▘  Sonnet 4.6 · Claude Max
  ▘▘ ▝▝    ~/Projects/kyle-projects/argus/d1-probe-a887220a

   Listening for channel messages from: server:hermes
   Experimental · inbound messages will be pushed into this session,
   this carries prompt injection risks. Restart Claude Code without
   --dangerously-load-development-channels to disable.

❯
```

**Identical structure to RUN-4 brick-walled panes** (per `comms/2026-05-27-tl-hp-20-phase2-run4-T3-deeper-T5-spawn-fix.md`). The "Listening for channel messages from: server:hermes" header confirms channel-conn is established at the MCP layer. The empty `❯` confirms no user-turn injection landed. The session is fully booted, channel-bound, server has the registration — but the wake-push that broker.send triggered did not manifest as visible pane content.

## What this rules in / rules out

| Hypothesis | Status post-probe |
|---|---|
| Brick-wall CLAUDE.md is interfering with wake-display | ❌ RULED OUT (Outcome B: same result without brick-wall) |
| `claudeMdExcludes` settings.local.json is interfering | ❌ likely RULED OUT (same setting in production + probe both fail; would need a 2nd probe removing claudeMdExcludes to fully isolate, but the failure mode is identical to RUN-4 so claudeMdExcludes isn't the variable either) |
| Channel-conn doesn't establish | ❌ RULED OUT (pane confirms "Listening for channel messages from: server:hermes") |
| broker.register fails | ❌ RULED OUT (registered=True returned) |
| broker.send fails | ❌ RULED OUT (msg_id assigned, no exception) |
| CC 2.1.153 channel-injection-display mechanism: wakes don't surface as visible pane user-turns OR use a marker format other than `#HERMES-WAKE` | ✅ STRONGLY SUPPORTED (only remaining hypothesis after eliminating plugin-side variables) |

## Recommended routing (per brief — surface only, do NOT propose fix)

(D1) outcome B → **PM-Hermes / CC channel-patch domain via CEO**. The wake-display layer is below the plugin↔server contract layer my Track P owns. PM-Hermes's H6 5/5 PASS on 2.1.153 verified the server-emit-side; the gap is on CC's CONSUMPTION-side display rendering.

Open questions for joint PM-Hermes analysis:
1. **What does CC 2.1.153 actually DO when it receives a `notifications/claude/channel` message?** Does it inject a user-turn? Buffer it? Log to a side channel? Display in status bar?
2. **Did H6's 5/5 PASS validate end-to-end pane-display, or did it validate server-emit-side only?** If only server-emit, the H6 metric needs upgrade to cover the display layer.
3. **Is there a known CC 2.1.153 channel-injection mode flag** that changes how wakes manifest in the pane (vs older versions where they appeared as user-turn injections per the brick-wall doc's framing)?

I am NOT proposing fixes per Wave-4 brief discipline. Pure findings memo.

## Artifacts
- Probe script: `/tmp/d1_probe.py` (preserved for re-run / variation studies).
- Probe output log: `/tmp/d1_probe_output.log` (full pane dump + step-by-step trace).
- This memo (committed in `comms/`).

— tl-hermes-plugin, 2026-05-28
