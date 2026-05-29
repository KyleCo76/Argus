"""Phase 7 MCP resources tests — bare-Python script-mode.

Tests:
  T1  primary visibility — entire system
  T2  primary-aux isolation — primary + own descendants only (NO PMs, NO peer-aux, NO cross-tree)
  T3  PM visibility — parent + peer PMs + own descendants
  T4  TL visibility (top-level) — parent PM + peer TLs + own descendants
  T4b TL chain-down — sub-TL appears via TL descendant tree
  T5  sub-TL visibility — parent TL + peer sub-TLs + own descendants
  T6  worker visibility — parent ONLY
  T7  errand visibility — parent ONLY
  T8  crewmate visibility — crew lead + own crewmates only
  T9  team_membership mode 1A — caller leads ≥2 crews
  T10 team_membership mode 1B — caller leads exactly 1 crew
  T11 team_membership mode 2 — caller is crewmate (not lead)
  T12 inbox_unread_count absent — field not in session_state_argus rows
  T13 no model column in session_state_argus
  T14 argus_exemptions present in output (with migration applied)
  T15 team_membership no-crews graceful — mode null, empty rows

  T_C1_ownership_PASS     artemis_crew_status: caller leads crew → Mode-1B returned
  T_C1_ownership_FAIL     artemis_crew_status: caller does NOT lead crew → RejectError
  T_C1_nonexistent_crew   artemis_crew_status: crew_name absent → RejectError
  T_C1_revert_prove       LC-T32: 3-step revert-prove for rules.py entry

Run: .venv/bin/python argus/daemon/phase7_resources_test.py
"""
from __future__ import annotations

import asyncio
import sqlite3
import sys
import tempfile
from pathlib import Path

# Ensure project root on path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from artemis.daemon.mcp_resources_phase7 import (
    _build_visible_set,
    artemis_crew_status,
    read_session_state_argus,
    read_team_membership_argus,
)

_PASS = 0
_FAIL = 0


def _check(label: str, cond: bool, detail: str = "") -> None:
    global _PASS, _FAIL
    if cond:
        print(f"  PASS  {label}")
        _PASS += 1
    else:
        msg = f"  FAIL  {label}"
        if detail:
            msg += f" — {detail}"
        print(msg)
        _FAIL += 1


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

def _make_argus_db(tmp: str) -> Path:
    """Create minimal artemis.db with all migrations applied."""
    from artemis.db.schema import apply_pending_migrations
    db_path = Path(tmp) / "artemis.db"
    apply_pending_migrations(str(db_path))
    return db_path


def _insert_session(
    conn: sqlite3.Connection,
    agent_id: str,
    parent_agent_id: str | None = None,
    is_primary: int = 0,
    role: str | None = None,
    argus_exemptions: str | None = None,
) -> None:
    token_hash = f"hash-{agent_id}"
    conn.execute(
        "INSERT INTO sessions (id, agent_id, token_hash, tmpfile_path, launching_user,"
        " created_at, status, is_primary, role)"
        " VALUES (?, ?, ?, '/tmp/x', 'user', 1000, 'active', ?, ?)",
        (f"sess-{agent_id}", agent_id, token_hash, is_primary, role),
    )
    conn.execute(
        "INSERT INTO claimed_sessions (tmux_session_name, claim_type, claimed_at,"
        " claimed_by_agent_id, status, parent_agent_id, argus_exemptions)"
        " VALUES (?, 'auto', 1000, ?, 'active', ?, ?)",
        (agent_id, agent_id, parent_agent_id, argus_exemptions),
    )
    conn.commit()


async def _make_db_obj(db_path: Path) -> "object":
    import aiosqlite  # noqa: PLC0415

    from artemis.db import Database  # noqa: PLC0415
    conn = await aiosqlite.connect(str(db_path))
    await conn.execute("PRAGMA journal_mode = WAL")
    await conn.execute("PRAGMA busy_timeout = 5000")
    await conn.execute("PRAGMA synchronous = NORMAL")
    await conn.execute("PRAGMA foreign_keys = ON")
    return Database(conn)


