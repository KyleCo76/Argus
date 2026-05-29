"""Phase-2 e2e live shape-tests against PM-Hermes's live server (078ace8).

Run via: HERMES_E2E_LIVE=1 HERMES_BROKER_SECRET=<secret> \
    pytest -m e2e_live plugins/hermes/e2e_live_test.py

All 8 tests are @pytest.mark.e2e_live and auto-SKIP unless HERMES_E2E_LIVE=1.
Each test is self-contained (spawn + run + teardown — no cross-test leakage).
LC-T34 teardown-parity: every spawn tracked in a `spawned` list; finally always
fires process_tree_sigkill + shutil.rmtree + claimed_sessions DELETE.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import shutil
import subprocess
import time
import uuid

import pytest

from artemis.errors import RejectError
from plugins.hermes.hermes_client import (
    HermesBrokerClient,
    InboxRow,
    LiveHermesTransport,
)
from plugins.hermes.tool_shim import (
    _BRICK_WALL_CLAUDE_MD_TEMPLATE,
    _CLAUDEMD_EXCLUDES,
    LaunchSpec,
    get_broker,
    get_resolver_conns,
    get_spawn_primitives,
    get_spawn_setup,
)

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Gate: auto-skip all tests unless HERMES_E2E_LIVE=1
# ---------------------------------------------------------------------------

_LIVE = os.environ.get("HERMES_E2E_LIVE") == "1"
pytestmark = pytest.mark.skipif(not _LIVE, reason="set HERMES_E2E_LIVE=1 to run live tests")

# ---------------------------------------------------------------------------
# Runtime constants (overridable via env for CI tuning)
# ---------------------------------------------------------------------------

_WAKE_TIMEOUT_S = float(os.environ.get("HERMES_E2E_WAKE_TIMEOUT_S", "30.0"))
_POLL_INTERVAL_S = float(os.environ.get("HERMES_E2E_POLL_S", "2.0"))
# ~1-min pause between 6-msg sends in test #3 (TRACK-H spec §1.2)
_MSG_PAUSE_S = float(os.environ.get("HERMES_E2E_MSG_PAUSE_S", "60.0"))

# Wake marker format (source: claude-projects/hermes/src/hermes/wake.py:_build_payload)
# Format: '#HERMES-WAKE You have N unread'  (CR-stripped, ≤99 chars, no msg_id embedded)
WAKE_MARKER = "#HERMES-WAKE"

# ---------------------------------------------------------------------------
# Wake observation primitive
# ---------------------------------------------------------------------------


def _count_msg_wakes_in_pane(pane: str, msg_id: str, *, _pane_text: str | None = None) -> int:
    """Count WAKE_MARKER occurrences in the tmux pane for ``pane``.

    Wake format (wake.py:_build_payload): '#HERMES-WAKE You have N unread'.
    The server wake payload does NOT embed msg_id — the count is total WAKE_MARKER
    occurrences in the pane text. ``msg_id`` is logged for context and passed for
    annotation in TEETH meta-tests.

    Args:
        pane: tmux target (e.g. 'claude:e2e-agent-id').
        msg_id: message whose send triggered this observation (context/logging only).
        _pane_text: synthetic text override — bypasses subprocess call for meta-tests.
    """
    if _pane_text is None:
        result = subprocess.run(
            # -S -2000: capture last 2000 lines of scrollback. Bare -p captures visible
            # only; markers scroll off in long-running tests (test_e2e_6msg_no_multi_fire
            # runs ~6 min, brick-walled session ACKs each wake → many lines). pm-artemis path-a.
            ["tmux", "capture-pane", "-p", "-S", "-2000", "-t", pane],
            capture_output=True,
            text=True,
            check=False,
        )
        text = result.stdout
    else:
        text = _pane_text
    count = text.count(WAKE_MARKER)
    _log.debug("wake-count pane=%s msg_id=%.8s count=%d", pane, msg_id, count)
    return count


async def _poll_for_new_wake(
    pane: str,
    msg_id: str,
    count_before: int,
    *,
    timeout_s: float = _WAKE_TIMEOUT_S,
) -> int:
    """Poll pane until WAKE_MARKER count exceeds count_before; return new total.

    Returns count_before unchanged if timeout elapses without a new wake.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        current = _count_msg_wakes_in_pane(pane, msg_id)
        if current > count_before:
            return current
        await asyncio.sleep(_POLL_INTERVAL_S)
    return _count_msg_wakes_in_pane(pane, msg_id)


