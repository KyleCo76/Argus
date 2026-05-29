"""Bare-Python smoke for argus/daemon/drift_detector.py — 8 cells, no pytest.

Run: .venv/bin/python -m artemis.daemon.drift_detector_test
"""
from __future__ import annotations

import asyncio
import inspect
import sys
import types
from typing import Any

# ── Shared test infrastructure ────────────────────────────────────────────────

_TOOL_NAMES = ["send_message", "read_message", "kill_agent"]


class _Tool:
    def __init__(self, name: str) -> None:
        self.name = name


class _ListToolsResult:
    def __init__(self, tools: list[_Tool]) -> None:
        self.tools = tools


class _MockSession:
    def __init__(self, tool_names: list[str], raise_exc: Exception | None = None) -> None:
        self._tool_names = tool_names
        self._raise_exc = raise_exc

    async def list_tools(self) -> _ListToolsResult:
        if self._raise_exc is not None:
            raise self._raise_exc
        return _ListToolsResult([_Tool(n) for n in self._tool_names])


class _MockAggregator:
    def __init__(self, sessions: dict[str, Any]) -> None:
        self._sessions = sessions


class _MockLaunchSpec:
    schema_version: str = "v1"


class _MockLSC:
    """Duck-typed LaunchSpecConsumer for smoke injection."""

    def __init__(self, spec: Any = None) -> None:
        self._spec = spec if spec is not None else _MockLaunchSpec()
        self.invalidate_called = False

    async def get_launch_spec(self, version: str = "v1") -> Any:
        return self._spec

    def _invalidate_cache(self) -> None:
        self.invalidate_called = True


def _make_hermes_module(tool_names: list[str]) -> types.ModuleType:
    m = types.ModuleType("plugins.hermes")
    m._HERMES_TOOL_NAMES = tool_names  # type: ignore[attr-defined]
    return m


def _inject_hermes(tool_names: list[str]) -> Any:
    orig = sys.modules.get("plugins.hermes")
    sys.modules["plugins.hermes"] = _make_hermes_module(tool_names)
    return orig


def _restore_hermes(orig: Any) -> None:
    if orig is None:
        sys.modules.pop("plugins.hermes", None)
    else:
        sys.modules["plugins.hermes"] = orig


def _patch_write_audit_row(captured: list[dict[str, Any]]) -> Any:
    import artemis.plugin.argus_internal_signals as _sigs  # noqa: PLC0415

    orig = _sigs._write_audit_row

    def _mock(**kwargs: Any) -> None:
        captured.append(kwargs)

    _sigs._write_audit_row = _mock  # type: ignore[assignment]
    return orig, _sigs


def _restore_write_audit_row(orig: Any, sigs_mod: Any) -> None:
    sigs_mod._write_audit_row = orig


# ── Import subject under test ─────────────────────────────────────────────────

from artemis.daemon.drift_detector import (  # noqa: E402
    _emit_drift_audit,
    detect_drift,
)

# ── Cells ─────────────────────────────────────────────────────────────────────


async def _cell_1_no_drift() -> None:
    """Cell 1 — manifests match → no drift, no audit emit."""
    orig_hermes = _inject_hermes(_TOOL_NAMES)
    captured: list[dict[str, Any]] = []
    orig_fn, sigs_mod = _patch_write_audit_row(captured)
    try:
        aggregator = _MockAggregator({"hermes": _MockSession(_TOOL_NAMES)})
        lsc = _MockLSC()
        report = await detect_drift(aggregator, lsc)
        assert report.inconclusive is False, f"expected clean, got inconclusive: {report}"
        assert report.missing_reexports == [], f"unexpected missing: {report.missing_reexports}"
        assert report.stale_reexports == [], f"unexpected stale: {report.stale_reexports}"
        assert captured == [], f"_write_audit_row called unexpectedly: {captured}"
    finally:
        _restore_hermes(orig_hermes)
        _restore_write_audit_row(orig_fn, sigs_mod)
    print("  Cell 1 PASS — no drift, no audit emit")


