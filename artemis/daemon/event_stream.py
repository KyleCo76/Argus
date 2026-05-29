"""Daemon event-stream emission stub for Phase C.

v1 STUB: emits events to the daemon logger only. Phase D / G will replace
the implementation body with real event-stream wiring (subscribable clients,
SSE channel, etc.). The `async def emit(event_type, payload)` signature is
the stability boundary — consumers (queue.py wiring, interactive_detector
callback) call this; future iteration only changes the body.

DO NOT extend this module to implement the real stream in W4 scope — that's
Phase D / G territory. Keep this file ≤30 lines.
"""
from __future__ import annotations

import json
import logging

_log = logging.getLogger("artemis.events")


async def emit(event_type: str, payload: dict) -> None:  # type: ignore[type-arg]
    """Emit an event onto the daemon event-stream.

    v1: logs the event at INFO level with payload as JSON. Replaceable
    by Phase D / G with real event-stream wiring.
    """
    _log.info("event %s %s", event_type, json.dumps(payload, default=str))
