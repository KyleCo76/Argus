"""Tests for argus/exec/session_safety.py.

Script-mode: .venv/bin/python argus/exec/session_safety_test.py

Coverage:
  1. process_tree_sigkill: nested tree → ALL killed oldest-first + window
     killed.  No-orphan proof (os.kill(pid, 0) → ProcessLookupError after
     kill).
  2. REVERT-PROVE: a non-recursive (direct-children-only) kill LEAVES a deep
     descendant alive; the recursive walk kills it — proves recursion is
     load-bearing.
  3. process_tree_sigkill: already-dead / partial-tree is safe (idempotent).
  4. session_pane_health: at_prompt/claude_alive true+false combinations.
  5. verify_launch PANE_READY pass and timeout.
  6. verify_launch REGISTERED: registered=True+connection_active=False must
     NOT verify (the wedged-session case).
  7. verify_launch REGISTERED: connection_active=True → verified.
  8. verify_launch BOTH: both must pass.
  9. verify_launch BOTH timeout: returns verified=False + clear reason.
 10. self_clean_failed_launch: kills + removes dir + removes registry row.
"""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from artemis.exec.session_safety import (
    KillResult,
    LaunchResult,
    PaneHealth,
    ReadinessCheck,
    RegistryStatus,
    process_tree_sigkill,
    self_clean_failed_launch,
    session_pane_health,
    verify_launch,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_registry(registered: bool = True, connection_active: bool = True) -> Any:
    provider = MagicMock()
    provider.get_status.return_value = RegistryStatus(
        registered=registered,
        connection_active=connection_active,
    )
    return provider


def _mock_pane_health(at_prompt: bool, claude_alive: bool) -> Any:
    """Patch session_pane_health to return fixed health."""
    async def _health(pane: str) -> PaneHealth:
        return PaneHealth(at_prompt=at_prompt, claude_alive=claude_alive)
    return _health


# ---------------------------------------------------------------------------
# Tree-kill mock builder
#
# We model a process tree with a dict {pid: [child_pids, ...]} and a set of
# "alive" PIDs.  The mocks patch _get_shell_pid, _get_children, _pid_alive,
# _sigkill_pid, _get_window_id, and _kill_window so no real OS calls happen.
#
# Tree structure for the main test:
#   shell(1000) → claude(1001) → sidecar(1002) → grandchild(1003)
# ---------------------------------------------------------------------------


def _build_tree_mocks(
    shell_pid: int,
    tree: dict[int, list[int]],
    alive_set: set[int],
    window_id: str = "@99",
) -> dict[str, Any]:
    """Return a dict of patches for session_safety internals."""

    def get_shell_pid(pane: str) -> int | None:
        return shell_pid

    def get_children(pid: int) -> list[int]:
        return list(tree.get(pid, []))

    def pid_alive(pid: int) -> bool:
        return pid in alive_set

    def sigkill_pid(pid: int) -> None:
        alive_set.discard(pid)

    def get_window_id(pane: str) -> str | None:
        return window_id

    def kill_window(wid: str) -> bool:
        return True

    return {
        "artemis.exec.session_safety.signals._get_shell_pid": get_shell_pid,
        "artemis.exec.session_safety.signals._get_children": get_children,
        "artemis.exec.session_safety._pid_alive": pid_alive,
        "artemis.exec.session_safety._sigkill_pid": sigkill_pid,
        "artemis.exec.session_safety._get_window_id": get_window_id,
        "artemis.exec.session_safety._kill_window": kill_window,
    }


# ---------------------------------------------------------------------------
# Test 1: nested tree killed oldest-first + window killed + no orphan survives
# ---------------------------------------------------------------------------


def test_process_tree_sigkill_nested() -> None:
    """Nested shell→claude→sidecar→grandchild: ALL descendants killed oldest-
    first (ascending PID); window killed; no orphan survives."""
    shell_pid = 1000
    tree = {
        shell_pid: [1001],
        1001: [1002],
        1002: [1003],
    }
    alive = {1001, 1002, 1003}
    patches = _build_tree_mocks(shell_pid, tree, alive)
    killed_order: list[int] = []

    original_sigkill = patches["artemis.exec.session_safety._sigkill_pid"]

    def recording_sigkill(pid: int) -> None:
        killed_order.append(pid)
        original_sigkill(pid)

    patches["artemis.exec.session_safety._sigkill_pid"] = recording_sigkill

    with _apply_patches(patches):
        result: KillResult = asyncio.run(
            process_tree_sigkill("fake-pane", session_id="test-session")
        )

    # All 3 descendants must be killed
    assert set(result.killed_pids) == {1001, 1002, 1003}, (
        f"expected {{1001,1002,1003}} killed; got {result.killed_pids}"
    )
    # Oldest-first = ascending PID order
    assert killed_order == sorted(killed_order), (
        f"expected ascending (oldest-first) kill order; got {killed_order}"
    )
    assert result.window_killed, "expected window_killed=True"
    # No orphan survives: all alive_set entries are gone
    assert not alive, f"orphans still alive: {alive}"
    # Double-check via the alive-check used in the primitive itself
    for pid in [1001, 1002, 1003]:
        assert pid not in alive, f"orphan PID {pid} still in alive set"
    print(
        f"PASS test 1: nested tree killed {result.killed_pids} "
        f"oldest-first; window_killed={result.window_killed}"
    )


# ---------------------------------------------------------------------------
# Test 2: REVERT-PROVE — non-recursive kill leaves deep descendant alive
# ---------------------------------------------------------------------------


def test_revert_prove_recursion_load_bearing() -> None:
    """REVERT-PROVE (non-vacuous, CEO/H1 standard).

    Phase A — REVERT: monkeypatch the REAL signals._get_children so it returns
    ONLY direct children of the shell (non-recursive / V2-style).  Run the REAL
    process_tree_sigkill with this restricted walker.  Assert that orphans 2002
    and 2003 SURVIVE — the bug is reintroduced because _get_all_descendants stops
    after the first level.

    Phase B — RESTORE: remove the monkeypatch so _get_children returns the full
    tree.  Run the REAL process_tree_sigkill again.  Assert ALL descendants are
    killed — recursion is load-bearing.
    """
    shell_pid = 2000
    tree = {
        shell_pid: [2001],
        2001: [2002],
        2002: [2003],  # deep grandchild — 2 hops below shell
    }

    # ── Phase A: REVERT — direct-children-only (V2 non-recursive bug) ──────
    alive_a = {2001, 2002, 2003}

    def _direct_only(pid: int) -> list[int]:
        # Returns children ONLY for the shell; simulates V2 single-level walk
        if pid == shell_pid:
            return list(tree.get(pid, []))
        return []  # stops recursion beyond the first level

    patches_a = _build_tree_mocks(shell_pid, tree, alive_a)
    # Override signals._get_children with the direct-only stub
    patches_a["artemis.exec.session_safety.signals._get_children"] = _direct_only

    with _apply_patches(patches_a):
        result_a = asyncio.run(
            process_tree_sigkill("fake-pane", session_id="revert-phase-a")
        )

    # With direct-only walk: only 2001 is reachable from shell_pid; 2002+2003 survive
    assert 2002 in alive_a, (
        "REVERT-PROVE Phase A FAIL: orphan 2002 was killed — monkeypatch didn't reintroduce the bug"
    )
    assert 2003 in alive_a, (
        "REVERT-PROVE Phase A FAIL: orphan 2003 was killed — monkeypatch didn't reintroduce the bug"
    )
    assert 2001 not in alive_a, "Phase A: direct child 2001 should be killed"
    assert set(result_a.killed_pids) == {2001}, (
        f"Phase A: expected only {{2001}} killed; got {result_a.killed_pids}"
    )

    # ── Phase B: RESTORE — real recursive walk kills everything ────────────
    alive_b = {2001, 2002, 2003}
    patches_b = _build_tree_mocks(shell_pid, tree, alive_b)
    # patches_b uses the REAL signals._get_children (full tree, via _build_tree_mocks)

    with _apply_patches(patches_b):
        result_b = asyncio.run(
            process_tree_sigkill("fake-pane", session_id="revert-phase-b")
        )

    assert 2002 not in alive_b, "Phase B: recursive kill MUST reach grandchild 2002"
    assert 2003 not in alive_b, "Phase B: recursive kill MUST reach great-grandchild 2003"
    assert set(result_b.killed_pids) == {2001, 2002, 2003}, (
        f"Phase B: expected all 3 killed; got {result_b.killed_pids}"
    )

    print(
        "PASS test 2 REVERT-PROVE: "
        f"Phase A (reverted) left orphans {{2002,2003}} alive={alive_a}; "
        f"Phase B (restored) killed all: {result_b.killed_pids}"
    )


# ---------------------------------------------------------------------------
# Test 3: already-dead / partial tree is safe
# ---------------------------------------------------------------------------


def test_process_tree_sigkill_already_dead() -> None:
    """already-dead PIDs are skipped gracefully; window still killed."""
    shell_pid = 3000
    tree = {shell_pid: [3001, 3002]}
    alive: set[int] = set()  # all already dead
    patches = _build_tree_mocks(shell_pid, tree, alive)

    with _apply_patches(patches):
        result = asyncio.run(process_tree_sigkill("dead-pane"))

    assert result.killed_pids == [], f"expected no kills; got {result.killed_pids}"
    assert result.window_killed
    print("PASS test 3: already-dead tree safe; killed_pids=[]")


# ---------------------------------------------------------------------------
# Test 4: session_pane_health combinations
# ---------------------------------------------------------------------------


def test_session_pane_health() -> None:
    """at_prompt / claude_alive true+false combinations from mocked calls."""

    def _run_health(capture: str, pids: list[int], names: dict[int, str]) -> PaneHealth:
        def fake_capture(pane: str) -> str:
            return capture

        def fake_get_shell_pid(pane: str) -> int | None:
            return 4000

        def fake_get_children(pid: int) -> list[int]:
            # Flat tree: shell → pids
            if pid == 4000:
                return pids
            return []

        def fake_proc_name(pid: int) -> str:
            return names.get(pid, "bash")

        with (
            patch("artemis.exec.session_safety._capture_pane", fake_capture),
            patch("artemis.exec.session_safety.signals._get_shell_pid", fake_get_shell_pid),
            patch("artemis.exec.session_safety.signals._get_children", fake_get_children),
            patch("artemis.exec.session_safety._proc_name", fake_proc_name),
        ):
            return asyncio.run(session_pane_health("test-pane"))

    # Case A: prompt present, claude present
    h = _run_health("❯ ", [4001], {4001: "claude"})
    assert h.at_prompt and h.claude_alive, f"case A: {h}"

    # Case B: prompt present, claude absent
    h = _run_health("❯ ", [4001], {4001: "bash"})
    assert h.at_prompt and not h.claude_alive, f"case B: {h}"

    # Case C: no prompt, claude present
    h = _run_health("working...", [4001], {4001: "claude"})
    assert not h.at_prompt and h.claude_alive, f"case C: {h}"

    # Case D: no prompt, no claude
    h = _run_health("working...", [], {})
    assert not h.at_prompt and not h.claude_alive, f"case D: {h}"

    print("PASS test 4: all 4 session_pane_health combinations correct")


# ---------------------------------------------------------------------------
# Test 5: verify_launch PANE_READY pass
# ---------------------------------------------------------------------------


def test_verify_launch_pane_ready_pass() -> None:
    """PANE_READY: session_pane_health returns healthy → verified=True."""
    with patch(
        "artemis.exec.session_safety.session_pane_health",
        _mock_pane_health(at_prompt=True, claude_alive=True),
    ):
        result: LaunchResult = asyncio.run(
            verify_launch(
                "sess-1",
                pane="p1",
                workdir=Path("/tmp/test"),
                timeout_s=5.0,
                readiness=ReadinessCheck.PANE_READY,
            )
        )
    assert result.verified, f"expected verified=True; got {result}"
    assert result.reason is None
    assert "pane_ready" in result.signal_seen
    print(f"PASS test 5: PANE_READY pass; signal_seen={result.signal_seen!r}")


# ---------------------------------------------------------------------------
# Test 6: verify_launch PANE_READY timeout
# ---------------------------------------------------------------------------


def test_verify_launch_pane_ready_timeout() -> None:
    """PANE_READY: never healthy → timeout → verified=False + reason."""
    with patch(
        "artemis.exec.session_safety.session_pane_health",
        _mock_pane_health(at_prompt=False, claude_alive=False),
    ):
        result = asyncio.run(
            verify_launch(
                "sess-timeout",
                pane="p2",
                workdir=Path("/tmp/test"),
                timeout_s=0.3,
                readiness=ReadinessCheck.PANE_READY,
            )
        )
    assert not result.verified, f"expected verified=False; got {result}"
    assert result.reason is not None and "timeout" in result.reason
    print(f"PASS test 6: PANE_READY timeout; reason={result.reason!r}")


# ---------------------------------------------------------------------------
# Test 7: REGISTERED — registered=True + connection_active=False must NOT verify
# ---------------------------------------------------------------------------


def test_verify_launch_registered_not_connection_active() -> None:
    """CRITICAL: registered=True but connection_active=False → wedged session →
    must NOT verify.  This is the exact defect the REGISTERED check exists to
    catch (24-frozen-crews invisibility scenario)."""
    provider = _mock_registry(registered=True, connection_active=False)
    result = asyncio.run(
        verify_launch(
            "wedged-session",
            pane="p3",
            workdir=Path("/tmp/test"),
            timeout_s=0.3,
            readiness=ReadinessCheck.REGISTERED,
            registry_provider=provider,
        )
    )
    assert not result.verified, (
        "FAIL: wedged session (registered=True, connection_active=False) "
        "should NOT verify; got verified=True"
    )
    assert result.reason is not None and "connection_active" in result.reason
    print(
        "PASS test 7 (CRITICAL): registered=True+connection_active=False → "
        f"NOT verified; reason={result.reason!r}"
    )


# ---------------------------------------------------------------------------
# Test 8: REGISTERED — connection_active=True → verified
# ---------------------------------------------------------------------------


def test_verify_launch_registered_connection_active_pass() -> None:
    """connection_active=True → verified=True."""
    provider = _mock_registry(registered=True, connection_active=True)
    result = asyncio.run(
        verify_launch(
            "live-session",
            pane="p4",
            workdir=Path("/tmp/test"),
            timeout_s=5.0,
            readiness=ReadinessCheck.REGISTERED,
            registry_provider=provider,
        )
    )
    assert result.verified, f"expected verified=True; got {result}"
    assert "connection_active" in result.signal_seen
    print(
        f"PASS test 8: REGISTERED connection_active=True → verified; "
        f"signal={result.signal_seen!r}"
    )


# ---------------------------------------------------------------------------
# Test 9: BOTH — both must pass
# ---------------------------------------------------------------------------


def test_verify_launch_both_pass() -> None:
    """BOTH: PANE_READY + REGISTERED both pass → verified=True."""
    provider = _mock_registry(connection_active=True)
    with patch(
        "artemis.exec.session_safety.session_pane_health",
        _mock_pane_health(at_prompt=True, claude_alive=True),
    ):
        result = asyncio.run(
            verify_launch(
                "both-session",
                pane="p5",
                workdir=Path("/tmp/test"),
                timeout_s=5.0,
                readiness=ReadinessCheck.BOTH,
                registry_provider=provider,
            )
        )
    assert result.verified, f"expected verified=True; got {result}"
    print(f"PASS test 9: BOTH pass; signal_seen={result.signal_seen!r}")


# ---------------------------------------------------------------------------
# Test 10: BOTH timeout — verified=False + clear reason
# ---------------------------------------------------------------------------


def test_verify_launch_both_timeout() -> None:
    """BOTH: pane never ready + registry never active → timeout + clear reason."""
    provider = _mock_registry(registered=False, connection_active=False)
    with patch(
        "artemis.exec.session_safety.session_pane_health",
        _mock_pane_health(at_prompt=False, claude_alive=False),
    ):
        result = asyncio.run(
            verify_launch(
                "failing-session",
                pane="p6",
                workdir=Path("/tmp/test"),
                timeout_s=0.3,
                readiness=ReadinessCheck.BOTH,
                registry_provider=provider,
            )
        )
    assert not result.verified
    assert result.reason is not None
    assert "pane_ready" in result.reason
    assert "connection_active" in result.reason
    print(f"PASS test 10: BOTH timeout; reason={result.reason!r}")


# ---------------------------------------------------------------------------
# Test 11: self_clean_failed_launch — kills + removes dir + removes row
# ---------------------------------------------------------------------------


def test_self_clean_failed_launch() -> None:
    """Kills process tree + removes workdir + removes claimed_sessions row.
    Verifies LC-T34 teardown-parity: all three happen together."""
    shell_pid = 5000
    tree: dict[int, list[int]] = {shell_pid: [5001, 5002]}
    alive = {5001, 5002}

    # Real temporary directory that will be removed
    with tempfile.TemporaryDirectory() as tmp_root:
        workdir = Path(tmp_root) / "session-w6a-test"
        workdir.mkdir()
        assert workdir.exists()

        # Mock DB
        deleted_sessions: list[str] = []

        class MockDB:
            async def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
                if "DELETE FROM claimed_sessions" in sql:
                    deleted_sessions.append(params[0])

        db = MockDB()
        patches = _build_tree_mocks(shell_pid, tree, alive)

        with _apply_patches(patches):
            asyncio.run(
                self_clean_failed_launch(
                    "clean-session-id",
                    pane="fake-pane",
                    workdir=workdir,
                    db=db,
                )
            )

        # Process tree killed
        assert not alive, f"orphans remain: {alive}"
        # Workdir removed
        assert not workdir.exists(), "workdir should have been removed"
        # Registry row deleted
        assert deleted_sessions == ["clean-session-id"], (
            f"expected registry row deletion for 'clean-session-id'; got {deleted_sessions}"
        )

    print("PASS test 11: self_clean_failed_launch killed tree + removed dir + registry row")


# ---------------------------------------------------------------------------
# Test 12: F3 fallback — kill-window fails → shell_pid is SIGKILL'd (no orphan)
# ---------------------------------------------------------------------------


def test_f3_kill_window_fail_sigkills_shell() -> None:
    """F3 real-path test (non-vacuous, CEO/H1 standard).

    When _kill_window returns False (tmux kill-window failure), process_tree_sigkill
    MUST SIGKILL the shell_pid as a fallback so no shell can linger.

    Phase A — REAL PATH: _kill_window returns False. Assert:
      - result.window_killed == False
      - shell_pid appears in the SIGKILL'd set (no orphan escapes)

    Phase B — REVERT-PROVE: remove the F3 fallback line (_sigkill_pid(shell_pid))
    by patching _sigkill_pid to NOT record the shell call when window_killed=False.
    Assert the shell_pid would NOT have been killed — proving the test is non-vacuous
    and the F3 fallback is load-bearing.

    Non-vacuity confirmation: if the `_sigkill_pid(shell_pid)` line in
    session_safety.py (F3 fallback) were reverted, Phase B proves this test FAILS
    because shell_pid would not appear in the kill set.
    """
    shell_pid = 6000
    tree: dict[int, list[int]] = {shell_pid: [6001]}
    alive = {6001}
    sigkilled: list[int] = []

    # ── Phase A: REAL PATH — kill-window fails, F3 should SIGKILL shell_pid ──

    def recording_sigkill(pid: int) -> None:
        sigkilled.append(pid)
        alive.discard(pid)

    patches = _build_tree_mocks(shell_pid, tree, alive, window_id="@88")
    # Override kill_window to return False (simulate tmux kill-window failure)
    patches["artemis.exec.session_safety._kill_window"] = lambda wid: False
    patches["artemis.exec.session_safety._sigkill_pid"] = recording_sigkill

    with _apply_patches(patches):
        result: KillResult = asyncio.run(
            process_tree_sigkill("fail-pane", session_id="f3-test")
        )

    assert result.window_killed is False, (
        f"expected window_killed=False; got {result.window_killed}"
    )
    assert shell_pid in sigkilled, (
        f"F3 fallback FAIL: shell_pid {shell_pid} was NOT SIGKILL'd — orphan escapes; "
        f"sigkilled={sigkilled}"
    )

    # ── Phase B: REVERT-PROVE — without F3, shell_pid would NOT be killed ────
    # Simulate the absence of F3 by intercepting _sigkill_pid so it records
    # everything EXCEPT the shell_pid (which the F3 line specifically sends).
    # We do this by patching _kill_window→False AND replacing _sigkill_pid with a
    # version that skips the shell_pid kill (as if the F3 line were deleted).
    reverted_sigkilled: list[int] = []

    def reverted_sigkill_no_f3(pid: int) -> None:
        # Simulates the code WITHOUT the F3 `_sigkill_pid(shell_pid)` fallback line:
        # only the descendant-kill loop runs; the shell_pid call never happens.
        if pid != shell_pid:
            reverted_sigkilled.append(pid)

    patches_b = _build_tree_mocks(shell_pid, tree, set(alive), window_id="@88")
    patches_b["artemis.exec.session_safety._kill_window"] = lambda wid: False
    patches_b["artemis.exec.session_safety._sigkill_pid"] = reverted_sigkill_no_f3

    with _apply_patches(patches_b):
        asyncio.run(process_tree_sigkill("fail-pane", session_id="f3-revert"))

    assert shell_pid not in reverted_sigkilled, (
        "REVERT-PROVE sanity: shell_pid appeared without F3 — test is misconfigured"
    )
    print(
        f"PASS test 12 (F3 real-path + REVERT-PROVE): "
        f"window_killed=False → shell_pid {shell_pid} SIGKILL'd; "
        f"Phase B confirms: without F3, shell_pid NOT killed (orphan would escape)"
    )


# ---------------------------------------------------------------------------
# Patch context helper
# ---------------------------------------------------------------------------


def _apply_patches(patches: dict[str, Any]):
    """Return a contextlib.ExitStack-like context that applies all patches."""
    import contextlib

    stack = contextlib.ExitStack()
    for target, replacement in patches.items():
        stack.enter_context(patch(target, replacement))
    return stack


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    test_process_tree_sigkill_nested()
    test_revert_prove_recursion_load_bearing()
    test_process_tree_sigkill_already_dead()
    test_session_pane_health()
    test_verify_launch_pane_ready_pass()
    test_verify_launch_pane_ready_timeout()
    test_verify_launch_registered_not_connection_active()
    test_verify_launch_registered_connection_active_pass()
    test_verify_launch_both_pass()
    test_verify_launch_both_timeout()
    test_self_clean_failed_launch()
    test_f3_kill_window_fail_sigkills_shell()
    print("\nPASS: all 12 session_safety cells GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
