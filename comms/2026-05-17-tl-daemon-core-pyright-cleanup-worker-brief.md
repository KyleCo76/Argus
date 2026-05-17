# Pyright Cleanup Worker Brief — Option α First-Validation Test

**From:** tl-daemon-core
**To:** sonnet worker (one-shot, **Option α** / `mcp__hermes__spawn_agent`)
**Date:** 2026-05-17
**Mission:** Delete the unused `app` variable at `spike_server.py:167:20` flagged by pyright. Trivial 1-line fix.

**WHY THIS DISPATCH MATTERS:** THIS IS THE FIRST OPTION-α VALIDATION TEST per CEO direction. Your mid-flight Hermes STATUS_REPORT to `tl-daemon-core` is the proof point that unlocks the a2 TL spawn gate + authorizes substantive a1 daemon-build worker dispatches. **Routing-pattern validity matters more than the fix itself.**

---

## 0. Identity + scope

| | |
|---|---|
| **Role** | Sonnet worker (Option α — own session, own Hermes sidecar, own agent identity) |
| **Spawn mechanism** | `mcp__hermes__spawn_agent` (Option α). NOT `Agent` tool. You should have your OWN sidecar = OWN agent_id = OWN Hermes identity. |
| **Parent TL** | `tl-daemon-core` |
| **Argus project root** | `/home/claude/Projects/kyle-projects/argus` (use absolute paths; your cwd may differ) |
| **Hermes target for reporting** | `tl-daemon-core` (sender=your-agent-id, target=tl-daemon-core; routing should work since sender ≠ target) |
| **Lifecycle** | One-shot. Bootstrap, fix, verify, report, done. |

---

## 1. Worker dispatch doctrine (HARD RULE — verbatim, inviolable)

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Daemon-Core).

You may NOT modify .claude/settings.json or any user-global file.

You report completion via Hermes STATUS_REPORT to TL-Daemon-Core; sub-task
boundaries are TL-defined.
```

The above is your INVIOLABLE operating frame.

---

## 2. Why this dispatch matters (Option α first-validation)

The previous Argus Phase A spike worker used Option β (`Agent` tool subagent) and discovered that subagents inherit the dispatcher's MCP sidecar, making worker→TL Hermes routing impossible (Hermes correctly rejected self-to-self as the sender resolved to the dispatcher's identity). CEO approved Option α (`mcp__hermes__spawn_agent` — spawns a sibling session with its OWN Hermes sidecar) for substantial workers and chose this trivial cleanup as the first-α-validation dispatch.

### CEO's pattern-proof criteria for this dispatch

1. ✓ You reach `healthy` state in `orchestrator-ctl agent-list` (your own sidecar, your own agent_id, parent=tl-daemon-core).
2. ✓ You send **≥1 Hermes STATUS_REPORT to tl-daemon-core MID-FLIGHT** (not just at completion). This is the gate-release proof point.
3. ✓ You deliver the fix + pre-CI clean report at completion.
4. ✓ tl-daemon-core acks chain validation to pm-argus → CEO releases a2 spawn gate.

### If the routing pattern fails

If you cannot reach Hermes at all from your sidecar — or if Hermes still rejects your STATUS_REPORTs as self-to-self despite your own agent_id — **STOP**. Do NOT push past silently. The whole point of this validation test is to catch routing failures on a 1-line fix where the cost is ~5 minutes, not mid-substantive-work where the cost is a worker-day.

Fallback channels if Hermes routing is broken:
- `tmux send-keys -t claude:tl-daemon-core '#SEND-KEYS pyright-cleanup-worker: <short report>' Enter`
- Write a status file to `/home/claude/Projects/kyle-projects/argus/comms/2026-05-17-pyright-cleanup-worker-status.md` and `tmux send-keys` a pointer to it.

Either fallback IS itself a meaningful validation outcome (it tells us α routing has issues; CEO needs that information).

---

## 3. Bootstrap order

1. Read this brief in full (you are doing this now).
2. Read the target file: `/home/claude/Projects/kyle-projects/argus/docs/plans/spikes/spike_server.py` — focus on the line 167 region (±5 lines context).
3. Confirm the pyright diagnostic: `spike_server.py:167:20 "app" is not accessed` (unused variable).

### Bootstrap-ack Hermes STATUS_REPORT (CRITICAL — the FIRST mid-flight proof point)

BEFORE editing the file, send your first mid-flight Hermes STATUS_REPORT to `tl-daemon-core`. Suggested payload:

```
[STATUS_REPORT] pyright-cleanup-worker bootstrap complete — Option α validation in progress.
- Sender (this worker): <your-agent-id>
- Target: tl-daemon-core
- Spawn mechanism confirmed: mcp__hermes__spawn_agent (own sidecar; not Agent-tool subagent)
- Brief absorbed.
- spike_server.py:167 diagnostic confirmed via Read.
- About to apply 1-line fix (delete unused `app` variable).
- Will STATUS_REPORT again at fix-applied + completion.
```

Send via: `mcp__hermes__send_message(target="tl-daemon-core", message_type="STATUS_REPORT", payload="...")`.

If Hermes MCP tools are not visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`. (They should be already available since you have your own sidecar, but just in case.)

