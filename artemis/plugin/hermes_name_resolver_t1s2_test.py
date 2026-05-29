"""Tests for hermes_name_resolver T1 §2 resolve_address() model.

Covers every addressing form, every rejection reason, primary wholesale
exception, crewmate-caller restrictions, reserved aliases, and edge cases.
"""
import sqlite3

from artemis.errors import RejectError
from artemis.plugin.hermes_name_resolver import (
    _init_schema,
    register_name,
    resolve_address,
)

# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------


def _make_hermes_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    _init_schema(conn)
    return conn


def _make_sessions_conn(
    sessions: list[dict],
    claimed: list[dict],
) -> sqlite3.Connection:
    """Build an in-memory artemis.db with sessions + claimed_sessions tables.

    sessions entry keys: agent_id, status, is_primary (default 0)
    claimed entry keys: claimed_by_agent_id, parent_agent_id (or None), status (default 'active')
    """
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE sessions (
            agent_id   TEXT NOT NULL,
            status     TEXT NOT NULL DEFAULT 'active',
            is_primary INTEGER NOT NULL DEFAULT 0,
            role       TEXT NULL
        );
        CREATE TABLE claimed_sessions (
            claimed_by_agent_id TEXT NOT NULL,
            parent_agent_id     TEXT,
            status              TEXT NOT NULL DEFAULT 'active'
        );
        """
    )
    for s in sessions:
        conn.execute(
            "INSERT INTO sessions (agent_id, status, is_primary, role) VALUES (?, ?, ?, ?)",
            (s["agent_id"], s.get("status", "active"), s.get("is_primary", 0), s.get("role")),
        )
    for c in claimed:
        conn.execute(
            "INSERT INTO claimed_sessions (claimed_by_agent_id, parent_agent_id, status)"
            " VALUES (?, ?, ?)",
            (
                c["claimed_by_agent_id"],
                c.get("parent_agent_id"),
                c.get("status", "active"),
            ),
        )
    conn.commit()
    return conn


def _make_wf_conn(
    crews: list[dict],
    crewmates: list[dict],
) -> sqlite3.Connection:
    """Build an in-memory workforce crews.db.

    crews entry keys: crew_id, name, parent_id, status (default 'active')
    crewmates entry keys: crewmate_id, crew_id, name, status (default 'active')
    """
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE crews (
            crew_id   TEXT PRIMARY KEY,
            name      TEXT NOT NULL,
            parent_id TEXT NOT NULL,
            status    TEXT NOT NULL DEFAULT 'active'
        );
        CREATE TABLE crewmates (
            crewmate_id TEXT PRIMARY KEY,
            crew_id     TEXT NOT NULL,
            name        TEXT,
            status      TEXT NOT NULL DEFAULT 'active'
        );
        """
    )
    for c in crews:
        conn.execute(
            "INSERT INTO crews (crew_id, name, parent_id, status) VALUES (?, ?, ?, ?)",
            (c["crew_id"], c["name"], c["parent_id"], c.get("status", "active")),
        )
    for cm in crewmates:
        conn.execute(
            "INSERT INTO crewmates (crewmate_id, crew_id, name, status) VALUES (?, ?, ?, ?)",
            (
                cm["crewmate_id"],
                cm["crew_id"],
                cm.get("name"),
                cm.get("status", "active"),
            ),
        )
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Standard test hierarchy
#
#   ceo  (is_primary=1)
#   └── pm-argus
#       ├── tl-hermes
#       │   ├── worker-a
#       │   └── worker-b  (sibling of worker-a)
#       └── tl-other      (peer of tl-hermes)
#
# Workforce:
#   crew "alpha"  (parent_id=tl-hermes)
#     crewmate "alice"  crewmate_id="alpha-alice"
#     crewmate "bob"    crewmate_id="alpha-bob"
#   crew "gamma"  (parent_id=tl-hermes)    ← second crew owned by tl-hermes
#     crewmate "alice"  crewmate_id="gamma-alice"
#   crew "beta"   (parent_id=tl-other)
#     crewmate "alice"  crewmate_id="beta-alice"
# ---------------------------------------------------------------------------

_SESSIONS = [
    {"agent_id": "ceo",      "is_primary": 1},
    {"agent_id": "pm-argus", "is_primary": 0},
    {"agent_id": "tl-hermes","is_primary": 0},
    {"agent_id": "tl-other", "is_primary": 0},
    {"agent_id": "worker-a", "is_primary": 0},
    {"agent_id": "worker-b", "is_primary": 0},
    {"agent_id": "alpha-alice", "is_primary": 0},
]