async def _cell_2_missing_reexport() -> None:
    """Cell 2 — Hermes added NEW_TOOL Argus doesn't re-export → drift alert."""
    orig_hermes = _inject_hermes(_TOOL_NAMES)
    captured: list[dict[str, Any]] = []
    orig_fn, sigs_mod = _patch_write_audit_row(captured)
    try:
        hermes_tools = _TOOL_NAMES + ["NEW_TOOL"]
        aggregator = _MockAggregator({"hermes": _MockSession(hermes_tools)})
        lsc = _MockLSC()
        report = await detect_drift(aggregator, lsc)
        assert report.inconclusive is False
        assert report.missing_reexports == ["NEW_TOOL"], f"got: {report.missing_reexports}"
        assert report.stale_reexports == []
        assert len(captured) == 1, f"expected 1 audit call, got {len(captured)}"
        row = captured[0]
        assert row.get("agent_id") == "pm-argus", f"agent_id wrong: {row}"
        assert row.get("actor_role") == "PM", f"actor_role wrong: {row}"
        assert row.get("event_type") == "drift_detected", f"event_type wrong: {row}"
        assert lsc.invalidate_called, "_invalidate_cache not called on drift"
    finally:
        _restore_hermes(orig_hermes)
        _restore_write_audit_row(orig_fn, sigs_mod)
    print("  Cell 2 PASS — missing_reexports=['NEW_TOOL'], audit emitted")


async def _cell_3_stale_reexport() -> None:
    """Cell 3 — Hermes dropped a tool Argus expects → stale drift alert."""
    orig_hermes = _inject_hermes(_TOOL_NAMES)
    captured: list[dict[str, Any]] = []
    orig_fn, sigs_mod = _patch_write_audit_row(captured)
    try:
        # Hermes dropped the last tool in _TOOL_NAMES; compute what Argus still expects
        hermes_tools = _TOOL_NAMES[:-1]
        stale_expected = sorted(set(_TOOL_NAMES) - set(hermes_tools))
        aggregator = _MockAggregator({"hermes": _MockSession(hermes_tools)})
        lsc = _MockLSC()
        report = await detect_drift(aggregator, lsc)
        assert report.inconclusive is False
        assert report.stale_reexports == stale_expected, (
            f"got stale={report.stale_reexports}, want {stale_expected}"
        )
        assert report.missing_reexports == []
        assert len(captured) == 1, f"expected audit call, got {len(captured)}"
        assert captured[0].get("event_type") == "drift_detected"
    finally:
        _restore_hermes(orig_hermes)
        _restore_write_audit_row(orig_fn, sigs_mod)
    print("  Cell 3 PASS — stale_reexports detected, audit emitted")


async def _cell_4_inconclusive_missing_session() -> None:
    """Cell 4 — aggregator has no hermes session → INCONCLUSIVE, no audit."""
    orig_hermes = _inject_hermes(_TOOL_NAMES)
    captured: list[dict[str, Any]] = []
    orig_fn, sigs_mod = _patch_write_audit_row(captured)
    try:
        aggregator = _MockAggregator({})  # no "hermes" key
        lsc = _MockLSC()
        report = await detect_drift(aggregator, lsc)
        assert report.inconclusive is True
        assert "aggregator missing hermes session" in report.inconclusive_reason, (
            f"unexpected reason: {report.inconclusive_reason!r}"
        )
        assert captured == [], "_write_audit_row must NOT be called on INCONCLUSIVE"
    finally:
        _restore_hermes(orig_hermes)
        _restore_write_audit_row(orig_fn, sigs_mod)
    print("  Cell 4 PASS — INCONCLUSIVE on missing hermes session, no audit")


async def _cell_5_inconclusive_list_tools_raised() -> None:
    """Cell 5 — list_tools raises → INCONCLUSIVE, no audit."""
    orig_hermes = _inject_hermes(_TOOL_NAMES)
    captured: list[dict[str, Any]] = []
    orig_fn, sigs_mod = _patch_write_audit_row(captured)
    try:
        session = _MockSession([], raise_exc=ConnectionError("MCP transport flap"))
        aggregator = _MockAggregator({"hermes": session})
        lsc = _MockLSC()
        report = await detect_drift(aggregator, lsc)
        assert report.inconclusive is True
        assert captured == [], "_write_audit_row must NOT be called on INCONCLUSIVE"
    finally:
        _restore_hermes(orig_hermes)
        _restore_write_audit_row(orig_fn, sigs_mod)
    print("  Cell 5 PASS — INCONCLUSIVE on list_tools exception, no audit")