# ---------------------------------------------------------------------------
# Visibility helper tests (unit-level, no DB)
# ---------------------------------------------------------------------------

def test_t1_primary_sees_all() -> None:
    """T1: primary role sees entire system."""
    all_ids = {"ceo-1", "pm-a", "tl-a", "worker-1", "worker-2"}
    parent_map = {
        "ceo-1": None,
        "pm-a": "ceo-1",
        "tl-a": "pm-a",
        "worker-1": "tl-a",
        "worker-2": "tl-a",
    }
    children_map: dict[str, list[str]] = {
        "ceo-1": ["pm-a"],
        "pm-a": ["tl-a"],
        "tl-a": ["worker-1", "worker-2"],
    }
    session_roles = {
        "ceo-1": "primary",
        "pm-a": "pm",
        "tl-a": "tl",
        "worker-1": "worker",
        "worker-2": "worker",
    }
    visible = _build_visible_set(
        "ceo-1", "primary", all_ids, parent_map, children_map, session_roles, None
    )
    _check("T1: primary sees all sessions", visible == all_ids, f"got {visible}")


def test_t2_primary_aux_isolation() -> None:
    """T2: primary-aux sees primary + own descendants ONLY — no PMs, no cross-tree."""
    all_ids = {"primary-1", "aux-1", "pm-a", "pm-b", "tl-a", "worker-aux-1", "tl-b"}
    parent_map = {
        "primary-1": None,
        "aux-1": "primary-1",
        "pm-a": "primary-1",
        "pm-b": "primary-1",
        "tl-a": "pm-a",
        "tl-b": "pm-b",
        "worker-aux-1": "aux-1",
    }
    children_map: dict[str, list[str]] = {
        "primary-1": ["aux-1", "pm-a", "pm-b"],
        "pm-a": ["tl-a"],
        "pm-b": ["tl-b"],
        "aux-1": ["worker-aux-1"],
    }
    session_roles = {
        "primary-1": "primary",
        "aux-1": "primary-aux",
        "pm-a": "pm",
        "pm-b": "pm",
        "tl-a": "tl",
        "tl-b": "tl",
        "worker-aux-1": "worker",
    }
    visible = _build_visible_set(
        "aux-1", "primary-aux", all_ids, parent_map, children_map, session_roles, None
    )
    expected = {"primary-1", "aux-1", "worker-aux-1"}
    _check(
        "T2: primary-aux sees primary + own descendants only",
        visible == expected,
        f"got {visible}; expected {expected}",
    )
    _check("T2: primary-aux does NOT see pm-a", "pm-a" not in visible)
    _check("T2: primary-aux does NOT see peer pm-b", "pm-b" not in visible)
    _check("T2: primary-aux does NOT see cross-tree tl-b", "tl-b" not in visible)


def test_t3_pm_visibility() -> None:
    """T3: PM sees parent (primary) + peer PMs + own descendant tree."""
    all_ids = {"primary-1", "pm-a", "pm-b", "tl-a1", "worker-1", "tl-b1"}
    parent_map = {
        "primary-1": None,
        "pm-a": "primary-1",
        "pm-b": "primary-1",
        "tl-a1": "pm-a",
        "worker-1": "tl-a1",
        "tl-b1": "pm-b",
    }
    children_map: dict[str, list[str]] = {
        "primary-1": ["pm-a", "pm-b"],
        "pm-a": ["tl-a1"],
        "pm-b": ["tl-b1"],
        "tl-a1": ["worker-1"],
    }
    session_roles = {
        "primary-1": "primary",
        "pm-a": "pm",
        "pm-b": "pm",
        "tl-a1": "tl",
        "worker-1": "worker",
        "tl-b1": "tl",
    }
    visible = _build_visible_set(
        "pm-a", "pm", all_ids, parent_map, children_map, session_roles, None
    )
    expected = {"primary-1", "pm-a", "pm-b", "tl-a1", "worker-1"}
    _check(
        "T3: PM sees parent + peer PMs + own descendants",
        visible == expected,
        f"got {visible}; expected {expected}",
    )
    _check("T3: PM does NOT see cross-tree tl-b1", "tl-b1" not in visible)