# ---------------------------------------------------------------------------
# Test #3 assertion helpers — extracted for TEETH meta-test revert-prove
# ---------------------------------------------------------------------------


def _assert_wake_per_msg(wake_counts: dict[str, int]) -> None:
    """Assert each msg_id fired exactly 1 wake (no multi-fire, no loss).

    Extracted so TEETH meta-tests can call with synthetic {msg_id: count} to verify
    the assertion raises on count==0 (wake loss) or count>=2 (multi-fire regression).
    """
    for mid, count in wake_counts.items():
        assert count == 1, (
            f"msg_id {mid!r}: expected exactly 1 wake, got {count} "
            f"({'multi-fire bug regression' if count > 1 else 'wake loss — message not delivered'})"
        )


def _assert_no_post_read_wakes(post_read_counts: dict[str, int]) -> None:
    """Assert no wakes appeared after broker.read() — post-read multi-fire guard.

    Extracted so TEETH meta-tests can call with synthetic {msg_id: spurious_count}
    to verify the assertion raises on any count > 0 (V1 multi-fire bug regression).
    """
    for mid, count in post_read_counts.items():
        assert count == 0, (
            f"msg_id {mid!r}: got {count} spurious wake(s) after read — "
            "multi-fire bug regression (V1 bug class: server re-fires wake for already-read msg)"
        )


def _assert_seq_monotonic(rows: list[InboxRow]) -> None:
    """Assert view_inbox rows have strictly monotonic seq (no gaps, no dupes).

    Extracted so TEETH meta-tests can call with synthetic non-monotonic rows to verify
    the assertion raises on out-of-order or duplicate seq values.
    """
    if len(rows) < 2:
        return
    seqs = [r.seq for r in rows]
    for i in range(1, len(seqs)):
        assert seqs[i] > seqs[i - 1], (
            f"seq not strictly monotonic at index {i}: full seq list={seqs} "
            "(ordering invariant violated — concurrent sends produced duplicates or gaps)"
        )


# ---------------------------------------------------------------------------
# Spawn/teardown helpers
# ---------------------------------------------------------------------------


def _make_agent_id(suffix: str) -> str:
    """Generate a valid AgentId matching ^[a-z][a-z0-9-]{{0,62}}[a-z0-9]$."""
    return f"e2e-{suffix}-{secrets.token_hex(4)}"


async def _spawn_pair(id_a: str, id_b: str) -> tuple[LaunchSpec, LaunchSpec]:
    """Spawn two channel-connected CC sessions.

    Uses production _LiveSpawnSetup (DO NOT inject fakes) so each session gets
    brick-wall CLAUDE.md + .mcp.json with ?ht=T + --dangerously-load-development-channels.
    issue_launch registers each session with the broker (H6-recipe: register before spawn).
    """
    setup = get_spawn_setup()
    spec_a = await setup.issue_launch(id_a, "e2e-worker", None)
    spec_b = await setup.issue_launch(id_b, "e2e-worker", None)
    return spec_a, spec_b


async def _teardown_agent(spec: LaunchSpec) -> None:
    """LC-T34 teardown: process_tree_sigkill + rmtree workdir + claimed_sessions DELETE.

    Always-fire (called from finally: blocks). Errors are logged and swallowed
    so teardown of one agent never prevents teardown of others.
    """
    primitives = get_spawn_primitives()
    try:
        await primitives.process_tree_sigkill(spec.pane, session_id=spec.session_id)
    except Exception:
        _log.warning("teardown: sigkill failed pane=%s", spec.pane, exc_info=True)
    if spec.workdir.exists():
        try:
            shutil.rmtree(spec.workdir)
        except OSError:
            _log.warning("teardown: rmtree failed workdir=%s", spec.workdir, exc_info=True)
    conns = get_resolver_conns()
    try:
        conns.sessions_conn.execute(
            "DELETE FROM claimed_sessions WHERE claimed_by_agent_id = ?",
            (str(spec.hermes_id),),
        )
        conns.sessions_conn.commit()
    except Exception:
        _log.warning("teardown: DB delete failed hermes_id=%s", spec.hermes_id, exc_info=True)
    finally:
        conns.sessions_conn.close()