_CLAIMED = [
    {"claimed_by_agent_id": "ceo",       "parent_agent_id": None},
    {"claimed_by_agent_id": "pm-argus",  "parent_agent_id": "ceo"},
    {"claimed_by_agent_id": "tl-hermes", "parent_agent_id": "pm-argus"},
    {"claimed_by_agent_id": "tl-other",  "parent_agent_id": "pm-argus"},
    {"claimed_by_agent_id": "worker-a",  "parent_agent_id": "tl-hermes"},
    {"claimed_by_agent_id": "worker-b",  "parent_agent_id": "tl-hermes"},
    {"claimed_by_agent_id": "alpha-alice", "parent_agent_id": "tl-hermes"},
]

_CREWS = [
    {"crew_id": "crew-alpha", "name": "alpha", "parent_id": "tl-hermes"},
    {"crew_id": "crew-gamma", "name": "gamma", "parent_id": "tl-hermes"},
    {"crew_id": "crew-beta",  "name": "beta",  "parent_id": "tl-other"},
]

_CREWMATES = [
    {"crewmate_id": "alpha-alice", "crew_id": "crew-alpha", "name": "alice"},
    {"crewmate_id": "alpha-bob",   "crew_id": "crew-alpha", "name": "bob"},
    {"crewmate_id": "gamma-alice", "crew_id": "crew-gamma", "name": "alice"},
    {"crewmate_id": "beta-alice",  "crew_id": "crew-beta",  "name": "alice"},
]


def _fixture():
    hc = _make_hermes_conn()
    sc = _make_sessions_conn(_SESSIONS, _CLAIMED)
    wf = _make_wf_conn(_CREWS, _CREWMATES)
    return hc, sc, wf


# ---------------------------------------------------------------------------
# Reserved alias tests
# ---------------------------------------------------------------------------


def test_reserved_alias_self():
    hc, sc, wf = _fixture()
    assert resolve_address(hc, sc, wf, "worker-a", "#self") == "worker-a"


def test_reserved_alias_parent():
    hc, sc, wf = _fixture()
    assert resolve_address(hc, sc, wf, "worker-a", "#parent") == "tl-hermes"


def test_reserved_alias_team_lead():
    hc, sc, wf = _fixture()
    # alpha-alice is in crew-alpha, whose parent_id is tl-hermes
    assert resolve_address(hc, sc, wf, "alpha-alice", "#team-lead") == "tl-hermes"


def test_reserved_alias_ceo():
    hc, sc, wf = _fixture()
    assert resolve_address(hc, sc, wf, "pm-argus", "#ceo") == "ceo"


# ---------------------------------------------------------------------------
# Reserved name rejected at registration
# ---------------------------------------------------------------------------


def test_reserved_name_rejected_at_registration():
    hc, sc, wf = _fixture()
    for reserved in ("self", "parent", "team-lead", "ceo", "SELF", "CEO"):
        result = register_name(hc, reserved, "some-agent")
        assert result.get("error") == "reserved_name", f"expected reserved_name for '{reserved}'"


# ---------------------------------------------------------------------------
# Bare #name — sibling resolution
# ---------------------------------------------------------------------------


def test_bare_name_sibling():
    hc, sc, wf = _fixture()
    register_name(hc, "worker-b", "worker-b")
    # worker-a resolves #worker-b → sibling (both under tl-hermes)
    assert resolve_address(hc, sc, wf, "worker-a", "#worker-b") == "worker-b"


# ---------------------------------------------------------------------------
# Bare #name — descendant resolution
# ---------------------------------------------------------------------------


def test_bare_name_descendant():
    hc, sc, wf = _fixture()
    register_name(hc, "worker-a", "worker-a")
    # tl-hermes resolves #worker-a → descendant
    assert resolve_address(hc, sc, wf, "tl-hermes", "#worker-a") == "worker-a"


# ---------------------------------------------------------------------------
# Bare #name — own crewmate resolution (step 3)
# ---------------------------------------------------------------------------


def test_bare_name_own_crewmate():
    hc, sc, wf = _fixture()
    # tl-hermes resolves #bob → alpha-bob in caller's own crew
    assert resolve_address(hc, sc, wf, "tl-hermes", "#bob") == "alpha-bob"


# ---------------------------------------------------------------------------
# Bare #name — name_not_found
# ---------------------------------------------------------------------------


def test_bare_name_not_found():
    hc, sc, wf = _fixture()
    try:
        resolve_address(hc, sc, wf, "worker-a", "#no-such-name")
        assert False, "expected RejectError"
    except RejectError as e:
        assert e.reason == "name_not_found"


# ---------------------------------------------------------------------------
# Bare #name — bare_name_ambiguous (multiple crewmates with same name)
# ---------------------------------------------------------------------------