def test_t4_tl_visibility() -> None:
    """T4: TL sees parent PM + peer TLs + own descendants (chain-down sub-TL)."""
    all_ids = {
        "primary-1", "pm-a", "pm-b",
        "tl-a1", "tl-a2",
        "sub-tl-a1", "worker-1",
        "tl-b1",
    }
    parent_map = {
        "primary-1": None,
        "pm-a": "primary-1",
        "pm-b": "primary-1",
        "tl-a1": "pm-a",
        "tl-a2": "pm-a",
        "sub-tl-a1": "tl-a1",
        "worker-1": "sub-tl-a1",
        "tl-b1": "pm-b",
    }
    children_map: dict[str, list[str]] = {
        "primary-1": ["pm-a", "pm-b"],
        "pm-a": ["tl-a1", "tl-a2"],
        "pm-b": ["tl-b1"],
        "tl-a1": ["sub-tl-a1"],
        "sub-tl-a1": ["worker-1"],
    }
    session_roles = {
        "primary-1": "primary",
        "pm-a": "pm",
        "pm-b": "pm",
        "tl-a1": "tl",
        "tl-a2": "tl",
        "sub-tl-a1": "tl",
        "worker-1": "worker",
        "tl-b1": "tl",
    }
    visible = _build_visible_set(
        "tl-a1", "tl", all_ids, parent_map, children_map, session_roles, None
    )
    expected = {"pm-a", "tl-a1", "tl-a2", "sub-tl-a1", "worker-1"}
    _check(
        "T4: TL sees parent PM + peer TLs + own descendants",
        visible == expected,
        f"got {visible}; expected {expected}",
    )
    _check("T4b: sub-TL visible via TL chain-down", "sub-tl-a1" in visible)
    _check("T4b: worker under sub-TL visible via chain-down", "worker-1" in visible)
    _check("T4: TL does NOT see cross-PM tl-b1", "tl-b1" not in visible)
    _check("T4: TL does NOT see primary-1", "primary-1" not in visible)


def test_t5_subtl_visibility() -> None:
    """T5: sub-TL sees parent TL + peer sub-TLs + own descendants."""
    all_ids = {
        "primary-1", "pm-a",
        "tl-a1",
        "sub-tl-a1", "sub-tl-a2",
        "worker-1",
    }
    parent_map = {
        "primary-1": None,
        "pm-a": "primary-1",
        "tl-a1": "pm-a",
        "sub-tl-a1": "tl-a1",
        "sub-tl-a2": "tl-a1",
        "worker-1": "sub-tl-a1",
    }
    children_map: dict[str, list[str]] = {
        "primary-1": ["pm-a"],
        "pm-a": ["tl-a1"],
        "tl-a1": ["sub-tl-a1", "sub-tl-a2"],
        "sub-tl-a1": ["worker-1"],
    }
    session_roles = {
        "primary-1": "primary",
        "pm-a": "pm",
        "tl-a1": "tl",
        "sub-tl-a1": "tl",
        "sub-tl-a2": "tl",
        "worker-1": "worker",
    }
    visible = _build_visible_set(
        "sub-tl-a1", "tl", all_ids, parent_map, children_map, session_roles, None
    )
    expected = {"tl-a1", "sub-tl-a1", "sub-tl-a2", "worker-1"}
    _check(
        "T5: sub-TL sees parent TL + peer sub-TLs + own descendants",
        visible == expected,
        f"got {visible}; expected {expected}",
    )
    _check("T5: sub-TL does NOT see pm-a", "pm-a" not in visible)
    _check("T5: sub-TL does NOT see primary-1", "primary-1" not in visible)


