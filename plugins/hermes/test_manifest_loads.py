"""Smoke-test: artemis-plugin.toml parses cleanly + tool list cross-checks __init__.py constant."""
from pathlib import Path

from plugins.hermes import _HERMES_TOOL_NAMES

from artemis.plugin.manifest import load_manifest


def main() -> int:
    p = Path(__file__).parent / "artemis-plugin.toml"
    m = load_manifest(p)
    assert m.plugin.name == "hermes"
    toml_tools = m.capabilities[0].details["tools"]
    assert set(toml_tools) == set(_HERMES_TOOL_NAMES), (
        f"manifest TOML tool list diverges from canonical _HERMES_TOOL_NAMES: "
        f"toml={sorted(toml_tools)} canonical={sorted(_HERMES_TOOL_NAMES)}"
    )
    print(f"PASS: hermes plugin manifest loads cleanly ({len(toml_tools)} tools match canonical)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