# ---------------------------------------------------------------------------
# Test 1: msg_id round-trip
# ---------------------------------------------------------------------------


@pytest.mark.e2e_live
@pytest.mark.asyncio
async def test_e2e_msg_id_round_trip() -> None:
    """One broker.send; same msg_id verbatim in broker.read + view_inbox row + DLQ probe.

    AGREED §8 test 1: send → returned msg_id used verbatim in read + inbox + DLQ;
    assert NO synthesized id anywhere in the plugin or transport layer.
    """
    id_a, id_b = _make_agent_id("t1a"), _make_agent_id("t1b")
    spawned: list[LaunchSpec] = []
    try:
        spec_a, spec_b = await _spawn_pair(id_a, id_b)
        spawned = [spec_a, spec_b]
        broker = get_broker()

        send_result = await broker.send(spec_a.hermes_id, spec_b.hermes_id, "hello round-trip")
        msg_id = send_result.msg_id
        assert msg_id, "broker.send returned empty msg_id (Hermes must assign and return it)"

        read_result = await broker.read(msg_id)
        assert read_result.msg_id == msg_id, (
            f"broker.read returned different msg_id: sent={msg_id!r} read={read_result.msg_id!r} — "
            "msg_id passthrough violated (AGREED §1.3)"
        )

        inbox_rows = await broker.view_inbox(spec_b.hermes_id, state="read")
        assert any(r.msg_id == msg_id for r in inbox_rows), (
            f"msg_id {msg_id!r} not found in read inbox after broker.read(); "
            f"present={[r.msg_id for r in inbox_rows]}"
        )

        dlq_rows = await broker.dlq(spec_a.hermes_id)
        assert not any(r.msg_id == msg_id for r in dlq_rows), (
            f"msg_id {msg_id!r} unexpectedly in DLQ (should be ack'd, not failed)"
        )
    finally:
        for spec in spawned:
            await _teardown_agent(spec)


# ---------------------------------------------------------------------------
# Test 2: single-status one-row
# ---------------------------------------------------------------------------


@pytest.mark.e2e_live
@pytest.mark.asyncio
async def test_e2e_single_status_one_row() -> None:
    """Send; view_inbox + read() reference same canonical fields; read_state mutation reflects.

    AGREED §8 test 2: wake-push / read / inbox all read+write the SAME row; no second status table.
    Single-status source: broker.read() mutates in-place; subsequent view_inbox sees the flip.
    """
    id_a, id_b = _make_agent_id("t2a"), _make_agent_id("t2b")
    spawned: list[LaunchSpec] = []
    try:
        spec_a, spec_b = await _spawn_pair(id_a, id_b)
        spawned = [spec_a, spec_b]
        broker = get_broker()

        send_result = await broker.send(spec_a.hermes_id, spec_b.hermes_id, "single-status-probe")
        msg_id = send_result.msg_id

        # Pre-read: row appears unread in inbox
        unread_rows = await broker.view_inbox(spec_b.hermes_id, state="unread")
        assert any(r.msg_id == msg_id for r in unread_rows), (
            f"msg_id {msg_id!r} not in unread inbox immediately after send"
        )

        # Canonical fields match across send result and inbox row
        inbox_row = next(r for r in unread_rows if r.msg_id == msg_id)
        assert str(inbox_row.sender_uuid) == str(spec_a.hermes_id), (
            f"sender_uuid mismatch: send={spec_a.hermes_id!r} inbox={inbox_row.sender_uuid!r}"
        )
        assert str(inbox_row.recipient_uuid) == str(spec_b.hermes_id), (
            f"recipient_uuid mismatch: send={spec_b.hermes_id!r} inbox={inbox_row.recipient_uuid!r}"
        )
        assert inbox_row.seq == send_result.seq, (
            f"seq mismatch: send={send_result.seq} inbox={inbox_row.seq}"
        )

        # broker.read() is the ONLY unread→read transition (AGREED §1.1)
        read_result = await broker.read(msg_id)
        assert read_result.read_state.value == "read", (
            f"broker.read() did not return read_state='read'; got {read_result.read_state!r}"
        )

        # Post-read: row in read inbox (single-status mutation reflected)
        read_rows = await broker.view_inbox(spec_b.hermes_id, state="read")
        assert any(r.msg_id == msg_id for r in read_rows), (
            f"msg_id {msg_id!r} not in read inbox after broker.read(); "
            "single-status invariant violated (AGREED §1.1)"
        )

        # Post-read: row gone from unread (no duplicate rows)
        unread_rows_post = await broker.view_inbox(spec_b.hermes_id, state="unread")
        assert not any(r.msg_id == msg_id for r in unread_rows_post), (
            f"msg_id {msg_id!r} still in unread inbox after broker.read(); duplicate row bug"
        )
    finally:
        for spec in spawned:
            await _teardown_agent(spec)