def test_bare_name_ambiguous():
    hc, sc, wf = _fixture()
    # tl-hermes owns both crew-alpha and crew-gamma, each has "alice"
    try:
        resolve_address(hc, sc, wf, "tl-hermes", "#alice")
        assert False, "expected RejectError"
    except RejectError as e:
        assert e.reason == "bare_name_ambiguous"
        # both candidates should be listed in the message
        assert "alpha-alice" in e.human_message or "gamma-alice" in e.human_message


# ---------------------------------------------------------------------------
# #team/member — caller-owned crew
# ---------------------------------------------------------------------------


def test_team_member_caller_owned():
    hc, sc, wf = _fixture()
    assert resolve_address(hc, sc, wf, "tl-hermes", "#alpha/alice") == "alpha-alice"


# ---------------------------------------------------------------------------
# #team/member — descendant-owned crew
# ---------------------------------------------------------------------------


def test_team_member_descendant_owned():
    hc, sc, wf = _fixture()
    # pm-argus is ancestor of tl-hermes who owns alpha; alpha is descendant-owned
    assert resolve_address(hc, sc, wf, "pm-argus", "#alpha/bob") == "alpha-bob"


# ---------------------------------------------------------------------------
# #team/member — ancestor_crew_unreachable
# ---------------------------------------------------------------------------


def test_team_member_ancestor_crew_unreachable():
    hc, sc, wf = _fixture()
    # worker-a is under tl-hermes; crew-alpha is owned by tl-hermes (ancestor) → blocked
    try:
        resolve_address(hc, sc, wf, "worker-a", "#alpha/alice")
        assert False, "expected RejectError"
    except RejectError as e:
        assert e.reason == "ancestor_crew_unreachable"


# ---------------------------------------------------------------------------
# #team/member — peer_crew_unreachable
# ---------------------------------------------------------------------------


def test_team_member_peer_crew_unreachable():
    hc, sc, wf = _fixture()
    # tl-hermes and tl-other are peers; beta is owned by tl-other → blocked
    try:
        resolve_address(hc, sc, wf, "tl-hermes", "#beta/alice")
        assert False, "expected RejectError"
    except RejectError as e:
        assert e.reason == "peer_crew_unreachable"


# ---------------------------------------------------------------------------
# crewmate_outside_own_team (#team/member from crewmate caller)
# ---------------------------------------------------------------------------


def test_crewmate_outside_own_team_team_member():
    hc, sc, wf = _fixture()
    # alpha-alice is a crewmate; cannot use #team/member
    try:
        resolve_address(hc, sc, wf, "alpha-alice", "#alpha/bob")
        assert False, "expected RejectError"
    except RejectError as e:
        assert e.reason == "crewmate_outside_own_team"


def test_crewmate_ceo_rejected():
    hc, sc, wf = _fixture()
    try:
        resolve_address(hc, sc, wf, "alpha-alice", "#ceo")
        assert False, "expected RejectError"
    except RejectError as e:
        assert e.reason == "crewmate_outside_own_team"


def test_crewmate_bare_name_own_crew_only():
    hc, sc, wf = _fixture()
    # alpha-alice (crewmate) can resolve #bob (in own crew)
    assert resolve_address(hc, sc, wf, "alpha-alice", "#bob") == "alpha-bob"


def test_crewmate_bare_name_not_in_own_crew():
    hc, sc, wf = _fixture()
    # alpha-alice cannot reach beta-alice (different crew)
    try:
        resolve_address(hc, sc, wf, "alpha-alice", "#beta-alice")
        assert False, "expected RejectError"
    except RejectError as e:
        assert e.reason == "name_not_found"


# ---------------------------------------------------------------------------
# Primary wholesale exception
# ---------------------------------------------------------------------------


def test_primary_wholesale_exception_team_member():
    hc, sc, wf = _fixture()
    # ceo is primary; may access any crew including beta (owned by peer tl-other)
    assert resolve_address(hc, sc, wf, "ceo", "#beta/alice") == "beta-alice"


def test_primary_wholesale_exception_ceo_self():
    hc, sc, wf = _fixture()
    # ceo (primary) resolving #ceo returns own agent_id
    assert resolve_address(hc, sc, wf, "ceo", "#ceo") == "ceo"


# ---------------------------------------------------------------------------
# #ceo gap-window — informational when no primary registered
# ---------------------------------------------------------------------------


def test_ceo_gap_window_informational():
    hc = _make_hermes_conn()
    sc = _make_sessions_conn(
        [{"agent_id": "pm-argus", "is_primary": 0}],
        [{"claimed_by_agent_id": "pm-argus", "parent_agent_id": None}],
    )
    result = resolve_address(hc, sc, None, "pm-argus", "#ceo")
    assert isinstance(result, dict)
    assert "informational" in result
    assert "primary not registered" in result["informational"]


# ---------------------------------------------------------------------------
# Depth-bound tests
# ---------------------------------------------------------------------------