def test_t6_worker_parent_only() -> None:
    """T6: worker sees parent ONLY (no siblings)."""
    all_ids = {"tl-a1", "worker-1", "worker-2"}
    parent_map = {"tl-a1": None, "worker-1": "tl-a1", "worker-2": "tl-a1"}
    children_map: dict[str, list[str]] = {"tl-a1": ["worker-1", "worker-2"]}
    session_roles = {"tl-a1": "tl", "worker-1": "worker", "worker-2": "worker"}
    visible = _build_visible_set(
        "worker-1", "worker", all_ids, parent_map, children_map, session_roles, None
    )
    _check("T6: worker sees self", "worker-1" in visible)
    _check("T6: worker sees parent TL", "tl-a1" in visible)
    _check("T6: worker does NOT see sibling worker-2", "worker-2" not in visible)
    _check("T6: worker visible set size == 2", len(visible) == 2, f"got {len(visible)}")


def test_t7_errand_parent_only() -> None:
    """T7: errand sees parent ONLY."""
    all_ids = {"tl-a1", "errand-1", "worker-2"}
    parent_map = {"tl-a1": None, "errand-1": "tl-a1", "worker-2": "tl-a1"}
    children_map: dict[str, list[str]] = {"tl-a1": ["errand-1", "worker-2"]}
    session_roles = {"tl-a1": "tl", "errand-1": "errand", "worker-2": "worker"}
    visible = _build_visible_set(
        "errand-1", "errand", all_ids, parent_map, children_map, session_roles, None
    )
    _check("T7: errand sees self", "errand-1" in visible)
    _check("T7: errand sees parent", "tl-a1" in visible)
    _check("T7: errand does NOT see worker sibling", "worker-2" not in visible)
    _check("T7: errand visible set size == 2", len(visible) == 2, f"got {len(visible)}")


def test_t8_crewmate_visibility() -> None:
    """T8: crewmate sees crew lead + own crewmates only."""
    with tempfile.TemporaryDirectory() as tmp:
        crews_db_path = Path(tmp) / "crews.db"
        conn = sqlite3.connect(str(crews_db_path))
        conn.executescript("""
            CREATE TABLE crews (
                crew_id TEXT PRIMARY KEY, name TEXT, parent_id TEXT, status TEXT
            );
            CREATE TABLE crewmates (
                crewmate_id TEXT, crew_id TEXT, name TEXT, status TEXT
            );
            INSERT INTO crews VALUES ('crew-1', 'Alpha', 'tl-lead-1', 'active');
            INSERT INTO crewmates VALUES ('cm-1', 'crew-1', 'Alice', 'active');
            INSERT INTO crewmates VALUES ('cm-2', 'crew-1', 'Bob', 'active');
            INSERT INTO crewmates VALUES ('cm-3', 'crew-1', 'Carol', 'active');
        """)
        conn.commit()
        conn.close()

        uri = f"file:{crews_db_path}?mode=ro"
        crews_conn = sqlite3.connect(uri, uri=True)
        all_ids = {"tl-lead-1", "pm-x", "cm-1", "cm-2", "cm-3", "worker-other"}
        parent_map = {
            "tl-lead-1": "pm-x",
            "pm-x": None,
            "cm-1": None,
            "cm-2": None,
            "cm-3": None,
            "worker-other": "pm-x",
        }
        children_map: dict[str, list[str]] = {}
        session_roles = {
            "tl-lead-1": "tl",
            "pm-x": "pm",
            "cm-1": "crewmate",
            "cm-2": "crewmate",
            "cm-3": "crewmate",
            "worker-other": "worker",
        }
        visible = _build_visible_set(
            "cm-1", "crewmate", all_ids, parent_map, children_map, session_roles, crews_conn
        )
        crews_conn.close()

    expected = {"tl-lead-1", "cm-1", "cm-2", "cm-3"}
    _check(
        "T8: crewmate sees lead + own crewmates",
        visible == expected,
        f"got {visible}; expected {expected}",
    )
    _check("T8: crewmate does NOT see pm-x", "pm-x" not in visible)
    _check("T8: crewmate does NOT see worker-other", "worker-other" not in visible)


# ---------------------------------------------------------------------------
# DB-backed tests for session_state_argus
# ---------------------------------------------------------------------------

