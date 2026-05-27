# rename-pending.md — structural namespace refs logged for Phase 10 sweep

Phase 10 will atomically flip `argus` → `artemis` package name, `~/.argus/` → `~/.artemis/`,
and `argus-ctl` → `artemis-ctl`. This file records structural refs touched in each phase
that cannot be flipped yet.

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