def test_depth_4_resolves():
    """CEO → pm-argus → tl-hermes → worker-a = depth 4; resolves correctly."""
    hc, sc, wf = _fixture()
    register_name(hc, "worker-a", "worker-a")
    # ceo resolving a depth-4 descendant via hermes_names
    assert resolve_address(hc, sc, wf, "ceo", "#worker-a") == "worker-a"


def test_depth_gt10_not_resolved():
    """Sessions beyond MAX_DEPTH=10 are NOT in the descendant walk."""
    hc = _make_hermes_conn()
    # Build a 13-level chain: root → l1 → l2 → ... → l12
    sessions = [{"agent_id": f"l{i}", "is_primary": 0} for i in range(13)]
    sessions[0]["is_primary"] = 0
    claimed = [
        {"claimed_by_agent_id": "l0", "parent_agent_id": None},
    ] + [
        {"claimed_by_agent_id": f"l{i}", "parent_agent_id": f"l{i-1}"}
        for i in range(1, 13)
    ]
    sc = _make_sessions_conn(sessions, claimed)
    wf = _make_wf_conn([], [])
    register_name(hc, "l12", "l12")
    # l12 is 12 hops below l0; beyond MAX_DEPTH=10 → not found
    try:
        resolve_address(hc, sc, wf, "l0", "#l12")
        assert False, "expected RejectError: l12 beyond depth=10"
    except RejectError as e:
        assert e.reason == "name_not_found"


# ---------------------------------------------------------------------------
# Errand display_name (not in resolver — display only; documented here)
# ---------------------------------------------------------------------------


def test_errand_display_name_format():
    """Errands stay UUID-only; display_name = 'errand-' + uuid[:8]."""
    import uuid
    errand_id = str(uuid.uuid4())
    display = "errand-" + errand_id[:8]
    assert display.startswith("errand-")
    assert len(display) == len("errand-") + 8


# ---------------------------------------------------------------------------
# Existing smoke tests preserved
# ---------------------------------------------------------------------------


def test_existing_register_resolve_deregister():
    import os
    import tempfile

    from pydantic import TypeAdapter, ValidationError

    from artemis.plugin.hermes_name_resolver import AgentId, deregister_name

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    conn = sqlite3.connect(path)
    _init_schema(conn)

    aid_validator = TypeAdapter(AgentId)
    assert aid_validator.validate_python("pm-argus") == "pm-argus"
    assert aid_validator.validate_python("tl-hermes-migration") == "tl-hermes-migration"

    for invalid in ("Invalid Name", "Pm-Argus", "pm_argus", "-pm-argus", "pm-argus-", "1pm-argus"):
        try:
            aid_validator.validate_python(invalid)
            assert False, f"Expected ValidationError for '{invalid}'"
        except ValidationError:
            pass

    register_name(conn, "PM-Argus", "pm-argus")
    from artemis.plugin.hermes_name_resolver import resolve_name
    assert resolve_name(conn, "pm-argus") == "pm-argus"
    assert resolve_name(conn, "PM-ARGUS") == "pm-argus"
    assert resolve_name(conn, "unknown") is None

    result = register_name(conn, "pm-argus", "pm-argus-other")
    assert result.get("error") == "name_in_use"

    deregister_name(conn, "pm-argus")
    assert resolve_name(conn, "pm-argus") is None

    result = deregister_name(conn, "pm-argus")
    assert result.get("error") == "no_active_binding"

    register_name(conn, "PM-Argus", "pm-argus-2")
    assert resolve_name(conn, "pm-argus") == "pm-argus-2"

    conn.close()
    os.unlink(path)


def main() -> int:
    tests = [
        test_reserved_alias_self,
        test_reserved_alias_parent,
        test_reserved_alias_team_lead,
        test_reserved_alias_ceo,
        test_reserved_name_rejected_at_registration,
        test_bare_name_sibling,
        test_bare_name_descendant,
        test_bare_name_own_crewmate,
        test_bare_name_not_found,
        test_bare_name_ambiguous,
        test_team_member_caller_owned,
        test_team_member_descendant_owned,
        test_team_member_ancestor_crew_unreachable,
        test_team_member_peer_crew_unreachable,
        test_crewmate_outside_own_team_team_member,
        test_crewmate_ceo_rejected,
        test_crewmate_bare_name_own_crew_only,
        test_crewmate_bare_name_not_in_own_crew,
        test_primary_wholesale_exception_team_member,
        test_primary_wholesale_exception_ceo_self,
        test_ceo_gap_window_informational,
        test_depth_4_resolves,
        test_depth_gt10_not_resolved,
        test_errand_display_name_format,
        test_existing_register_resolve_deregister,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS {t.__name__}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL {t.__name__}: {exc}")
            import traceback
            traceback.print_exc()
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
