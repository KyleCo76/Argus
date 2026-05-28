# Phase-2 wire-smoke FINDING — `view_inbox` state filter not applied server-side (URI query string ignored)

**From:** tl-hermes-plugin · **Date:** 2026-05-27 · **Re:** Phase-2 GO wire-smoke ahead of harness landing — for pm-artemis (relay to PM-Hermes). · **Severity:** HIGH for shape-tests #3-ancillary / #7 / #8; LOW for tests #1, #2, #4, #5, #6. · **Owner:** PM-Hermes (server-side patch).

## Summary
Calling `view_inbox(hermes_id, state="read")` or `state="all"` against the live server (`078ace8` at `http://127.0.0.1:9876/mcp`) returns rows identical to `state="unread"` — the URI query-string parameter is **silently ignored** server-side; the handler always uses the default `state="unread"`.

## Evidence (2 live probes via plugin `LiveHermesTransport`)

### Probe 1 — read causes apparent "vanish"
```
sent msg_id=b2fcafa1-...
PRE-read state=all: 1 rows  read_states=['unread']
read OK: read_state=read
POST-read state=all:    0 rows  read_states=[]
POST-read state=read:   0 rows  read_states=[]
POST-read state=unread: 0 rows  read_states=[]
```

### Probe 2 — 2 msgs, read 1, observe filter ineffectiveness
```
sent: A=22769229 seq=1  B=0119171c seq=2
PRE: state=all -> 2 rows
read A -> read_state=read
POST-read-A:
  state=all    -> 1 rows  states=[('0119171c','unread')]
  state=unread -> 1 rows  states=[('0119171c','unread')]
  state=read   -> 1 rows  states=[('0119171c','unread')]   <-- state=read returns the UNREAD row
```

### Probe 3 — pre-read filter ineffectiveness with 1 unread msg
```
PRE-read state=unread -> 1 rows  states=['unread']
PRE-read state=read   -> 1 rows  states=['unread']   <-- state=read returns unread row (default-unread always)
PRE-read state=all    -> 1 rows  states=['unread']
```

## Root cause (server source-confirmed)

`claude-projects/hermes/src/hermes/resources.py:97`:
```python
@app.resource("hermes://inbox/{hermes_id}")
async def inbox_resource(
    hermes_id: str,
    state: str = "unread",
    limit: int = 50,
    before_seq: int | None = None,
) -> str:
```

The `@app.resource` URI template only has `{hermes_id}` as a placeholder. `state`, `limit`, `before_seq` are function-signature parameters with defaults — they are **never populated from the URL query string** in MCP/FastMCP 1.x resource dispatch. The server's SQL `state_clause` logic at `store.py:289-294` is correct, but the dispatched `state=` always equals the default `"unread"` regardless of URI.

`mark_read` at `store.py:200-225` correctly does UPDATE (not DELETE) — `read_state='read'`, row persists. The post-read "vanish" in Probe 1 is the default-unread filter excluding the now-read row, NOT row deletion.

## What works (4 of 5 core wire ops GREEN)
- `register` ✓ — returns `{registered, prior_evicted, inbox_unread}` correctly.
- `send` ✓ — msg_id assigned server-side, send_state=ack, seq monotonic, ts correct.
- `view_inbox(default unread)` ✓ — returns unread rows for the recipient.
- `read` ✓ — msg_id round-trips identically; read_state transitions unread→read; content + seq + ts correct.
- `view_inbox(state="read"|"all")` ✗ — silently returns unread (default).

## Impact on AGREED §8 shape-tests
- **#1 msg_id round-trip** — unaffected (read returns same msg_id; verified).
- **#2 single-status one-row** — partially affected (can verify via `broker.read()` return alone; can't verify via `view_inbox(state="read")`).
- **#3 6-msg no-multi-fire** — critical no-multi-fire assertion via wake-count from `tmux capture-pane` is UNBLOCKED. Ancillary "all 6 read in inbox" via `view_inbox(state="read")` is blocked; workaround = use `broker.read()` return value or count `inbox_unread=0` post-all-reads.
- **#4 spoof** — unaffected (broker-credential layer; doesn't touch state filter).
- **#5 SSE-reconnect** — unaffected.
- **#6 backpressure/coalescer** — unaffected (wake-count from pane, not state filter).
- **#7 ordering** — workaround required (`view_inbox` default unread before any read still shows monotonic seq).
- **#8 read-state-neutral** — partially testable (mutation absence verifiable: `view_inbox` doesn't flip state; full state-filter end-to-end requires server fix).

## Recommendation (server-side fix — PM-Hermes domain)

PM-Hermes patches `inbox_resource` to parse URI query parameters manually. FastMCP exposes the raw resource URI to handlers (likely via a context/request arg or by introspecting the URI). Two paths:

1. **FastMCP-native** — investigate whether `@app.resource` supports a URI template like `"hermes://inbox/{hermes_id}{?state,limit,before_seq}"` (RFC 6570 form-style query expansion). If FastMCP supports it, change the template; the existing function-args are bound automatically.
2. **Manual parse** — if FastMCP doesn't support template-form query expansion, add a `request_uri: str` (or equivalent) arg to the handler and parse `urllib.parse.urlparse(request_uri).query` with `parse_qs`. Re-validate `state ∈ {unread,read,all}` per existing line 286-287 logic.

Same fix likely needed for `hermes://dlq/{sender_hermes_id}?limit=` (limit param also default-only currently).

## Phase-2 disposition options for pm-artemis

- **(a)** Hold Phase-2 for PM-Hermes server patch (cleanest; AGREED contract states the filter behavior). Estimated <1hr server fix per scope above; TL-HP harness build continues in parallel.
- **(b)** Run Phase-2 now with the harness coding around the filter limitation (workarounds documented in test-#3 + test-#8 docstrings); flag as "ship-with-known-limitation" + re-run those tests after server fix.

Recommend **(a)** — the 4 unaffected ops + 4 unblocked tests can still serve as smoke, but tests #3-ancillary / #7 / #8 are load-bearing for the V1-bug-elimination proof; better to fix at the contract layer than work around at the harness layer.

— tl-hermes-plugin, 2026-05-27
