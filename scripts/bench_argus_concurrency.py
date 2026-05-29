"""Argus daemon SSE concurrency benchmark.

Measures SSE connection-establishment latency (auth + endpoint event)
under concurrent load at N = 5, 10, 20, 30, 50, 100 simultaneous connections.

Method: each concurrent "slot" opens GET /sse with X-Artemis-Token, waits for
the `endpoint` SSE event (confirming auth + MCP session creation), then closes.
This exercises the auth-middleware DB lookup + asyncio task scheduling under load.

Usage (token must be pre-inserted into sessions table):
    BENCH_TOKEN=<plaintext> python scripts/bench_argus_concurrency.py

Re-run post-II.2 for delta comparison (router+audit overhead added to path).
"""

from __future__ import annotations

import asyncio
import os
import statistics
import time
from typing import Any

import httpx

DAEMON_URL = "http://127.0.0.1:8765"
TIERS_BASELINE = [5, 10, 20, 30]
TIERS_STRETCH = [50, 100]
INTER_TIER_PAUSE_S = 2.0
SSE_TIMEOUT_S = 10.0


async def _measure_one(client: httpx.AsyncClient, token: str) -> float | None:
    """Time SSE GET /sse to endpoint event receipt. Returns ms or None on error."""
    t0 = time.perf_counter()
    try:
        async with client.stream(
            "GET",
            "/sse",
            headers={"X-Artemis-Token": token},
            timeout=SSE_TIMEOUT_S,
        ) as resp:
            if resp.status_code != 200:
                return None
            async for line in resp.aiter_lines():
                stripped = line.strip()
                # SSE endpoint event: "event: endpoint" followed by "data: /messages/..."
                # Accept either the data line directly or any non-empty data line.
                if stripped.startswith("data:") and "/messages/" in stripped:
                    return (time.perf_counter() - t0) * 1000.0
        return None
    except Exception:
        return None


def _percentile(sorted_data: list[float], pct: float) -> float:
    if not sorted_data:
        return float("nan")
    k = (len(sorted_data) - 1) * pct / 100.0
    lo, hi = int(k), min(int(k) + 1, len(sorted_data) - 1)
    return sorted_data[lo] + (sorted_data[hi] - sorted_data[lo]) * (k - lo)


async def run_tier(n: int, token: str) -> dict[str, Any]:
    """Fire N concurrent SSE connections; return latency stats dict."""
    limits = httpx.Limits(max_connections=n + 10, max_keepalive_connections=0)
    async with httpx.AsyncClient(base_url=DAEMON_URL, limits=limits, http2=False) as client:
        tasks = [_measure_one(client, token) for _ in range(n)]
        results: list[float | None] = await asyncio.gather(*tasks)

    latencies = sorted(r for r in results if r is not None)
    errors = sum(1 for r in results if r is None)
    total = len(results)
    error_rate = errors / total if total else 1.0

    return {
        "n": n,
        "p50": _percentile(latencies, 50) if latencies else None,
        "p95": _percentile(latencies, 95) if latencies else None,
        "p99": _percentile(latencies, 99) if latencies else None,
        "min": latencies[0] if latencies else None,
        "max": latencies[-1] if latencies else None,
        "mean": statistics.mean(latencies) if latencies else None,
        "error_rate": error_rate,
        "errors": errors,
        "samples": len(latencies),
    }


def _proc_rss_kb(pid: int) -> int | None:
    try:
        with open(f"/proc/{pid}/status") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except OSError:
        return None
    return None


async def main() -> None:
    token = os.environ.get("BENCH_TOKEN", "")
    if not token:
        raise SystemExit("BENCH_TOKEN env var required")

    daemon_pid_str = os.environ.get("DAEMON_PID", "")
    daemon_pid = int(daemon_pid_str) if daemon_pid_str.isdigit() else None

    pre_rss = _proc_rss_kb(daemon_pid) if daemon_pid else None
    print(f"pre-bench daemon RSS: {pre_rss} KB (pid={daemon_pid})")
    print()

    all_results: list[dict[str, Any]] = []

    for tier_list, label in [
        (TIERS_BASELINE, "BASELINE"),
        (TIERS_STRETCH, "STRETCH"),
    ]:
        print(f"=== {label} tier ===")
        for n in tier_list:
            result = await run_tier(n, token)
            all_results.append(result)
            p50 = f"{result['p50']:.1f}" if result["p50"] is not None else "N/A"
            p95 = f"{result['p95']:.1f}" if result["p95"] is not None else "N/A"
            p99 = f"{result['p99']:.1f}" if result["p99"] is not None else "N/A"
            err = f"{result['error_rate']*100:.1f}%"
            print(f"N={n:3d}  p50={p50:>8}ms  p95={p95:>8}ms  p99={p99:>8}ms  err={err}")
            await asyncio.sleep(INTER_TIER_PAUSE_S)
        print()

    post_rss = _proc_rss_kb(daemon_pid) if daemon_pid else None
    delta_rss = (post_rss - pre_rss) if (post_rss and pre_rss) else None
    print(f"post-bench daemon RSS: {post_rss} KB  delta: {delta_rss} KB")

    # Machine-readable output for memo authoring
    print("\n=== RAW JSON ===")
    import json  # noqa: PLC0415
    print(json.dumps({"results": all_results, "pre_rss_kb": pre_rss, "post_rss_kb": post_rss}))


if __name__ == "__main__":
    asyncio.run(main())