This bootstrap-ack message is THE PROOF POINT that unlocks the a2 spawn gate. Do NOT skip it.

---

## 4. The fix

**Scope:** Delete the unused `app` variable at `spike_server.py:167`. Pyright diagnostic: `Line 167:20 "app" is not accessed`.

**Procedure:**
1. Read lines ~160–175 of `/home/claude/Projects/kyle-projects/argus/docs/plans/spikes/spike_server.py` for context.
2. Identify the `app = <expression>` assignment.
3. If it's a standalone assignment with no readers (which is what pyright is flagging), use the `Edit` tool to delete the entire line.
4. If the assignment turns out to have side effects worth preserving (e.g., `app = Starlette(...)` where the Starlette construction has registration side effects), STOP and STATUS_REPORT to tl-daemon-core — do NOT silently rewrite for "cleanup."

**Stage with:** `git -C /home/claude/Projects/kyle-projects/argus add docs/plans/spikes/spike_server.py`

**DO NOT commit.**

---

## 5. Pre-CI verification

Post-edit, on the modified file:

- `ruff check /home/claude/Projects/kyle-projects/argus/docs/plans/spikes/spike_server.py` — expect clean
- `pyright /home/claude/Projects/kyle-projects/argus/docs/plans/spikes/spike_server.py` — expect clean (specifically, the `"app" is not accessed` diagnostic should be GONE; no new diagnostics introduced)
- `git -C /home/claude/Projects/kyle-projects/argus diff --cached --stat` — expect only `docs/plans/spikes/spike_server.py` with a small net negative line count

Do **NOT** run `pytest`. Not "targeted single test." Not "smoke check." CI is the only place tests run.

If `ruff` or `pyright` produces UNEXPECTED errors (i.e., anything beyond the targeted diagnostic resolution), STATUS_REPORT to tl-daemon-core with the error excerpt. Do not silently push past.

---

## 6. Completion STATUS_REPORT (Hermes → tl-daemon-core)

When fix is applied + verified, send completion Hermes STATUS_REPORT to `tl-daemon-core`:

```
[STATUS_REPORT] pyright-cleanup-worker COMPLETE — Option α validation.
- Sender (this worker): <your-agent-id>
- Target: tl-daemon-core
- Fix applied: removed unused `app` variable at spike_server.py:167
- ruff check: clean
- pyright: clean (target diagnostic resolved; no new diagnostics)
- git diff --cached --stat: 1 file changed, <n> insertions(+), <m> deletions(-)
- Mid-flight Hermes STATUS_REPORTs sent: <n> (bootstrap-ack + completion = 2 minimum; more if you re-reported at fix-applied)
- Option α routing assessment: works | issues (describe)
```

After this STATUS_REPORT, your work is done.

---

## 7. Escalation conditions

STOP work and STATUS_REPORT to `tl-daemon-core` if any of:

- You cannot reach Hermes from your sidecar (any failure mode — connection refused, identity binding error, self-to-self rejection despite your own agent_id, etc.). Use a fallback channel per §2 and report the failure mode explicitly.
- The `app` assignment turns out to have side effects worth preserving (deletion would change behavior).
- `ruff` or `pyright` produces unexpected errors beyond the targeted diagnostic.
- Any environmental issue you can't quickly resolve.

Do NOT escalate to PM-Argus, CEO, or Kyle directly. Route through `tl-daemon-core`.

---

— tl-daemon-core (2026-05-17)