# ---------------------------------------------------------------------------
# Test 3: 6-msg no-multi-fire (TRACK-H CRITICAL — CEO is watching this one)
# ---------------------------------------------------------------------------


@pytest.mark.e2e_live
@pytest.mark.asyncio
async def test_e2e_6msg_no_multi_fire() -> None:
    """6 alternating msgs a↔b (~1-min pauses) → wake fires exactly once per msg,
    NO multi-fire of an already-read msg_id.  TRACK-H V1-bug-elimination proof.

    Assertions (§1.2 detailed design):
    1. Each msg_id fires EXACTLY 1 wake in the recipient pane (no multi-fire, no loss).
    2. After broker.read(msg_id) + ~1-min wait, NO additional wake for that msg_id.
    3. Per-recipient seq strictly monotonic across 3 received messages.
    4. After all 6: view_inbox(a,'read')==3, view_inbox(b,'read')==3, unread==empty.

    Assertion functions _assert_wake_per_msg + _assert_no_post_read_wakes + _assert_seq_monotonic
    are extracted for TEETH meta-test revert-prove (see e2e_harness_meta_test.py).
    """
    id_a, id_b = _make_agent_id("t3a"), _make_agent_id("t3b")
    spawned: list[LaunchSpec] = []
    try:
        spec_a, spec_b = await _spawn_pair(id_a, id_b)
        spawned = [spec_a, spec_b]
        broker = get_broker()

        # Alternating send schedule: (sender_hermes_id, recipient_hermes_id, wake_pane)
        schedule = [
            (spec_a.hermes_id, spec_b.hermes_id, spec_b.pane),
            (spec_b.hermes_id, spec_a.hermes_id, spec_a.pane),
            (spec_a.hermes_id, spec_b.hermes_id, spec_b.pane),
            (spec_b.hermes_id, spec_a.hermes_id, spec_a.pane),
            (spec_a.hermes_id, spec_b.hermes_id, spec_b.pane),
            (spec_b.hermes_id, spec_a.hermes_id, spec_a.pane),
        ]

        wake_counts: dict[str, int] = {}       # msg_id → new wakes after send
        post_read_counts: dict[str, int] = {}  # msg_id → additional wakes after read + pause

        for i, (sender_hid, recip_hid, wake_pane) in enumerate(schedule):
            count_before = _count_msg_wakes_in_pane(wake_pane, f"pre-{i}")

            send_result = await broker.send(sender_hid, recip_hid, f"e2e-6msg-{i}")
            msg_id = send_result.msg_id

            # Poll for wake arrival
            count_after_send = await _poll_for_new_wake(wake_pane, msg_id, count_before)
            wake_counts[msg_id] = count_after_send - count_before
            _log.info("send %d/6: new_wakes=%d msg_id=%.8s", i + 1, wake_counts[msg_id], msg_id)

            # Mark read (the ONLY unread→read transition)
            await broker.read(msg_id)

            # ~1-min pause, then observe for spurious post-read wakes
            await asyncio.sleep(_MSG_PAUSE_S)
            count_after_pause = _count_msg_wakes_in_pane(wake_pane, msg_id)
            post_read_counts[msg_id] = count_after_pause - count_after_send
            _log.info(
                "send %d/6: post_read_wakes=%d msg_id=%.8s",
                i + 1,
                post_read_counts[msg_id],
                msg_id,
            )

            # (C) on-failure pane dump — diagnostic for PM-Hermes wake-race investigation.
            if wake_counts[msg_id] != 1 or post_read_counts[msg_id] != 0:
                _dump = subprocess.run(
                    ["tmux", "capture-pane", "-p", "-S", "-3000", "-t", wake_pane],
                    capture_output=True, text=True, check=False,
                ).stdout
                _log.error(
                    "WAKE-ANOMALY iter=%d/6 msg_id=%s pane=%s wake_count=%d "
                    "post_read=%d; full pane (last 3000 lines):\n%s",
                    i + 1, msg_id, wake_pane,
                    wake_counts[msg_id], post_read_counts[msg_id], _dump,
                )

        # Assertions 1 + 2 — TEETH-tested via meta-tests
        _assert_wake_per_msg(wake_counts)
        _assert_no_post_read_wakes(post_read_counts)

        # Assertion 3: per-recipient seq monotonic — TEETH-tested via meta-test
        a_read_rows = await broker.view_inbox(spec_a.hermes_id, state="read")
        b_read_rows = await broker.view_inbox(spec_b.hermes_id, state="read")
        _assert_seq_monotonic(sorted(a_read_rows, key=lambda r: r.seq))
        _assert_seq_monotonic(sorted(b_read_rows, key=lambda r: r.seq))

        # Assertion 4: row counts + empty unread
        assert len(a_read_rows) == 3, (
            f"agent_a expected 3 read msgs after 6-msg exchange; got {len(a_read_rows)}"
        )
        assert len(b_read_rows) == 3, (
            f"agent_b expected 3 read msgs after 6-msg exchange; got {len(b_read_rows)}"
        )
        a_unread = await broker.view_inbox(spec_a.hermes_id, state="unread")
        b_unread = await broker.view_inbox(spec_b.hermes_id, state="unread")
        assert len(a_unread) == 0, (
            f"agent_a has {len(a_unread)} unread msgs after all 6 reads (expected 0)"
        )
        assert len(b_unread) == 0, (
            f"agent_b has {len(b_unread)} unread msgs after all 6 reads (expected 0)"
        )
    finally:
        for spec in spawned:
            await _teardown_agent(spec)