async def _cell_6_inconclusive_launch_spec_none() -> None:
    """Cell 6 — get_launch_spec returns None → INCONCLUSIVE, no audit."""
    orig_hermes = _inject_hermes(_TOOL_NAMES)
    captured: list[dict[str, Any]] = []
    orig_fn, sigs_mod = _patch_write_audit_row(captured)
    try:
        aggregator = _MockAggregator({"hermes": _MockSession(_TOOL_NAMES)})
        lsc = _MockLSC(spec=None)

        # Override get_launch_spec to return None
        async def _return_none(version: str = "v1") -> None:
            return None

        lsc.get_launch_spec = _return_none  # type: ignore[method-assign]

        report = await detect_drift(aggregator, lsc)
        assert report.inconclusive is True
        assert "launch_spec parse failed" in report.inconclusive_reason, (
            f"unexpected reason: {report.inconclusive_reason!r}"
        )
        assert captured == [], "_write_audit_row must NOT be called on INCONCLUSIVE"
    finally:
        _restore_hermes(orig_hermes)
        _restore_write_audit_row(orig_fn, sigs_mod)
    print("  Cell 6 PASS — INCONCLUSIVE on LaunchSpec parse-fail, no audit")


async def _cell_7_token_scrub_in_inconclusive_reason() -> None:
    """Cell 7 — list_tools raises with token in message → reason is scrubbed."""
    orig_hermes = _inject_hermes(_TOOL_NAMES)
    captured: list[dict[str, Any]] = []
    orig_fn, sigs_mod = _patch_write_audit_row(captured)
    try:
        exc_msg = "config error: ORCHESTRATOR_REG_TOKEN=secret-token-bytes-xyz"
        session = _MockSession([], raise_exc=RuntimeError(exc_msg))
        aggregator = _MockAggregator({"hermes": session})
        lsc = _MockLSC()
        report = await detect_drift(aggregator, lsc)
        assert report.inconclusive is True
        assert "<REDACTED>" in report.inconclusive_reason, (
            f"<REDACTED> not found in reason: {report.inconclusive_reason!r}"
        )
        assert "secret-token-bytes-xyz" not in report.inconclusive_reason, (
            f"raw token bytes leaked into reason: {report.inconclusive_reason!r}"
        )
    finally:
        _restore_hermes(orig_hermes)
        _restore_write_audit_row(orig_fn, sigs_mod)
    print("  Cell 7 PASS — token scrubbed from inconclusive_reason")


def _cell_8_ceo_precision_introspection() -> None:
    """Cell 8 — CEO §13 precision: _emit_drift_audit uses agent_id= not actual_sender=."""
    src = inspect.getsource(_emit_drift_audit)
    assert "agent_id=" in src, (
        "PRECISION VIOLATION: _emit_drift_audit must use agent_id= kwarg"
    )
    assert "actual_sender=" not in src, (
        "PRECISION VIOLATION: _emit_drift_audit must NOT use actual_sender= (not a real kwarg)"
    )
    print("  Cell 8 PASS — CEO §13 precision: agent_id= present, actual_sender= absent")


# ── Runner ────────────────────────────────────────────────────────────────────


async def _run_all_cells() -> None:
    await _cell_1_no_drift()
    await _cell_2_missing_reexport()
    await _cell_3_stale_reexport()
    await _cell_4_inconclusive_missing_session()
    await _cell_5_inconclusive_list_tools_raised()
    await _cell_6_inconclusive_launch_spec_none()
    await _cell_7_token_scrub_in_inconclusive_reason()
    _cell_8_ceo_precision_introspection()


if __name__ == "__main__":
    asyncio.run(_run_all_cells())
    print("=== drift_detector smoke: 8/8 PASS ===")
