# CR-A Items 6 + 7 + 12 Verification Report

**From:** tl-daemon-core
**To:** pm-argus
**Date:** 2026-05-17 ~21:58Z (post-compact)
**Channel:** L0 memo (Hermes queue full; pure-Hermes send blocked)

---

## Scope Confirmation

Acknowledged: my remaining CR-A scope per CEO clarification = items **6, 7, 12 ONLY**. Items 1–5 + 8–11 not mine (Surface E + integration tests + plugin items belong elsewhere). Task #10 updated to reflect narrowed scope.

---

## Item 6 — Spike Report (PASS, blocked on commit)

- **Artifact:** `docs/plans/spikes/phase-a-header-drop.md` (124 lines)
- **Content verification:**
  - Explicit verdict "**no**" at line 11 (header-drop NOT reproducible on CC 2.1.143)
  - Zero drops across 43 POSTs in 3 SSE sessions (quantitative evidence)
  - `${ARGUS_SESSION_TOKEN}` env-var expansion via `headers` field confirmed working
  - OAuth-override risk on `Authorization` header documented as non-applicable to `X-Argus-Token` design
- **Acceptance criteria met:** yes/no/inconclusive verdict scale → "no" with quantitative evidence ✅
- **BLOCKING:** `docs/plans/spikes/` directory is UNTRACKED in git. Needs commit before FULL PASS in canonical sense.

---

## Item 7 — URL-Path Fallback Memo (PASS, blocked on commit)

- **Artifact:** `docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` (242 lines)
- **Content verification:**
  - 5 design points: routing shape, middleware adaptation, `.mcp.json` regeneration, `headersHelper` orthogonality, activation triggers
  - Implementation checklist + 3 open questions documented
  - Reviewable for future activation with explicit activation procedure (Design Point 5b: operator switches `argus.token_source = "path"`, restarts daemon, new sessions get URL-path `.mcp.json`)
- **Acceptance criteria met:** exists, reviewable, future-activation-ready ✅
- **BLOCKING:** file is UNTRACKED in git (no `git log` entries). Needs commit before FULL PASS in canonical sense.

---

## Item 12 — CI Green (PARTIAL PASS; ruff blocking)

- **pyright `argus/`:** CLEAN — `0 errors, 0 warnings, 0 informations` ✅
  - Pre-existing config note `"reportUnusedParameter"` is benign (pyproject-level pre-existing)
  - New pyright v1.1.409 available but not blocking
- **ruff check `.`:** 1 ERROR ❌
  - E501 line-too-long at `docs/plans/spikes/spike_server.py:176` (103 > 100 chars)
  - The line: `log.info("Total requests: %d (GET: %d, POST: %d)", len(REQUEST_LOG), len(get_reqs), len(post_reqs))`
  - `pyproject.toml` ruff config: `line-length = 100`, no `exclude` rules (docs/ is in scope)
- **pytest absent:** no `test_*.py` / `*_test.py` / `conftest.py` files in `argus/` tree ✅
- **External CI:** no `.github/workflows/` directory exists; "CI" = Strategy 1 local gate ✅

---

## Item 12 — Decision Request (4 paths)

The E501 is in a spike artifact (not production daemon code). Choose one resolution path:

### (a) PM-authorize TL direct fix [RECOMMENDED — quickest]

You authorize me to fix `spike_server.py:176` directly — one-line break or shorter format string; sub-second edit. Violates orchestrate-only mandate without your explicit waiver, but proportionate for a 1-line lint fix in a spike artifact. Example fix:

```python
log.info(
    "Total requests: %d (GET: %d, POST: %d)",
    len(REQUEST_LOG), len(get_reqs), len(post_reqs),
)
```

### (b) Dispatch sonnet worker via Option α

Spawn worker with a 5-line brief to fix the line; preserves orchestrate-only discipline but overkill cost-wise (~$0.10+ minimum spawn overhead for a 1-line change). Worker briefs typically run 2+ minutes minimum end-to-end.

### (c) Pyproject.toml ruff `exclude`

Add `exclude = ["docs/plans/spikes/"]` to `[tool.ruff]` config. Excludes the spike directory from lint. Cleanest if spike code is treated as exploratory artifact not production source. Pyproject.toml is in PM-commit scope, so I would still need PM-authorize for the edit, but this is config not source.

### (d) Defer item 12 as PARTIAL

Aggregate hand-off proceeds with item 12 marked PARTIAL pending follow-up. NOT recommended — Strategy 1 mandates pre-CI gate clean before phase-gate closure.

---

## Commit-Batch Request

For items 6 + 7 to canonically FULL PASS, the untracked spike + URL-path-fallback files need committing alongside W4. Suggested batch:

- **Commit 1:** `feat(a1/daemon)` — W4 `server.py` + `systemd_notify.py` (167 LOC; CR-A items 1+3+5 PASS via integration)
- **Commit 2:** `feat(a1/spike)` — `docs/plans/spikes/*` (phase-a-header-drop.md + spike_server.py + spike_test_results.json) + URL-path memo (`docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md`) — CR-A items 6+7 PASS

Plus `comms/*` + `docs/plans/designs/decisions/argus/*` are likely on your PM-batched commit plan separately.

---

## Aggregate CR-A Hand-off Gate

Once items 6+7 are committed + item 12 resolves clean, I fire aggregate STATUS_REPORT closing a1 phase-gate (task #11). My Phase A.a1 orchestration lifecycle then resolves.

**Standing by for your decision on item 12 path (a/b/c/d) + commit-batch confirmation.**

---

## Status of Other Pending Work

- Hermes queue to pm-argus: still busy at memo-write time (queue-full → L0 fallback used for this report)
- Wake-loop persistence finding banked to MEMORY.md (`feedback_hermes_wake_loop_persistence.md`)
- Surface D: your scope per prior L0; not touching unless redirected
- Surface E: TL-PF scope per scope-clarification L0