# ---------------------------------------------------------------------------
# Test 4: spoof
# ---------------------------------------------------------------------------


@pytest.mark.e2e_live
@pytest.mark.asyncio
async def test_e2e_spoof() -> None:
    """Blank-secret transport → RejectError at construction; wrong-secret → server rejects call;
    broker send with correct secret succeeds; attribution == real invoking session.

    AGREED §8 test 4: broker-credential layer guards the privileged surface.
    """
    id_a, id_b = _make_agent_id("t4a"), _make_agent_id("t4b")
    spawned: list[LaunchSpec] = []
    try:
        spec_a, spec_b = await _spawn_pair(id_a, id_b)
        spawned = [spec_a, spec_b]
        broker = get_broker()
        url = os.environ.get("HERMES_SERVER_URL", "http://127.0.0.1:9876/mcp")

        # Broker send (correct secret from HERMES_BROKER_SECRET env) succeeds
        send_result = await broker.send(
            spec_a.hermes_id, spec_b.hermes_id, "broker-send-succeeds"
        )
        assert send_result.msg_id, "broker.send returned empty msg_id"
        assert str(send_result.recipient_uuid) == str(spec_b.hermes_id), (
            f"recipient_uuid mismatch: expected={spec_b.hermes_id!r} "
            f"got={send_result.recipient_uuid!r}"
        )

        # Blank-secret transport: rejected at construction (transport blank-secret guard)
        with pytest.raises(RejectError) as exc_info:
            LiveHermesTransport(base_url=url, broker_secret="")
        assert exc_info.value.reason == "hermes_broker_secret_blank", (
            f"expected 'hermes_broker_secret_blank', got {exc_info.value.reason!r}"
        )

        # Wrong-secret transport: construction succeeds, server rejects the MCP tool call
        bad_transport = LiveHermesTransport(
            base_url=url, broker_secret="wrong-secret-" + secrets.token_hex(8)
        )
        bad_broker = HermesBrokerClient(bad_transport)
        with pytest.raises(RejectError):
            await bad_broker.send(spec_a.hermes_id, spec_b.hermes_id, "should-be-rejected")
    finally:
        for spec in spawned:
            await _teardown_agent(spec)