def test_t12_no_inbox_unread_count() -> None:
    """T12: inbox_unread_count absent from session_state_argus rows."""
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = _make_argus_db(tmp)
            conn = sqlite3.connect(str(db_path))
            _insert_session(conn, "ceo-1", is_primary=1)
            conn.close()
            db = await _make_db_obj(db_path)
            rows = await read_session_state_argus(db, "ceo-1")
            for row in rows:
                _check(
                    "T12: inbox_unread_count absent from row",
                    "inbox_unread_count" not in row,
                    f"row keys: {list(row.keys())}",
                )

    asyncio.run(_run())


def test_t13_no_model_column() -> None:
    """T13: 'model' column absent from session_state_argus rows."""
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = _make_argus_db(tmp)
            conn = sqlite3.connect(str(db_path))
            _insert_session(conn, "ceo-1", is_primary=1)
            _insert_session(conn, "pm-a", parent_agent_id="ceo-1")
            conn.close()
            db = await _make_db_obj(db_path)
            rows = await read_session_state_argus(db, "ceo-1")
            for row in rows:
                _check(
                    "T13: model column absent",
                    "model" not in row,
                    f"row keys: {list(row.keys())}",
                )

    asyncio.run(_run())


def test_t14_argus_exemptions_in_output() -> None:
    """T14: argus_exemptions present and parsed from claimed_sessions."""
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = _make_argus_db(tmp)
            conn = sqlite3.connect(str(db_path))
            _insert_session(
                conn, "ceo-1", is_primary=1,
                argus_exemptions='["role1","role2"]',
            )
            conn.close()
            db = await _make_db_obj(db_path)
            rows = await read_session_state_argus(db, "ceo-1")
            _check("T14: got one row", len(rows) == 1, f"got {len(rows)} rows")
            if rows:
                row = rows[0]
                _check("T14: argus_exemptions key present", "argus_exemptions" in row)
                _check(
                    "T14: argus_exemptions is list",
                    isinstance(row.get("argus_exemptions"), list),
                    f"got {row.get('argus_exemptions')}",
                )
                _check(
                    "T14: argus_exemptions contents",
                    row["argus_exemptions"] == ["role1", "role2"],
                    f"got {row['argus_exemptions']}",
                )

    asyncio.run(_run())


def test_t14b_argus_exemptions_null_graceful() -> None:
    """T14b: argus_exemptions defaults to [] when NULL in DB."""
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = _make_argus_db(tmp)
            conn = sqlite3.connect(str(db_path))
            _insert_session(conn, "ceo-1", is_primary=1)  # no exemptions
            conn.close()
            db = await _make_db_obj(db_path)
            rows = await read_session_state_argus(db, "ceo-1")
            if rows:
                _check(
                    "T14b: NULL argus_exemptions → []",
                    rows[0]["argus_exemptions"] == [],
                    f"got {rows[0]['argus_exemptions']}",
                )

    asyncio.run(_run())


def test_pm_visibility_db() -> None:
    """DB-backed: PM sees parent primary + peer PMs + own tree (not cross-PM)."""
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = _make_argus_db(tmp)
            conn = sqlite3.connect(str(db_path))
            _insert_session(conn, "ceo-1", is_primary=1)
            _insert_session(conn, "pm-a", parent_agent_id="ceo-1")
            _insert_session(conn, "pm-b", parent_agent_id="ceo-1")
            _insert_session(conn, "tl-a1", parent_agent_id="pm-a")
            _insert_session(conn, "worker-1", parent_agent_id="tl-a1")
            _insert_session(conn, "tl-b1", parent_agent_id="pm-b")
            conn.close()
            db = await _make_db_obj(db_path)
            rows = await read_session_state_argus(db, "pm-a")
            agent_ids = {r["agent_id"] for r in rows}
            expected = {"ceo-1", "pm-a", "pm-b", "tl-a1", "worker-1"}
            _check(
                "DB PM visibility correct",
                agent_ids == expected,
                f"got {agent_ids}; expected {expected}",
            )
            _check("DB PM does not see tl-b1", "tl-b1" not in agent_ids)
            # Verify no model column in any row
            for row in rows:
                _check("DB PM row: no model column", "model" not in row)

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# team_membership tests (sync)
# ---------------------------------------------------------------------------

