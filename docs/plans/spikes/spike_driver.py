"""
Phase A Spike driver: drives repeated MCP tool calls via httpx to test header persistence.

This bypasses CC entirely and directly exercises the MCP-over-HTTP transport to
verify the server-side infrastructure works. For the actual CC-with-.mcp.json test,
see the manual steps in phase-a-header-drop.md.

Usage:
    SPIKE_TEST_TOKEN=mytoken python3 spike_driver.py [num_calls]
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

import httpx

TOKEN = os.environ.get("SPIKE_TEST_TOKEN", "test-token-default")
PORT = int(os.environ.get("SPIKE_PORT", "18765"))
BASE_URL = f"http://127.0.0.1:{PORT}"
NUM_CALLS = int(sys.argv[1]) if len(sys.argv) > 1 else 15


async def main() -> None:
    print(f"Spike driver: {NUM_CALLS} tool calls to {BASE_URL}")
    print(f"Token (first 4 chars): {TOKEN[:4]}****")

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        # Wait for server to be ready
        for _ in range(20):
            try:
                resp = await client.get("/sse", headers={"Accept": "text/event-stream",
                                                          "X-Argus-Token": TOKEN}, timeout=1.0)
                break
            except Exception:
                await asyncio.sleep(0.2)
        else:
            print("ERROR: Server did not come up in time")
            sys.exit(1)

        # The SSE MCP transport requires a long-lived SSE connection + separate POST for messages.
        # We'll do a simplified direct POST test here since we're testing header forwarding,
        # not full MCP session lifecycle.

        results: list[dict[str, object]] = []

        for i in range(1, NUM_CALLS + 1):
            headers = {
                "X-Argus-Token": TOKEN,
                "Content-Type": "application/json",
            }
            payload = {
                "jsonrpc": "2.0",
                "id": i,
                "method": "tools/call",
                "params": {"name": "ping", "arguments": {}},
            }
            try:
                resp = await client.post(
                    "/messages/",
                    json=payload,
                    headers=headers,
                )
                results.append({
                    "call": i,
                    "status": resp.status_code,
                    "sent_token": True,
                })
                print(f"  Call #{i}: HTTP {resp.status_code}")
            except Exception as exc:
                results.append({"call": i, "error": str(exc), "sent_token": True})
                print(f"  Call #{i}: ERROR {exc}")

        print("\nDriver complete. All calls sent X-Argus-Token header.")
        print(f"Results: {json.dumps(results, indent=2)}")


if __name__ == "__main__":
    asyncio.run(main())