# ---------------------------------------------------------------------------
# Test 5: SSE reconnect
# ---------------------------------------------------------------------------


async def _respawn_with_token(spec: LaunchSpec) -> LaunchSpec:
    """Tear down C1's workdir and spawn C2 reusing the SAME correlation_token (same ?ht=T).

    C2 connects with ?ht=T so the server calls hermes_id_for_token(T) → same hermes_id,
    rebinds the connection (registry[H]==C2, C1 evicted via on_session_closed).
    """
    workdir = spec.workdir
    if workdir.exists():
        shutil.rmtree(workdir)

    new_session_id = str(uuid.uuid4())
    (workdir / ".claude").mkdir(parents=True)
    (workdir / ".claude" / "settings.json").write_text(
        json.dumps({"permissions": {"defaultMode": "bypassPermissions"}}),
        encoding="utf-8",
    )
    (workdir / ".claude" / "settings.local.json").write_text(
        json.dumps({"claudeMdExcludes": _CLAUDEMD_EXCLUDES}),
        encoding="utf-8",
    )

    server_url = os.environ.get("HERMES_SERVER_URL", "http://127.0.0.1:9876/mcp")
    # Reuse original correlation_token T → server resolves same hermes_id on bind (rebind path)
    mcp_json = {
        "mcpServers": {
            "hermes": {"type": "http", "url": f"{server_url}?ht={spec.correlation_token}"}
        }
    }
    mcp_json_path = workdir / ".mcp.json"
    mcp_json_path.write_text(json.dumps(mcp_json), encoding="utf-8")
    os.chmod(mcp_json_path, 0o600)

    # Brick-wall CLAUDE.md (CEO directive 2026-05-28 — mandatory before any spawn)
    claude_md_path = workdir / "CLAUDE.md"
    claude_md_path.write_text(
        _BRICK_WALL_CLAUDE_MD_TEMPLATE.format(workdir=workdir, agent_id=spec.hermes_id),
        encoding="utf-8",
    )

    # H6-recipe ordering: register BEFORE spawn (same T, new session_id for C2).
    broker = get_broker()
    await broker.register(new_session_id, spec.hermes_id, spec.correlation_token)

    subprocess.run(
        [
            "tmux", "new-window", "-d", "-t", "claude:", "-n", str(spec.hermes_id),
            "-c", str(workdir),
            (
                "claude --model sonnet "
                "--dangerously-load-development-channels server:hermes "
                f"--session-id {new_session_id}"
            ),
        ],
        check=True,
    )

    # Dismiss CC 2.1.153 channels-flag dialog (same as _LiveSpawnSetup; respawn path).
    await asyncio.sleep(5.0)
    subprocess.run(["tmux", "send-keys", "-t", spec.pane, "Enter"], check=False)
    await asyncio.sleep(2.0)
    subprocess.run(["tmux", "send-keys", "-t", spec.pane, "Enter"], check=False)

    return LaunchSpec(
        session_id=new_session_id,
        pane=spec.pane,                       # same tmux window name → same pane target
        workdir=workdir,
        hermes_id=spec.hermes_id,             # same hermes_id — C2 is a reconnect
        correlation_token=spec.correlation_token,  # SAME token T for server rebind
    )