def _make_crews_db(tmp: str, *, crews: list[dict], crewmates: list[dict]) -> Path:
    path = Path(tmp) / "crews.db"
    conn = sqlite3.connect(str(path))
    conn.executescript("""
        CREATE TABLE crews (
            crew_id TEXT PRIMARY KEY, name TEXT, parent_id TEXT, status TEXT
        );
        CREATE TABLE crewmates (
            crewmate_id TEXT, crew_id TEXT, name TEXT, status TEXT
        );
    """)
    for c in crews:
        conn.execute(
            "INSERT INTO crews VALUES (?, ?, ?, ?)",
            (c["crew_id"], c["name"], c["parent_id"], c.get("status", "active")),
        )
    for m in crewmates:
        conn.execute(
            "INSERT INTO crewmates VALUES (?, ?, ?, ?)",
            (m["crewmate_id"], m["crew_id"], m["name"], m.get("status", "active")),
        )
    conn.commit()
    conn.close()
    return path


def test_t9_mode_1a() -> None:
    """T9: caller leads ≥2 crews → Mode 1A with nested members."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = _make_crews_db(
            tmp,
            crews=[
                {"crew_id": "c1", "name": "Alpha", "parent_id": "tl-lead"},
                {"crew_id": "c2", "name": "Beta", "parent_id": "tl-lead"},
            ],
            crewmates=[
                {"crewmate_id": "cm-1", "crew_id": "c1", "name": "Alice"},
                {"crewmate_id": "cm-2", "crew_id": "c2", "name": "Bob"},
            ],
        )
        result = read_team_membership_argus("tl-lead", workforce_db_path=db_path)
        _check("T9: mode is 1A", result.get("mode") == "1A", f"got {result.get('mode')}")
        _check("T9: two crew rows", len(result.get("rows", [])) == 2)
        crews_names = {r["crew_name"] for r in result["rows"]}
        _check("T9: Alpha crew present", "Alpha" in crews_names)
        _check("T9: Beta crew present", "Beta" in crews_names)
        # check members are nested
        for r in result["rows"]:
            _check(f"T9: {r['crew_name']} has members list", isinstance(r.get("members"), list))
        _check("T9: no combined mode", result.get("mode") != "combined")


def test_t10_mode_1b() -> None:
    """T10: caller leads exactly 1 crew → Mode 1B flat list."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = _make_crews_db(
            tmp,
            crews=[{"crew_id": "c1", "name": "Solo", "parent_id": "tl-lead"}],
            crewmates=[
                {"crewmate_id": "cm-1", "crew_id": "c1", "name": "Alice"},
                {"crewmate_id": "cm-2", "crew_id": "c1", "name": "Bob"},
            ],
        )
        result = read_team_membership_argus("tl-lead", workforce_db_path=db_path)
        _check("T10: mode is 1B", result.get("mode") == "1B", f"got {result.get('mode')}")
        rows = result.get("rows", [])
        _check("T10: two member rows", len(rows) == 2, f"got {len(rows)}")
        for r in rows:
            _check("T10: row has status", "status" in r)
            _check("T10: row has agent_id", "agent_id" in r)
            _check("T10: row has name", "name" in r)
        _check("T10: no combined mode", result.get("mode") != "combined")


