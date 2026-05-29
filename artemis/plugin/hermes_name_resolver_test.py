"""Smoke-test: hermes_name_resolver schema init + register/resolve/deregister cycle."""
import os
import sqlite3
import tempfile

from pydantic import TypeAdapter, ValidationError

from artemis.plugin.hermes_name_resolver import (
    AgentId,
    _init_schema,
    deregister_name,
    register_name,
    resolve_name,
)


def main() -> int:
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    conn = sqlite3.connect(path)
    _init_schema(conn)

    aid_validator = TypeAdapter(AgentId)

    # Valid agent IDs
    assert aid_validator.validate_python("pm-argus") == "pm-argus"
    assert aid_validator.validate_python("tl-hermes-migration") == "tl-hermes-migration"
    long_name = "cc-endpoint-binding-investigation-w1"
    assert aid_validator.validate_python(long_name) == long_name
    assert aid_validator.validate_python("ceo-1") == "ceo-1"

    # Invalid agent IDs
    for invalid in ("Invalid Name", "Pm-Argus", "pm_argus", "-pm-argus", "pm-argus-", "1pm-argus"):
        try:
            aid_validator.validate_python(invalid)
            assert False, f"Expected ValidationError for '{invalid}'"
        except ValidationError:
            pass

    # register + resolve (case-insensitive lookup)
    register_name(conn, "PM-Argus", "pm-argus")
    assert resolve_name(conn, "pm-argus") == "pm-argus"
    assert resolve_name(conn, "PM-ARGUS") == "pm-argus"

    # unknown name → None
    assert resolve_name(conn, "unknown") is None

    # duplicate register → error
    result = register_name(conn, "pm-argus", "pm-argus-other")
    assert result.get("error") == "name_in_use", f"Expected name_in_use, got {result}"

    # deregister then resolve → None
    deregister_name(conn, "pm-argus")
    assert resolve_name(conn, "pm-argus") is None

    # deregister with no active binding → idempotent error
    result = deregister_name(conn, "pm-argus")
    assert result.get("error") == "no_active_binding"

    # rebind after deregister OK
    register_name(conn, "PM-Argus", "pm-argus-2")
    assert resolve_name(conn, "pm-argus") == "pm-argus-2"

    conn.close()
    os.unlink(path)
    print("PASS: hermes_name_resolver smoke")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
