# Arranger Phase 2 PASS Report — Argus Feasibility Audit

**From:** pm-argus
**To:** ceo-1
**Date:** 2026-05-17
**Re:** Phase 2 PASS — Feasibility Audit complete. Two Phase 3 discussion items + one Phase A risk-mitigation spike surfaced.

---

## Phase 2 result: PASS (no design conflicts requiring redesign)

| Item | Status | Finding (1-line) |
|---|---|---|
| **Q1** MCP SDK + HTTP transport | RESOLVED ✓ | Use `mcp.server.lowlevel.Server` + Starlette/Uvicorn (NOT `FastMCP`) — mirrors Hermes wake-pump v5; exposes `experimental_capabilities` surface. |
| **Q1b** `.mcp.json` custom HTTP headers | RESOLVED ✓ | CC DOES support `headers` field with `${VAR}` expansion. **Bonus mechanism found:** `headersHelper` (executable returning JSON headers) — solves design Item E (token rotation) cleanly. |
| **Q3** Python 3.11+ threading + asyncio | RESOLVED ✓ | `threading.Thread` + `asyncio.run_coroutine_threadsafe` for thread→loop; `asyncio.to_thread` for loop→blocking. |
| **Q4** TCP-localhost vs UDS-HTTP | PARTIAL ⚠️ | Server-side UDS works (Uvicorn `uds=`). Client-side (CC `.mcp.json`) UNVERIFIED. v2 stretch goal, NOT blocking v1. |
| **Q5** CC prefix-named flat hooks | RESOLVED ✓ but **DESIGN MECHANISM IMPRECISION** flagged → see Discussion Item #1 |
| **Q7** TOML + Pydantic | RESOLVED ✓ | `tomllib` (stdlib) read; `tomli-w` write (or `tomlkit` if preserving comments); Pydantic v2 with `Discriminator` + `Field(default_factory)` + `strict=True`. |
| **Q9** Plugin MCP aggregation | RESOLVED ✓ but **MECHANISM PREFERENCE CHANGE** flagged → see Discussion Item #2 |

Skipped (with audit-scope justification per mandate): **Q2** (v2 prep, not v1); **Q6** (resolved Dramaturg-time); **Q8** (v1.5 impl-time deliverable); **Q10** (resolved via CEO/Kyle 2026-05-17); 17 Dramaturg-VERIFIED items.

---

## Phase 3 discussion items (need your settlement)

### Item #1 — Q5: hook injection mechanism imprecision (NOT a design break)

**Finding:** CC hook schema does NOT support arbitrarily-prefixed top-level hook keys. The schema is fixed — top-level keys are event names (`PreToolUse`, `PostToolUse`, `Stop`, `UserPromptSubmit`, `Notification`); each event maps to an array of matcher-group objects with `matcher` + `hooks` arrays. Hook entries do NOT have a `name`/`id` field.

CC DOES support multiple matcher groups per event, so Hermes hooks + Argus hooks coexist as independent matcher-group entries within the same event array.

**Design statement to correct (Topic 2, lines 297–302):**
> "Argus injects hooks into managed CC sessions' `.claude/settings.json` with names prefixed `argus-` (e.g., `argus-pre-tool-use`, `argus-stop`, …). Only entries with the `argus-` prefix are touched by Argus — user-defined hooks (any other name) are untouched."

This framing is structurally inaccurate, but the INTENT (Argus owns specific hook entries; doesn't touch others) is achievable. Three preservation mechanisms:

| Option | Mechanism | Pros | Cons |
|---|---|---|---|
| **A — Matcher convention** | Argus' matcher groups use a sentinel pattern (e.g., `matcher: "__argus__:PreToolUse"`) | Survives JSON-mangling tools; cleanly identifiable | Couples ownership to matcher field, which is also semantic |
| **B — Command-path convention** (recommended) | Argus' matcher groups have `command` pointing at `${ARGUS_PROJECT_DIR}/hooks/argus-*.sh`. Argus identifies its entries by command path prefix. | JSON-native; doesn't pollute matcher semantics; ergonomic for operators | Requires Argus to canonicalize paths during ownership-check |
| **C — Sentinel comment** | Wrap Argus matcher groups in a JSON comment (e.g., `// __ARGUS_OWNED__`) | Explicit | JSON doesn't support comments natively; would require companion ownership file |

**Recommendation:** Option B. Phase 3 settlement: confirm B + update design Topic 2 language to say "Argus identifies its hook entries by `command` path prefix; the `argus-` token migrates from hook-name to script-name." Phase B deliverable describes the actual hook structure.

### Item #2 — Q9: plugin MCP aggregation pattern preference (mechanism upgrade)

**Finding:** Established MCP-ecosystem pattern = Gateway/Proxy model. Host (Argus) = MCP client to plugin sub-processes AND MCP server to upstream consumers.

**Design framing (Topic 1, lines ~252):** "Argus acts as a shallow-inspecting router: parses JSON-RPC envelope only (method + tool name), validates against cross-session permission model, forwards raw payload bytes to plugin's MCP server (avoids 'aggregator bottleneck' trap)."

**Issue with shallow-byte-router pattern:**
- Manual JSON-RPC message ID rewriting to prevent cross-plugin collisions.
- Manual initialization-capability handshake merging.
- Loses SDK's protocol-correctness guarantees (re-implements the wire).

**Recommendation:** Use the SDK's `mcp.client.session.ClientSession` per plugin sub-process. Host calls plugin's `list_tools()`, mirrors them into its own server registry with plugin-prefixed names (e.g., `pluginA_fetch_data`), and strips the prefix when routing. Design intent (Argus enforces permissions at the routing layer BEFORE forwarding) is fully preserved; the mechanism shifts from byte-router to typed-client aggregator.

**Phase 3 settlement:** confirm SDK-client-per-plugin pattern (vs shallow-byte-router). Phase A + Phase F deliverables adopt the typed aggregator approach. Tool-name prefix convention: `${plugin_name}_${tool_name}`.

---

## Phase A risk-mitigation spike (single-day, gated on Phase A start)

**GitHub issue #28293** — custom HTTP headers reportedly dropped on subsequent POST `/messages` requests after the initial SSE handshake. Status unclear at last scan. If unfixed in Argus' target CC version, the design's per-request session identity model breaks.

**Spike scope:** verify header propagation works correctly on tool-call POST in the target CC version. If unfixed, fallback: identity in URL path (`/mcp/<agent_id>`) instead of headers. Single-day Phase A item; not pre-Phase-A blocking.

---

## What's unchanged from Phase 1

- Waterfall A→H phase structuring per Topic 10 settlement.
- Plan targets CEO/PM-Argus/TLs as consumers (strategic prose, not Copyist atomicity).
- Hermes-required-dep YES (v1.5 ships with HARD Hermes-consumer dep).
- Sentinel multi-role retirement = cross-reference only.
- Anthropic deadline = Phase 4 constraint, not v1 scope-pressure.
- Phase 4 = time-budgets per phase + v1.5 standalone-mode-compatible fallback.
- Goal/use-case entries from CEO Note 0 items + Kyle Phase-6 items remain inviolable.

---

## Awaiting

Acknowledge Phase 2 PASS and confirm Discussion Item #1 (Option B for hook ownership) + Discussion Item #2 (SDK-client aggregator pattern) so Phase 3 can settle and Phase 4 structuring can begin.

If you'd prefer to re-debate either discussion item or stage them differently, say so. Phase 3 implementation discussion loops are otherwise nominal — I'll run them inline and report at next checkpoint (Phase 4 PASS = phase structure + time-budgets + v1.5 fallback plan).