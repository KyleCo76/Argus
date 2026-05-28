"""Argus ctx-monitor plugin (Lethe) — V3 Phase 9, alert-only.

Subscribes to argus.session.ctx_changed and emits Hermes alerts on threshold
crossings. V5-scoped features (auto-/compact, own-compaction, tool interception)
are explicitly NOT implemented here.
"""

LETHE_PLUGIN_ID = "lethe"