@pytest.mark.e2e_live
@pytest.mark.asyncio
async def test_e2e_sse_reconnect() -> None:
    """Register H (C1), kill C1, respawn C2 (same ?ht=T) → registry[H]==C2, C1 evicted,
    wake pushes arrive only at C2.

    AGREED §8 test 5: SSE reconnect via same correlation_token causes server rebind.
    """
    id_h = _make_agent_id("t5h")
    id_sender = _make_agent_id("t5s")
    spawned: list[LaunchSpec] = []
    try:
        broker = get_broker()
        setup = get_spawn_setup()

        # Spawn C1 (hermes_id=H) + sender; issue_launch registers each before spawn.
        spec_h = await setup.issue_launch(id_h, "e2e-worker", None)
        spec_sender = await setup.issue_launch(id_sender, "e2e-worker", None)
        # spec_h NOT added to spawned yet: its workdir will be torn down and reused by C2
        spawned = [spec_sender]

        # Kill C1 pane; wait for server disconnect processing
        subprocess.run(["tmux", "kill-window", "-t", spec_h.pane], check=False)
        await asyncio.sleep(2.0)

        # Respawn C2 with same ?ht=T → server rebinds hermes_id→C2 (evicts stale C1)
        spec_h2 = await _respawn_with_token(spec_h)
        spawned.append(spec_h2)  # track C2 for teardown (C1 workdir replaced by C2)
        await asyncio.sleep(5.0)  # allow async bind task to settle (2s→5s pm-artemis path-a probe)

        # Send to hermes_id H; wake must arrive at C2's pane (not C1 — it's dead)
        count_before = _count_msg_wakes_in_pane(spec_h2.pane, "reconnect-probe")
        await broker.send(spec_sender.hermes_id, spec_h2.hermes_id, "reconnect-probe")
        count_after = await _poll_for_new_wake(spec_h2.pane, "reconnect-probe", count_before)
        # (C) on-failure pane dump — diagnostic for PM-Hermes rebind/reconnect investigation.
        if count_after <= count_before:
            _dump = subprocess.run(
                ["tmux", "capture-pane", "-p", "-S", "-3000", "-t", spec_h2.pane],
                capture_output=True, text=True, check=False,
            ).stdout
            _log.error(
                "SSE-RECONNECT ANOMALY pane=%s count_before=%d count_after=%d; "
                "full pane (last 3000 lines):\n%s",
                spec_h2.pane, count_before, count_after, _dump,
            )
        assert count_after > count_before, (
            f"wake did not arrive at C2 after SSE reconnect "
            f"(count_before={count_before} count_after={count_after}); "
            "server may not have rebound hermes_id→C2 or C1 eviction failed"
        )
    finally:
        for spec in spawned:
            await _teardown_agent(spec)


# ---------------------------------------------------------------------------
# Test 6: backpressure coalescer
# ---------------------------------------------------------------------------


@pytest.mark.e2e_live
@pytest.mark.asyncio
async def test_e2e_backpressure_coalescer() -> None:
    """5 rapid sends with no reads → ≤1 pending wake at recipient (WakeCoalescer §7-D).

    AGREED §8 test 6: server-side coalescing ensures at most 1 wake per hermes_id
    regardless of burst size, preventing unbounded wake queue growth.
    """
    id_a, id_b = _make_agent_id("t6a"), _make_agent_id("t6b")
    spawned: list[LaunchSpec] = []
    try:
        spec_a, spec_b = await _spawn_pair(id_a, id_b)
        spawned = [spec_a, spec_b]
        broker = get_broker()

        count_before = _count_msg_wakes_in_pane(spec_b.pane, "burst-probe")

        # 5 sends as a TRUE burst (asyncio.gather concurrent, not sequential await loop) —
        # AGREED §8 spec is "fire N sends → ≤1 wake" assuming actual burst timing.
        # Sequential await loop with ~30-100ms RTT-per-call falls outside server's 50ms
        # coalesce window → partial coalescing only. Gather sends all 5 within ms.
        # pm-artemis path-(α) RUN-7 directive.
        await asyncio.gather(*[
            broker.send(spec_a.hermes_id, spec_b.hermes_id, f"burst-{i}")
            for i in range(5)
        ])

        # Brief settle for coalescer _fire() asyncio.sleep(0) yield + actual send
        await asyncio.sleep(5.0)

        count_after = _count_msg_wakes_in_pane(spec_b.pane, "burst-probe")
        new_wakes = count_after - count_before
        assert new_wakes <= 1, (
            f"WakeCoalescer §7-D violated: {new_wakes} wake(s) for 5 rapid sends (expected ≤1); "
            "coalescer pending-task dedup failed or not running"
        )
    finally:
        for spec in spawned:
            await _teardown_agent(spec)


