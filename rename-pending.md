# rename-pending.md — structural namespace refs logged for Phase 10 sweep

Phase 10 will atomically flip `argus` → `artemis` package name, `~/.argus/` → `~/.artemis/`,
and `argus-ctl` → `artemis-ctl`. This file records structural refs touched in each phase
that cannot be flipped yet.

## Phase 2 Track A (phase-2-eventbus-w1)

- `argus/plugin/event_router.py` — package under `argus.*`; rename in Phase 10.
- Event name constants `argus.breaker.tripped`, `argus.session.*`, `argus.plugin.failed`,
  `argus.budget.threshold_crossed` — namespace `argus.*`; Phase 10 decision pending.
- PROVISIONAL `argus.crew.created` / `argus.crew.crewmate_added` /
  `argus.crew.crewmate_removed` event names — pm-artemis replaces with canonical
  names at Wave-3 boundary before Phase 4/5/6/9 callers emit call-sites.
- `_BREAKER_TRIPPED = "argus.breaker.tripped"` constant — update when namespace confirmed.

## Phase 1 (phase-1-schema-w1)

No structural refs (`argus`/`~/.argus/`) were introduced that need Phase 10 renaming beyond
what already exists in the codebase. New files added:

- `argus/errors.py` — package under `argus.*`; rename in Phase 10.
- `argus/config.py` — package under `argus.*`; uses `ARGUS_CONFIG_DIR` env var and
  `~/.argus/` config root; both flip in Phase 10.
- `argus/db/migrations/0010–0015_*.sql` — schema migrations; no namespace in SQL.
- Config yaml files at `~/.argus/sentinel.yaml`, `~/.argus/budget.yaml`,
  `~/.argus/bash.yaml`, `~/.argus/event-bus.yaml` — path flips in Phase 10.
- `argus/daemon/mcp_server.py` — new tool `artemis_config_reload` is already born-correct
  (`artemis_` prefix); no rename needed.

## Phase 2 Track B (phase-2-resolver-w1)

- `argus/plugin/hermes_name_resolver.py` — extended with T1 §2 model; package under `argus.*`; rename in Phase 10.
- `argus/plugin/workforce_name_accessor.py` — new core-internal read-only workforce accessor; package under `argus.*`; reads `~/.argus/plugins/workforce/crews.db` (path flips in Phase 10).
- `argus/plugin/hermes_name_resolver_t1s2_test.py` — test module; package under `argus.*`; rename in Phase 10.

## Phase 2 Track C (phase-2-authority-w1)

- `argus/permissions/rules.py` — package under `argus.*`; new predicates
  `crew_create_self_only_rule` and `lifecycle_authority_rule` + new
  `PermissionSubCode` entries `CREW_OP_SELF_ONLY`/`PEER_LIFECYCLE_DENIED`;
  rename in Phase 10.
- `argus/permissions/rules_phase2_test.py` — test file under `argus.*`; rename in Phase 10.
- `plugins/workforce/crews.py` — `_db_path()` returns `~/.argus/plugins/workforce/crews.db`;
  path flips in Phase 10.
- `plugins/workforce/crews_tools.py` — no new structural `argus`/`~/.argus/` refs introduced.
- `plugins/workforce/spawn_crewmate_collision_test.py` — test file; no structural refs.
