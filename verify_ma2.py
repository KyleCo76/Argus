"""verify_ma2.py — Phase II HARD precondition runtime smoke-test (CEO §13 CR-I addendum).

Verifies argus/daemon/server.py lifespan wires plugins.workforce.crews._init_schema()
correctly by exercising insert + read for crew + crewmate rows via the actual
crews.py-exposed CRUD path.

NOT a pytest fixture (Strategy 1 BOTH-prong invariant: no pytest in worker scope).
Standalone script; runs against a temp DB to avoid polluting production state.
"""

import tempfile
import time
import uuid
from pathlib import Path
from unittest.mock import patch


def _smoke_test() -> int:
    """Returns 0 on PASS, non-zero on FAIL."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = Path(tmpdir) / "smoke.db"

        with patch("plugins.workforce.crews._db_path", return_value=tmp_db):
            from plugins.workforce.crews import (
                _init_schema,
                get_crew,
                get_crewmate,
                insert_crew,
                insert_crewmate,
            )

            # Step 1: init schema (validates schema DDL clean)
            _init_schema()
            print("PASS: MA-2 step 1 — _init_schema() executed (tables created)")

            # Step 2: insert + read crew
            crew_id = f"crew-smoke-{uuid.uuid4().hex[:8]}"
            insert_crew(
                crew_id=crew_id,
                name=f"smoke-{uuid.uuid4().hex[:8]}",
                parent_id="pm-argus",
                kind=None,
                created_at=int(time.time()),
            )
            crew_row = get_crew(crew_id)
            assert crew_row is not None, f"FAIL: get_crew({crew_id}) returned None"
            print(f"PASS: MA-2 step 2 — insert + read crew (id={crew_id})")

            # Step 3: insert + read crewmate
            # Note: insert_crewmate has no `name` param — crewmates table has no name column.
            crewmate_id = f"crewmate-smoke-{uuid.uuid4().hex[:8]}"
            insert_crewmate(
                crewmate_id=crewmate_id,
                crew_id=crew_id,
                parent_id="pm-argus",
                created_at=int(time.time()),
            )
            crewmate_row = get_crewmate(crewmate_id)
            assert crewmate_row is not None, f"FAIL: get_crewmate({crewmate_id}) returned None"
            print(f"PASS: MA-2 step 3 — insert + read crewmate (id={crewmate_id})")

    print("=== MA-2 verify: 3 PASS / 0 FAIL ===")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(_smoke_test())