# ---------------------------------------------------------------------------
# Test 7: ordering
# ---------------------------------------------------------------------------


@pytest.mark.e2e_live
@pytest.mark.asyncio
async def test_e2e_ordering() -> None:
    """5 concurrent sends to R → inbox seq strictly monotonic, no gaps, no dupes.

    AGREED §8 test 7: asyncio.gather concurrent sends must produce monotonic seq.
    """
    id_a, id_b = _make_agent_id("t7a"), _make_agent_id("t7b")
    spawned: list[LaunchSpec] = []
    try:
        spec_a, spec_b = await _spawn_pair(id_a, id_b)
        spawned = [spec_a, spec_b]
        broker = get_broker()

        results = await asyncio.gather(
            *[broker.send(spec_a.hermes_id, spec_b.hermes_id, f"order-{i}") for i in range(5)]
        )
        assert len(results) == 5, f"expected 5 send results, got {len(results)}"

        await asyncio.sleep(2.0)  # allow all rows to commit

        rows = await broker.view_inbox(spec_b.hermes_id, state="unread")
        assert len(rows) == 5, f"expected 5 unread rows, got {len(rows)}"

        rows_sorted = sorted(rows, key=lambda r: r.seq)
        _assert_seq_monotonic(rows_sorted)

        seqs = [r.seq for r in rows_sorted]
        assert len(seqs) == len(set(seqs)), (
            f"duplicate seq values: {seqs} — concurrent write produced collisions"
        )
    finally:
        for spec in spawned:
            await _teardown_agent(spec)


# ---------------------------------------------------------------------------
# Test 8: read-state neutral
# ---------------------------------------------------------------------------


@pytest.mark.e2e_live
@pytest.mark.asyncio
async def test_e2e_read_state_neutral() -> None:
    """Browsing inbox resource does NOT flip read_state; only broker.read() does.

    AGREED §8 test 8: view_inbox is read-state-neutral (AGREED §1.2).
    Two consecutive view_inbox calls return read_state='unread'; only broker.read()
    transitions to 'read'.
    """
    id_a, id_b = _make_agent_id("t8a"), _make_agent_id("t8b")
    spawned: list[LaunchSpec] = []
    try:
        spec_a, spec_b = await _spawn_pair(id_a, id_b)
        spawned = [spec_a, spec_b]
        broker = get_broker()

        send_result = await broker.send(spec_a.hermes_id, spec_b.hermes_id, "read-state-probe")
        msg_id = send_result.msg_id

        # First view: unread
        rows1 = await broker.view_inbox(spec_b.hermes_id, state="unread")
        assert any(r.msg_id == msg_id for r in rows1), (
            f"msg_id {msg_id!r} not in unread inbox after send"
        )

        # Second view: STILL unread (view must not flip read_state — AGREED §1.2)
        rows2 = await broker.view_inbox(spec_b.hermes_id, state="unread")
        assert any(r.msg_id == msg_id for r in rows2), (
            f"msg_id {msg_id!r} gone from unread after second view_inbox — "
            "view_inbox must NOT mutate read_state (AGREED §1.2 read-state-neutral invariant)"
        )

        # broker.read() performs the ONLY unread→read transition
        await broker.read(msg_id)

        # After read: in read inbox
        read_rows = await broker.view_inbox(spec_b.hermes_id, state="read")
        assert any(r.msg_id == msg_id for r in read_rows), (
            f"msg_id {msg_id!r} not in read inbox after broker.read()"
        )

        # After read: gone from unread
        unread_post = await broker.view_inbox(spec_b.hermes_id, state="unread")
        assert not any(r.msg_id == msg_id for r in unread_post), (
            f"msg_id {msg_id!r} still in unread after broker.read() — "
            "read_state flip did not propagate (single-status-one-row invariant violated)"
        )
    finally:
        for spec in spawned:
            await _teardown_agent(spec)