def test_t11_mode_2() -> None:
    """T11: caller is crewmate (not lead) → Mode 2 with role_in_crew."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = _make_crews_db(
            tmp,
            crews=[{"crew_id": "c1", "name": "Alpha", "parent_id": "tl-lead"}],
            crewmates=[
                {"crewmate_id": "cm-1", "crew_id": "c1", "name": "Alice"},
                {"crewmate_id": "cm-2", "crew_id": "c1", "name": "Bob"},
            ],
        )
        result = read_team_membership_argus("cm-1", workforce_db_path=db_path)
        _check("T11: mode is 2", result.get("mode") == "2", f"got {result.get('mode')}")
        rows = result.get("rows", [])
        agent_ids = {r["agent_id"] for r in rows}
        _check("T11: tl-lead present as lead", "tl-lead" in agent_ids)
        _check("T11: cm-1 in rows", "cm-1" in agent_ids)
        _check("T11: cm-2 in rows", "cm-2" in agent_ids)
        roles = {r["agent_id"]: r.get("role_in_crew") for r in rows}
        _check("T11: tl-lead has role 'lead'", roles.get("tl-lead") == "lead")
        _check("T11: cm-1 has role 'member'", roles.get("cm-1") == "member")
        _check("T11: no combined mode", result.get("mode") != "combined")


def test_t15_no_crew_membership() -> None:
    """T15: caller not in any crew → mode null, rows empty."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = _make_crews_db(
            tmp,
            crews=[{"crew_id": "c1", "name": "Alpha", "parent_id": "tl-other"}],
            crewmates=[{"crewmate_id": "cm-1", "crew_id": "c1", "name": "Alice"}],
        )
        result = read_team_membership_argus("pm-nobody", workforce_db_path=db_path)
        _check("T15: mode is None", result.get("mode") is None, f"got {result.get('mode')}")
        _check("T15: rows is empty", result.get("rows", []) == [], f"got {result.get('rows')}")


def test_t15b_crews_db_absent() -> None:
    """T15b: crews.db absent → mode null, graceful empty response."""
    result = read_team_membership_argus(
        "pm-nobody",
        workforce_db_path=Path("/nonexistent/crews.db"),
    )
    _check("T15b: mode is None when db absent", result.get("mode") is None)
    _check("T15b: rows is empty when db absent", result.get("rows", []) == [])


# ---------------------------------------------------------------------------
# artemis_crew_status tests (FIX-1 + LC-T32 revert-prove)
# ---------------------------------------------------------------------------

