"""Smoke-test: verify all 12 Hermes tool shim functions are async-callable with expected params."""
import asyncio
import inspect

from plugins.hermes.tool_shim import (
    ack_message,
    audit_query,
    budget_report,
    budget_set,
    deregister_name,
    dlq_list,
    kill_agent,
    list_agents,
    read_message,
    register_name,
    send_message,
    spawn,
)

_TOOLS = [
    send_message, read_message, ack_message, list_agents,
    spawn, kill_agent, dlq_list, audit_query,
    budget_report, budget_set, register_name, deregister_name,
]

_EXPECTED_PARAMS: dict[str, set[str]] = {
    "send_message": {"target", "payload", "message_type", "urgency", "effective_sender"},
    "read_message": {"message_id"},
    "ack_message": {"message_id"},
    "list_agents": {"active_only"},
    "spawn": {"agent_id", "role", "parent_id"},
    "kill_agent": {"agent_id"},
    "dlq_list": {"limit"},
    "audit_query": {"filter_spec"},
    "budget_report": {"scope"},
    "budget_set": {"scope", "limit"},
    "register_name": {"name", "agent_id"},
    "deregister_name": {"name"},
}


def main() -> int:
    errors: list[str] = []
    for fn in _TOOLS:
        name = fn.__name__
        if not asyncio.iscoroutinefunction(fn):
            errors.append(f"{name}: not async")
            continue
        sig = inspect.signature(fn)
        params = set(sig.parameters)
        expected = _EXPECTED_PARAMS[name]
        if not expected.issubset(params):
            missing = expected - params
            errors.append(f"{name}: missing params {missing!r}")
    if errors:
        print("FAIL:")
        for e in errors:
            print(f"  {e}")
        return 1
    print(f"PASS: all {len(_TOOLS)} Hermes tool shim functions verified (async + params)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
