"""Argus Hermes plugin — central messaging surface (V2 Phase II).

Wave-1 skeleton: canonical tool-name list owned here; tool implementations
live in plugins/hermes/tool_shim.py (hermes-tool-reexport-shim-w1).
"""

_HERMES_TOOL_NAMES = [
    "send_message",       # name-keyed + agent_id-keyed
    "read_message",
    "ack_message",
    "list_agents",
    "spawn",              # token issuance; admin-gated
    "kill_agent",         # admin-gated
    "dlq_list",           # admin-only
    "audit_query",        # admin-only
    "budget_report",      # PM-or-above
    "budget_set",         # PM-or-above
    "register_name",      # name-keyed translation (consumed by name-keyed-translation-w1)
    "deregister_name",
]

# TODO: import AgentId from artemis.plugin.hermes_name_resolver once name-keyed-translation-w1 lands