def test_tc1_ownership_pass() -> None:
    """T_C1_ownership_PASS: caller leads the crew → Mode-1B returned."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = _make_crews_db(
            tmp,
            crews=[{"crew_id": "c1", "name": "Alpha", "parent_id": "tl-lead"}],
            crewmates=[
                {"crewmate_id": "cm-1", "crew_id": "c1", "name": "Alice"},
                {"crewmate_id": "cm-2", "crew_id": "c1", "name": "Bob"},
            ],
        )
        result = artemis_crew_status("Alpha", "tl-lead", workforce_db_path=db_path)
        _check("T_C1_PASS: mode is 1B", result.get("mode") == "1B", f"got {result.get('mode')}")
        rows = result.get("rows", [])
        _check("T_C1_PASS: two member rows", len(rows) == 2, f"got {len(rows)}")
        for r in rows:
            _check("T_C1_PASS: row has agent_id", "agent_id" in r)
            _check("T_C1_PASS: row has name", "name" in r)
            _check("T_C1_PASS: row has status", "status" in r)


def test_tc1_ownership_fail() -> None:
    """T_C1_ownership_FAIL: caller does NOT lead crew → RejectError(reason='crew_not_owned')."""
    from artemis.errors import RejectError  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as tmp:
        db_path = _make_crews_db(
            tmp,
            crews=[{"crew_id": "c1", "name": "Alpha", "parent_id": "tl-lead"}],
            crewmates=[{"crewmate_id": "cm-1", "crew_id": "c1", "name": "Alice"}],
        )
        raised = False
        reason_ok = False
        try:
            artemis_crew_status("Alpha", "pm-other", workforce_db_path=db_path)
        except RejectError as exc:
            raised = True
            reason_ok = exc.reason == "crew_not_owned"
        _check("T_C1_FAIL: raises RejectError", raised)
        _check("T_C1_FAIL: reason=crew_not_owned", reason_ok)


def test_tc1_nonexistent_crew() -> None:
    """T_C1_nonexistent_crew: crew_name absent → RejectError(reason='crew_not_owned')."""
    from artemis.errors import RejectError  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as tmp:
        db_path = _make_crews_db(
            tmp,
            crews=[{"crew_id": "c1", "name": "Alpha", "parent_id": "tl-lead"}],
            crewmates=[],
        )
        raised = False
        reason_ok = False
        try:
            artemis_crew_status("Nonexistent", "tl-lead", workforce_db_path=db_path)
        except RejectError as exc:
            raised = True
            reason_ok = exc.reason == "crew_not_owned"
        _check("T_C1_nonexistent: raises RejectError", raised)
        _check("T_C1_nonexistent: reason=crew_not_owned", reason_ok)


def test_tc1_revert_prove() -> None:
    """T_C1_revert_prove: LC-T32 3-step mini-revert-prove for rules.py entry.

    Step 1: artemis_crew_status entry in OP_RULE_REGISTRY → evaluate() → allowed=True.
    Step 2: entry popped (temporarily) → evaluate() → allowed=False (UNKNOWN_OP).
    Step 3: entry restored → evaluate() → allowed=True.

    Proves the rules.py entry is required (not redundant). Uses evaluate() direct
    path (same predicate logic as RouterGate.check()).
    """
    from artemis._interfaces import CallerContext  # noqa: PLC0415
    from artemis.permissions.rules import OP_RULE_REGISTRY, ResolvedRequest, evaluate  # noqa: PLC0415

    caller_ctx: CallerContext = {
        "caller_session_id": "sess-lead",
        "caller_role": "tl",
        "target_plugin_id": "",
        "issued_at": 0.0,
        "hmac_signature": "",
    }
    req = ResolvedRequest(
        caller_context=caller_ctx,
        target_agent_id="sess-lead",
        relationship="self",
        is_primary=False,
        is_direct_parent=False,
        break_glass_token_present=False,
        op_name="artemis_crew_status",
    )

    # Step 1: entry in place → PASS
    result1 = evaluate(req)
    _check(
        "T_C1_revert_prove step 1: entry in → allowed=True",
        result1.allowed,
        f"allowed={result1.allowed}",
    )

    # Step 2: pop entry → FAIL (UNKNOWN_OP; allowed=False)
    saved = OP_RULE_REGISTRY.pop("artemis_crew_status")
    try:
        result2 = evaluate(req)
        _check(
            "T_C1_revert_prove step 2: entry removed → allowed=False",
            not result2.allowed,
            f"allowed={result2.allowed}",
        )
    finally:
        OP_RULE_REGISTRY["artemis_crew_status"] = saved

    # Step 3: entry restored → PASS
    result3 = evaluate(req)
    _check(
        "T_C1_revert_prove step 3: entry restored → allowed=True",
        result3.allowed,
        f"allowed={result3.allowed}",
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    print("Phase 7 MCP resources tests\n")

    print("=== Visibility matrix tests (unit, no DB) ===")
    test_t1_primary_sees_all()
    test_t2_primary_aux_isolation()
    test_t3_pm_visibility()
    test_t4_tl_visibility()
    test_t5_subtl_visibility()
    test_t6_worker_parent_only()
    test_t7_errand_parent_only()
    test_t8_crewmate_visibility()

    print("\n=== session_state_argus DB-backed tests ===")
    test_t12_no_inbox_unread_count()
    test_t13_no_model_column()
    test_t14_argus_exemptions_in_output()
    test_t14b_argus_exemptions_null_graceful()
    test_pm_visibility_db()

    print("\n=== team_membership_argus tests ===")
    test_t9_mode_1a()
    test_t10_mode_1b()
    test_t11_mode_2()
    test_t15_no_crew_membership()
    test_t15b_crews_db_absent()

    print("\n=== artemis_crew_status tests (FIX-1 + LC-T32 revert-prove) ===")
    test_tc1_ownership_pass()
    test_tc1_ownership_fail()
    test_tc1_nonexistent_crew()
    test_tc1_revert_prove()

    print(f"\nResults: {_PASS} PASS, {_FAIL} FAIL")
    return 0 if _FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
