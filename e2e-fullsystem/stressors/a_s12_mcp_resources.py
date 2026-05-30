"""a_s12_mcp_resources.py — A-S12: MCP resources caller-scoped.

EXPLICIT GRACEFUL SKIP (pm decision A; 2026-05-30).

A-S12 was designed to read daemon /resources via X-Artemis-Token validated
against sessions.token_hash (a daemon session token from token_issuer).
However: the Hermes-connected spawn children hold NO daemon session token
(they are not issued one at spawn time), and the real fleet does not use
this path either — this is a non-fleet caller-scoping scope-question (#51 class).

Querying claimed_sessions for a token would crash (no daemon session token column
exists for spawn children), and fabricating a token would be vacuous. PM decision:
explicit SKIP with exit code 2 (not 0=pass, not 1=fail). The scope-question is
carried to CEO.

Exit codes:
  0 = PASS
  1 = FAIL
  2 = SKIP (flagged) — handled by run_e2e.sh Phase-5 gate-arithmetic
"""
from __future__ import annotations

import sys


def main() -> int:
    print("=== A-S12: MCP resources caller-scoped ===")
    print(
        "A-S12: SKIP (daemon-resource caller-scoping: spawn children are "
        "Hermes-connected, hold no daemon session token; fleet does not use "
        "this path — scope-question carried to CEO)"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
