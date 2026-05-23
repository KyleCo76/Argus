# Revert-Prove Evidence — P1 LC-T21 Security Gate (tier-c-iter-1-fix-queue-w1)

**Date:** 2026-05-23
**Worker:** tier-c-iter-1-fix-queue-w1
**Fix:** argus/ctl/_auth.py verify_aletheia_key_from_env() + wired into 4 subcommands

## Cycle Summary

| Step | Action | Verdict | Evidence |
|---|---|---|---|
| 1 | Fix ACTIVE + run tier-c-51 | **PASS** | broken_key_claim_rc=4 |
| 2 | Fix REVERTED (stub comment) + run tier-c-51 | **FINDING** | broken_key_claim_rc=0 |
| 3 | Fix RESTORED + run tier-c-51 | **PASS** | broken_key_claim_rc=4 |

## Step 1 — Fix Active (baseline forward)

```
{"scenario":"tier-c-51-crosspm-failed-key-bootstrap-rejection","verdict":"PASS","evidence":"broken_key_claim_rc=4 NOTE=zero_key_bytes_auth_gate_result"}
```

BROKEN_RC=4 (EXIT_AUTH_DENIED) confirms auth gate active and blocking.

## Step 2 — Revert: comment out verify_aletheia_key_from_env() call in claim_session.py

Stub inserted:
```python
# REVERT-PROVE STUB (temporary; restore immediately after)
# verify_aletheia_key_from_env()
```

Result:
```
{"scenario":"tier-c-51-crosspm-failed-key-bootstrap-rejection","verdict":"FINDING","evidence":"broken_key_claim_rc=0 NOTE=zero_key_bytes_auth_gate_result"}
```

BROKEN_RC=0 confirms the all-zeros key was accepted when auth gate disabled — reproduces the FINDING.

## Step 3 — Restore: fix re-applied

```
{"scenario":"tier-c-51-crosspm-failed-key-bootstrap-rejection","verdict":"PASS","evidence":"broken_key_claim_rc=4 NOTE=zero_key_bytes_auth_gate_result"}
```

BROKEN_RC=4 confirms security gate active and effective.

## A5 Compliance

Throughout revert-prove cycle:
- No key bytes logged, printed, or captured
- Evidence contains only RC values and shape-only metadata
- _auth.py contains no log/print calls for key content
