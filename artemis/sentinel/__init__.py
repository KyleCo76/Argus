"""Phase 4 Sentinel — 4 native Python monitoring roles.

Public exports:
  SentinelMonitor     — background coroutine; register in server.py lifespan
  NullInternalSender  — stub sender (replace with Phase 3-H when available)
"""
from artemis.sentinel._monitor import NullInternalSender, SentinelMonitor

__all__ = ["NullInternalSender", "SentinelMonitor"]
