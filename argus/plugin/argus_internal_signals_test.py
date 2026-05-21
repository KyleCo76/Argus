"""Smoke-test: argus_internal_signals helper module — content formatting + emit-shim integration."""
import asyncio

from argus.plugin.argus_internal_signals import emit_internal_signal, format_internal_signal_content


def main() -> int:
    # Content formatting
    assert format_internal_signal_content("session_stalled", '{"agent_id": "tl-xxx"}') == \
        'internal:session_stalled:{"agent_id": "tl-xxx"}'
    assert format_internal_signal_content("plugin_unhealthy", "plugin=workforce") == \
        "internal:plugin_unhealthy:plugin=workforce"
    # emit_internal_signal returns the shim's placeholder envelope at wave-1
    response = asyncio.run(emit_internal_signal(
        signal_name="session_stalled",
        target="pm-argus",
        payload='{"agent_id": "test-stalled"}',
    ))
    assert response.get("status") == "not_wired"  # wave-1 shim placeholder
    print("PASS: argus_internal_signals smoke")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
