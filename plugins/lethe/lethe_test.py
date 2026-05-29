"""Lethe plugin tests — Phase 9 (ctx-monitor alert-only).

Covers:
- Config parse (good + bad)
- Threshold-crossing detection (rising-edge only)
- Alert dispatch via artemis_hermes_send_internal (mock import; assert args)
- Opt-out (tool + flag)
- Live reload
- Last-known-good fallback on bad config
- State-file persist of last-seen-thresholds
- NEGATIVE TEST L1019: NO auto-/compact, NO tool-call interception (V5 fence)
"""
from __future__ import annotations

import pathlib
import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any
from unittest.mock import AsyncMock

import pytest
import yaml

from plugins.lethe.compaction_ladder import (
    AlertDispatcher,
    ConfigLoader,
    ThresholdState,
    find_crossings,
)
from plugins.lethe.plugin import _EVENT_CONFIG_RELOAD, _EVENT_CTX_CHANGED, LethePlugin

# ── Helpers ───────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _FakeEventContext:
    event_name: str
    emitter: str
    body: MappingProxyType
    trace_id: str = "test-trace"
    timestamp: float = 0.0


def _ctx(event_name: str, emitter: str = "test-session", **body: Any) -> _FakeEventContext:
    return _FakeEventContext(
        event_name=event_name,
        emitter=emitter,
        body=MappingProxyType(body),
    )


def _write_yaml(path: pathlib.Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        yaml.dump(data, fh)


class _FakeEventBus:
    """Minimal event bus stub recording registrations."""

    def __init__(self) -> None:
        self._listeners: dict[tuple[str, str], Any] = {}
        self._subs: set[tuple[str, str]] = set()
        self._transformer_subs: set[tuple[str, str]] = set()

    def register_listener_callback(self, plugin_id: str, topic: str, cb: Any) -> None:
        self._subs.add((plugin_id, topic))
        self._listeners[(plugin_id, topic)] = cb

    def register_transformer_callback(self, plugin_id: str, topic: str, cb: Any) -> None:
        self._transformer_subs.add((plugin_id, topic))

    def unsubscribe(self, plugin_id: str, topic: str | None = None) -> None:
        to_remove = [k for k in self._subs if k[0] == plugin_id]
        for k in to_remove:
            self._subs.discard(k)
            self._listeners.pop(k, None)

    def has_subscription(self, plugin_id: str, topic: str) -> bool:
        return (plugin_id, topic) in self._subs

    def has_listener(self, plugin_id: str, topic: str) -> bool:
        return (plugin_id, topic) in self._listeners

    def has_transformer(self, plugin_id: str, topic: str) -> bool:
        return (plugin_id, topic) in self._transformer_subs


# ── Config parse tests ────────────────────────────────────────────────────────


def test_config_parse_defaults(tmp_path: pathlib.Path) -> None:
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    cfg = loader.get(None)
    assert cfg.thresholds == [50, 70, 80, 90, 95]
    assert cfg.disabled is False


def test_config_parse_good(tmp_path: pathlib.Path) -> None:
    _write_yaml(tmp_path / "compaction-ladder.yaml", {"thresholds": [60, 80], "disabled": False})
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    cfg = loader.get(None)
    assert cfg.thresholds == [60, 80]


def test_config_parse_per_session_override(tmp_path: pathlib.Path) -> None:
    _write_yaml(tmp_path / "compaction-ladder.yaml", {"thresholds": [50, 70, 90]})
    session_dir = tmp_path / "sessions" / "my-session"
    _write_yaml(session_dir / "compaction-ladder.yaml", {"thresholds": [40, 60]})
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    cfg = loader.get("my-session")
    # Per-session overrides global
    assert cfg.thresholds == [40, 60]


def test_config_parse_bad_yaml_falls_back_to_defaults(tmp_path: pathlib.Path) -> None:
    bad_path = tmp_path / "compaction-ladder.yaml"
    bad_path.write_text(": invalid: yaml: [[[")
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    # Should fall back to defaults without raising
    cfg = loader.get(None)
    assert cfg.thresholds == [50, 70, 80, 90, 95]


def test_config_parse_bad_thresholds_falls_back_to_defaults(tmp_path: pathlib.Path) -> None:
    _write_yaml(tmp_path / "compaction-ladder.yaml", {"thresholds": "not-a-list"})
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    cfg = loader.get(None)
    assert cfg.thresholds == [50, 70, 80, 90, 95]


def test_config_disabled_flag(tmp_path: pathlib.Path) -> None:
    _write_yaml(tmp_path / "compaction-ladder.yaml", {"disabled": True})
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    cfg = loader.get(None)
    assert cfg.disabled is True


# ── Threshold crossing detection ──────────────────────────────────────────────


def test_find_crossings_basic() -> None:
    assert find_crossings(75.0, 60.0, [50, 70, 80]) == [70]


def test_find_crossings_multiple() -> None:
    assert find_crossings(85.0, 45.0, [50, 70, 80]) == [50, 70, 80]


def test_find_crossings_no_crossing_below() -> None:
    assert find_crossings(65.0, 60.0, [70, 80]) == []


def test_find_crossings_rising_edge_only_already_above() -> None:
    # prior already above threshold — NOT a new crossing
    assert find_crossings(85.0, 72.0, [70]) == []


def test_find_crossings_exact_boundary() -> None:
    # new == threshold AND prior < threshold → crossing
    assert find_crossings(70.0, 69.9, [70]) == [70]


def test_find_crossings_decline_no_crossing() -> None:
    assert find_crossings(60.0, 80.0, [70]) == []


# ── Alert dispatch via artemis_hermes_send_internal ───────────────────────────


@pytest.mark.asyncio
async def test_alert_dispatch_calls_send_fn(tmp_path: pathlib.Path) -> None:
    """Alert dispatcher calls send_fn on threshold crossing with correct args.

    Using single-threshold config so exactly one alert fires.
    """
    _write_yaml(tmp_path / "compaction-ladder.yaml", {"thresholds": [70]})
    send_fn = AsyncMock()
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    state = ThresholdState(tmp_path / "state.json")
    dispatcher = AlertDispatcher(
        config_loader=loader,
        threshold_state=state,
        send_fn=send_fn,
    )

    await dispatcher.handle_ctx_changed("my-session", 75.0)

    send_fn.assert_awaited_once()
    call_kwargs = send_fn.call_args
    assert call_kwargs.kwargs["recipient"] == "#my-session"
    assert "70" in call_kwargs.kwargs["content"]  # threshold in message


@pytest.mark.asyncio
async def test_alert_dispatch_rising_edge_only(tmp_path: pathlib.Path) -> None:
    """Alert fires once per threshold, not on subsequent calls above same threshold."""
    _write_yaml(tmp_path / "compaction-ladder.yaml", {"thresholds": [70]})
    send_fn = AsyncMock()
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    state = ThresholdState(tmp_path / "state.json")
    dispatcher = AlertDispatcher(
        config_loader=loader,
        threshold_state=state,
        send_fn=send_fn,
    )

    await dispatcher.handle_ctx_changed("my-session", 75.0)  # crossing at 70 (prior=0)
    await dispatcher.handle_ctx_changed("my-session", 78.0)  # still above 70 — no re-fire

    assert send_fn.await_count == 1


@pytest.mark.asyncio
async def test_alert_dispatch_mocked_import(tmp_path: pathlib.Path) -> None:
    """Mock artemis_hermes_send_internal import pattern; assert called with correct args.

    The brief says 'mock the import' — this verifies the send_fn injectable
    (which would wrap artemis_hermes_send_internal) is called with correct kwargs.
    """
    _write_yaml(tmp_path / "compaction-ladder.yaml", {"thresholds": [50]})
    mock_send = AsyncMock(return_value=None)
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    state = ThresholdState(tmp_path / "state.json")
    dispatcher = AlertDispatcher(
        config_loader=loader,
        threshold_state=state,
        send_fn=mock_send,
    )
    await dispatcher.handle_ctx_changed("alice", 52.0)
    assert mock_send.call_count == 1
    call = mock_send.call_args
    assert call.kwargs["recipient"] == "#alice"
    assert "50" in call.kwargs["content"]


# ── Opt-out ───────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_opt_out_suppresses_alerts(tmp_path: pathlib.Path) -> None:
    send_fn = AsyncMock()
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    state = ThresholdState(tmp_path / "state.json")
    dispatcher = AlertDispatcher(
        config_loader=loader,
        threshold_state=state,
        send_fn=send_fn,
    )

    dispatcher.disable_session("my-session")
    await dispatcher.handle_ctx_changed("my-session", 80.0)

    send_fn.assert_not_awaited()


@pytest.mark.asyncio
async def test_opt_out_via_config_flag(tmp_path: pathlib.Path) -> None:
    session_dir = tmp_path / "sessions" / "locked-session"
    _write_yaml(session_dir / "compaction-ladder.yaml", {"disabled": True})
    send_fn = AsyncMock()
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    state = ThresholdState(tmp_path / "state.json")
    dispatcher = AlertDispatcher(
        config_loader=loader,
        threshold_state=state,
        send_fn=send_fn,
    )

    await dispatcher.handle_ctx_changed("locked-session", 85.0)

    send_fn.assert_not_awaited()


@pytest.mark.asyncio
async def test_disable_via_plugin_tool(tmp_path: pathlib.Path) -> None:
    send_fn = AsyncMock()
    bus = _FakeEventBus()
    plugin = LethePlugin(event_bus=bus, send_fn=send_fn, config_dir=tmp_path)
    await plugin.start()

    result = plugin.disable_session("my-session")
    assert result["lethe"] == "disabled"

    ctx = _ctx(
        _EVENT_CTX_CHANGED, emitter="my-session", five_hour_pct=80.0, session_name="my-session"
    )
    await plugin._on_ctx_changed(ctx)

    send_fn.assert_not_awaited()


# ── Live reload ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_live_reload_picks_up_new_thresholds(tmp_path: pathlib.Path) -> None:
    ladder_path = tmp_path / "compaction-ladder.yaml"
    _write_yaml(ladder_path, {"thresholds": [90]})

    send_fn = AsyncMock()
    bus = _FakeEventBus()
    plugin = LethePlugin(event_bus=bus, send_fn=send_fn, config_dir=tmp_path)
    await plugin.start()

    # At 75%, no crossing (threshold=90)
    ctx = _ctx(_EVENT_CTX_CHANGED, emitter="s", five_hour_pct=75.0, session_name="s")
    await plugin._on_ctx_changed(ctx)
    send_fn.assert_not_awaited()

    # Now reload with lower threshold
    _write_yaml(ladder_path, {"thresholds": [70]})
    reload_ctx = _ctx(_EVENT_CONFIG_RELOAD)
    await plugin._on_config_reload(reload_ctx)

    # 80% now crosses new 70 threshold (prior was 75, so 70 < 75: no crossing!)
    # Use fresh session to test properly
    ctx2 = _ctx(_EVENT_CTX_CHANGED, emitter="s2", five_hour_pct=75.0, session_name="s2")
    await plugin._on_ctx_changed(ctx2)
    assert send_fn.await_count == 1  # 70 crossed from 0→75


# ── Last-known-good fallback ──────────────────────────────────────────────────


def test_last_known_good_on_reload_failure(tmp_path: pathlib.Path) -> None:
    """Bad config on reload keeps last-known-good thresholds."""
    ladder_path = tmp_path / "compaction-ladder.yaml"
    _write_yaml(ladder_path, {"thresholds": [60]})

    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()
    assert loader.get(None).thresholds == [60]

    # Corrupt the file — reload should keep last-known-good [60], NOT reset to defaults
    ladder_path.write_text(": bad: yaml: [[[")
    loader.reload()
    cfg = loader.get(None)
    assert cfg.thresholds == [60]  # last-known-good preserved


# ── State file persist ────────────────────────────────────────────────────────


def test_state_persist_and_reload(tmp_path: pathlib.Path) -> None:
    state_path = tmp_path / "state.json"
    state = ThresholdState(state_path)
    state.mark_fired("alice", 70)
    state.mark_fired("alice", 80)

    # Simulate restart by creating a new ThresholdState instance
    state2 = ThresholdState(state_path)
    assert state2.has_fired("alice", 70)
    assert state2.has_fired("alice", 80)
    assert not state2.has_fired("alice", 90)


@pytest.mark.asyncio
async def test_state_no_refiring_after_restart(tmp_path: pathlib.Path) -> None:
    """After restart, already-fired thresholds are NOT re-fired."""
    _write_yaml(tmp_path / "compaction-ladder.yaml", {"thresholds": [70]})
    send_fn = AsyncMock()
    loader = ConfigLoader(config_dir=tmp_path)
    loader.reload()

    state1 = ThresholdState(tmp_path / "state.json")
    dispatcher1 = AlertDispatcher(
        config_loader=loader,
        threshold_state=state1,
        send_fn=send_fn,
    )
    await dispatcher1.handle_ctx_changed("bob", 75.0)
    assert send_fn.await_count == 1  # fired at 70

    # Simulate restart — prior_pct resets to 0.0 but state.json blocks re-fire
    state2 = ThresholdState(tmp_path / "state.json")
    dispatcher2 = AlertDispatcher(
        config_loader=loader,
        threshold_state=state2,
        send_fn=send_fn,
    )
    await dispatcher2.handle_ctx_changed("bob", 75.0)
    assert send_fn.await_count == 1  # NOT re-fired (state.json blocks it)


# ── Plugin lifecycle ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_plugin_start_registers_listeners(tmp_path: pathlib.Path) -> None:
    bus = _FakeEventBus()
    plugin = LethePlugin(event_bus=bus, config_dir=tmp_path)
    await plugin.start()

    assert bus.has_listener("lethe", _EVENT_CTX_CHANGED)
    assert bus.has_listener("lethe", _EVENT_CONFIG_RELOAD)


@pytest.mark.asyncio
async def test_plugin_stop_unregisters(tmp_path: pathlib.Path) -> None:
    bus = _FakeEventBus()
    plugin = LethePlugin(event_bus=bus, config_dir=tmp_path)
    await plugin.start()
    await plugin.stop()

    assert not bus.has_subscription("lethe", _EVENT_CTX_CHANGED)
    assert not bus.has_subscription("lethe", _EVENT_CONFIG_RELOAD)


# ── Daemon robustness: bad config does NOT crash ───────────────────────────────


@pytest.mark.asyncio
async def test_bad_config_does_not_crash_on_ctx_event(tmp_path: pathlib.Path) -> None:
    """Daemon must NOT crash on bad Lethe config (critical robustness invariant)."""
    ladder_path = tmp_path / "compaction-ladder.yaml"
    ladder_path.write_text(": corrupt: yaml: [[[")

    send_fn = AsyncMock()
    bus = _FakeEventBus()
    # Should not raise during construction
    plugin = LethePlugin(event_bus=bus, send_fn=send_fn, config_dir=tmp_path)
    await plugin.start()

    # Should not raise on event
    ctx = _ctx(_EVENT_CTX_CHANGED, emitter="s", five_hour_pct=80.0, session_name="s")
    await plugin._on_ctx_changed(ctx)  # must not raise


# ── NEGATIVE TEST L1019 — V5 fence ────────────────────────────────────────────


def test_negative_l1019_no_auto_compact_no_tool_interception(tmp_path: pathlib.Path) -> None:
    """V5 fence: Lethe registers NO tool-call interception hook + NEVER triggers /compact.

    This test mutation-fails if V5.L scope is accidentally introduced.

    LC-T32 revert-prove (FIX-3, non-vacuous): transformer-arm verified by temporarily
    adding self._event_bus.register_transformer_callback(LETHE_PLUGIN_ID,
    _EVENT_CTX_CHANGED, lambda: None) to LethePlugin.__init__; the arm-2 assertion
    failed (has_transformer returned True for ("lethe", ctx_changed)); mutation
    reverted.  Transformer-check arm has teeth.
    """
    import inspect

    import plugins.lethe.compaction_ladder as lethe_ladder_module
    import plugins.lethe.plugin as lethe_plugin_module

    # 1. No auto-compact code patterns in source.
    # Inspect AST to find string literals or calls that reference the compact command.
    # We check for subprocess/tmux calls that carry "compact" — NOT docstrings.
    plugin_src = inspect.getsource(lethe_plugin_module)
    ladder_src = inspect.getsource(lethe_ladder_module)

    # Patterns that would constitute actual V5.L implementation (not doc mentions)
    forbidden_compact_patterns = [
        r"send-keys.*compact",   # tmux send-keys to trigger compact
        r"subprocess.*compact",  # shell invocation
        r'compact"\)',           # string arg ending with compact in a call
    ]
    for src, fname in [(plugin_src, "plugin.py"), (ladder_src, "compaction_ladder.py")]:
        for pattern in forbidden_compact_patterns:
            assert not re.search(pattern, src), (
                f"V5 FENCE VIOLATION: compact-invocation pattern {pattern!r} in {fname}"
            )

    # 2. Lethe does NOT register transformers (only listeners).
    # has_transformer inspects _transformer_subs (populated only by
    # register_transformer_callback).  This arm FAILS if LethePlugin ever calls
    # register_transformer_callback.  LC-T32 revert-prove: verified non-vacuous
    # (see docstring).
    bus = _FakeEventBus()
    LethePlugin(event_bus=bus, config_dir=tmp_path)
    assert not bus.has_transformer("lethe", _EVENT_CTX_CHANGED), (
        "V5 FENCE VIOLATION: Lethe registered a transformer for ctx_changed"
    )

    # 3. No tool-call interception module attributes
    forbidden_attrs = ["intercept_tool_call", "tool_call_hook", "on_tool_call"]
    for attr in forbidden_attrs:
        assert not hasattr(lethe_plugin_module.LethePlugin, attr), (
            f"V5 FENCE VIOLATION: LethePlugin has {attr!r}"
        )

    # 4. Source contains NO reference to tool-call interception patterns
    for pattern in ["tool_call_intercept", "on_tool_call", "intercept_tool"]:
        assert pattern not in plugin_src, (
            f"V5 FENCE VIOLATION: {pattern!r} in plugin.py"
        )
        assert pattern not in ladder_src, (
            f"V5 FENCE VIOLATION: {pattern!r} in compaction_ladder.py"
        )


# ── Manifest validation ───────────────────────────────────────────────────────


def test_manifest_loads_with_pydantic_discriminator() -> None:
    """Plugin manifest is valid per Pydantic-Discriminator schema."""
    import pathlib as _pl

    from artemis.plugin.manifest import load_manifest

    manifest_path = _pl.Path(__file__).parent / "artemis-plugin.toml"
    manifest = load_manifest(manifest_path)
    assert manifest.plugin.name == "lethe"

    # Find events capability
    events_caps = [c for c in manifest.capabilities if c.type == "events"]
    assert len(events_caps) == 1

    topics = {s.topic for s in events_caps[0].subscriptions}
    assert "argus.session.ctx_changed" in topics
    assert "artemis.config.reloaded" in topics

    # All subscriptions are listener mode
    for sub in events_caps[0].subscriptions:
        assert sub.mode == "listener", f"Expected listener, got {sub.mode!r} for {sub.topic!r}"
