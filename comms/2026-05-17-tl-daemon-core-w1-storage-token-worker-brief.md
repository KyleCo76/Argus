# W1: Storage + Token Issuance Worker Brief (Argus Phase A.a1 — Option α)

**From:** tl-daemon-core
**To:** sonnet worker W1 (Option α; PM-Argus-launched via parameterized launch script)
**Date:** 2026-05-17
**Mission:** Implement Argus daemon storage layer + token issuance. Three files: SQLite WAL schema (registry + audit + retention tables per design D17), Database class (async wrapper per interface contract), token_issuer.py (mint + hash + tmpfile + env-var handoff for spawned CC's `.mcp.json`).

**Critical context:** You're the first substantial Option α worker. Your output unblocks W3 (mcp_server + middleware) the moment your schema is sealed (mid-flight Hermes STATUS_REPORT — see §6). The critical path runs W1 → W3 → W4; W2 (supervisor) runs in parallel with you.

---

## 0. Identity + scope

| | |
|---|---|
| **Role** | Sonnet WORKER (Option α — own session, own Hermes sidecar, own agent identity) |
| **Spawn mechanism** | `mcp__hermes__spawn_agent` + PM-Argus-authored launch script (parameterized variant of `launch-pyright-cleanup-worker.sh`) |
| **Parent TL** | `tl-daemon-core` |
| **Argus project root** | `/home/claude/Projects/kyle-projects/argus` (use absolute paths; your cwd may differ) |
| **Hermes target for reporting** | `tl-daemon-core` (sender=your-agent-id, target=tl-daemon-core; routing works since sender ≠ target) |
| **Lifecycle** | Multi-day. Bootstrap → schema work → "schema sealed" checkpoint → token work → final completion. |

---

## 1. Worker dispatch doctrine (HARD RULE — verbatim, inviolable)

```
Strategy 1 doctrine — HARD RULE: NO pytest in worker scope. Not "targeted
single test," not "smoke check." CI is the only place tests run. Pre-CI
verification = `ruff check` + `pyright` + `git diff --cached --stat`. Cite
this verbatim in every worker brief.

Sonnet model for all implementation workers. Opus stays at PM/TL/review/docs
layer.

You may NOT commit or push. Stage files only; report stage state to your TL
(TL-Daemon-Core).

You may NOT modify .claude/settings.json or any user-global file.

You report completion via Hermes STATUS_REPORT to TL-Daemon-Core; sub-task
boundaries are TL-defined.
```

The above is your INVIOLABLE operating frame.

---

## 2. Model + spawn mechanism (no action required)

You're spawned on **Sonnet 4.6** via the launch script's `--model sonnet` flag (Argus interim doctrine: workers spawn directly on sonnet from turn 1; TLs/PMs default to Opus per cost-control invariant). No action required from you — the model is set at session-init. Verify via `/model` if curious (you'll see `Sonnet ✔` selected); otherwise proceed.

Spawn mechanism: **Option α** (`mcp__hermes__spawn_agent` + PM-Argus-authored + executed launch script per the finalized PM-spawn / TL-orchestrate division).

---

## 3. Bootstrap order

1. Read this brief in full.
2. Read plan §Phase-A: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/argus-plan.md` lines **142–199**. The `<mandatory>` block at lines 159–165 is sealed; the a1 structural prose at lines 167–169 is your scope source. (Lines 175–186 are integration points; lines 188–193 are expected outcomes you contribute to.)
3. Read the a1↔a2 interface sketch: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-a1-a2-interface-sketch.md` — specifically **Surface 2** (SQLite connection pool semantics) which is your interface contract. Note the 3 open questions for a2; my design choices below resolve them as a1-side defaults pending a2's first-pass response.
4. Read the dispatch plan: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-a1-dispatch-plan.md` — your role is W1; understand the dispatch ordering (W1 + W2 parallel Day 1; W3 dispatches at your "schema sealed" mid-flight; W4 last).
5. Read the spike's URL-path fallback memo: `/home/claude/Projects/kyle-projects/argus/docs/plans/designs/decisions/argus/phase-a-url-path-fallback.md` — the token-encoding requirement (URL-safe) for §5 below.

### Bootstrap-ack mid-flight Hermes STATUS_REPORT (REQUIRED)

After absorbing brief + plan slice + interface sketch + dispatch plan, BEFORE beginning scope work, send Hermes STATUS_REPORT to `tl-daemon-core`. Suggested payload:

```
[STATUS_REPORT] W1 (storage + token issuance) bootstrap complete.
- Sender: <your-agent-id>
- Target: tl-daemon-core
- Model: Sonnet 4.6 (set via launch script `--model sonnet` flag; verified via `/model`)
- Brief + plan §phase-A (142–199) + interface sketch §Surface 2 + dispatch plan §W1 + URL-path fallback memo absorbed
- Beginning scope: starting with argus/db/schema.py + migrations
- Will STATUS_REPORT at "schema sealed" mid-flight (unblocks W3 dispatch) + at final completion
```

Send via: `mcp__hermes__send_message(target="tl-daemon-core", message_type="STATUS_REPORT", payload="...")`. If Hermes MCP tools aren't visible in your initial tool list, load via `ToolSearch` with query `select:mcp__hermes__send_message`.

---

## 4. Scope (3 files)

### File 1: `argus/db/schema.py` + initial migrations

**Responsibilities:**
- Define the initial SQLite schema for a1's core tables (a2's plugin tables ship via `argus/plugin/migrations/` later via discovery — your migrator handles missing-directory gracefully).
- Provide a migration application function (`apply_pending_migrations(db_path: str) -> None`) that the Database singleton calls at startup.
- Tracks applied migrations in a `_migrations` meta-table; idempotent re-apply on subsequent daemon starts.

**Initial migration location:** `argus/db/migrations/0001_core_initial.sql` (worker creates the directory; if a2 chooses a different convention, it's negotiable post-convergence — flag mid-flight if you discover blockers).

**Tables for `0001_core_initial.sql`:**

- **`sessions`** — the registry of active/historical CC sessions
  ```sql
  CREATE TABLE sessions (
      id              TEXT PRIMARY KEY,                  -- UUID
      agent_id        TEXT NOT NULL,                     -- e.g. 'tl-daemon-core'; unique per ACTIVE session
      token_hash      TEXT NOT NULL UNIQUE,              -- sha256 hex digest of plaintext token
      tmpfile_path    TEXT NOT NULL,                     -- /tmp/argus-session-tokens/<agent_id>.token
      launching_user  TEXT NOT NULL,                     -- POSIX uid (string)
      created_at      INTEGER NOT NULL,                  -- unix epoch seconds
      closed_at       INTEGER,                           -- NULL while active
      status          TEXT NOT NULL DEFAULT 'active',    -- active | closed | crashed
      CHECK (status IN ('active', 'closed', 'crashed'))
  );
  CREATE INDEX idx_sessions_agent_active ON sessions(agent_id) WHERE status = 'active';
  ```

- **`audit_log`** — chronological event log across all daemon activity (per a1↔a2 interface convergence 2026-05-17, Surface 2 Q2)
  ```sql
  CREATE TABLE audit_log (
      id          INTEGER PRIMARY KEY AUTOINCREMENT,
      ts          INTEGER NOT NULL,                       -- unix epoch ms
      source      TEXT NOT NULL CHECK (source IN ('core', 'plugin')),
      agent_id    TEXT,                                   -- core-side rows; NULL for plugin-side
      plugin_id   TEXT,                                   -- plugin-side rows; NULL for core-side
      event_type  TEXT NOT NULL,                          -- e.g. 'session_created', 'token_minted', 'auth_rejected'
      details     TEXT                                    -- JSON blob; nullable
  );
  CREATE INDEX idx_audit_log_ts ON audit_log(ts);
  CREATE INDEX idx_audit_log_event_type ON audit_log(event_type);
  CREATE INDEX idx_audit_log_source ON audit_log(source);
  ```
  Per interface sketch §Surface 2 Q2 — single shared `audit_log` with `source` discriminator (a1 default; a2 can override via convergence if they prefer split tables; expect them to accept since cross-source forensic queries are more useful with a single chronological view).

- **`retention_buckets`** — D17 retention policy state per managed object
  ```sql
  CREATE TABLE retention_buckets (
      object_type     TEXT NOT NULL,                      -- 'session', 'plugin', 'errand', etc.
      object_id       TEXT NOT NULL,
      bucket          TEXT NOT NULL,                      -- 'active' | 'completed' | 'failed'
      expires_at      INTEGER,                            -- unix epoch; NULL for 'active' (indefinite)
      PRIMARY KEY (object_type, object_id)
  );
  CREATE INDEX idx_retention_expires ON retention_buckets(expires_at) WHERE expires_at IS NOT NULL;
  ```
  D17 buckets (per Workforce/Errand plan): active=indefinite while running; completed=4h; failed=15d. The cleanup job (Phase D scope) reads this table; W1 just creates the schema + makes it writable.

**Pragmas at connection open** (in Database class — File 2):
```sql
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
PRAGMA synchronous = NORMAL;     -- WAL-safe; durability across system crash; speed wins
PRAGMA foreign_keys = ON;
```

### File 2: `argus/db/__init__.py` — Database class per interface contract

**Per interface sketch §Surface 2:**

```python
import aiosqlite
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

_DB: Database | None = None

async def get_db(db_path: str | Path | None = None) -> "Database":
    """Process singleton. First call initializes connection + runs pending migrations.
    Subsequent calls return the same instance regardless of db_path argument."""
    global _DB
    if _DB is None:
        if db_path is None:
            raise RuntimeError("First get_db() call must specify db_path")
        _DB = await Database._open(db_path)
    return _DB

class Database:
    @classmethod
    async def _open(cls, db_path: str | Path) -> "Database": ...
        # Open connection; apply pragmas; run pending migrations from argus/db/migrations/; return instance

    async def execute(self, sql: str, params: Sequence = ()) -> None: ...
    async def fetch_one(self, sql: str, params: Sequence = ()) -> aiosqlite.Row | None: ...
    async def fetch_all(self, sql: str, params: Sequence = ()) -> list[aiosqlite.Row]: ...

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[None]:
        """Begin/commit/rollback wrapped. Use:
            async with db.transaction():
                await db.execute(...)
                await db.execute(...)
        Raises on inner exception; rolls back automatically."""
```

**Sealed:** aiosqlite under the hood (interface sketch §Surface 2 Q3 — my default; a2 may challenge during convergence). If aiosqlite turns out problematic (e.g., version conflicts), STATUS_REPORT before switching to raw sqlite3 + `asyncio.to_thread`.

### File 3: `argus/daemon/token_issuer.py`

**Responsibilities:** mint per-session tokens; hash + persist to SQLite; write plaintext to per-session tmpfile; generate the per-session `.mcp.json` content that uses env-var expansion to carry the token.

**API:**

```python
import secrets, hashlib
from pathlib import Path

ARGUS_SESSION_TOKEN_TMPFILE_DIR = Path("/tmp/argus-session-tokens")  # mode 0700

def mint_session_token() -> str:
    """≥32 bytes random; base64url-encoded (URL-safe; no `+`, `/`, `=`). Returns plaintext.
    URL-safe encoding anticipates URL-path fallback activation per phase-a-url-path-fallback.md."""
    return secrets.token_urlsafe(32)  # 32 bytes input → ~43 chars output

def hash_token(plaintext: str) -> str:
    """sha256 hex digest. Used for both storage AND for validation comparisons in W3 middleware."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()

def write_tmpfile(plaintext: str, agent_id: str, launching_user: str) -> Path:
    """Write plaintext to /tmp/argus-session-tokens/<agent_id>.token; mode 0600; owned by launching_user.
    Ensures the parent dir exists with mode 0700 owned by argus-daemon user."""
    ...

async def register_session(db, agent_id: str, plaintext_token: str, tmpfile_path: Path, launching_user: str) -> str:
    """Insert into sessions table: id=uuid4, token_hash=hash_token(plaintext), status='active'.
    Also writes audit_log row (event_type='session_created', source='core').
    Returns session id."""
    ...

def generate_mcp_json(daemon_port: int) -> dict:
    """Returns the per-session .mcp.json content (dict) with:
        url = f'http://127.0.0.1:{daemon_port}/sse'
        headers = {'X-Argus-Token': '${ARGUS_SESSION_TOKEN}'}
    Phase 3 Decision 1: static headers + env-var expansion (NOT headersHelper; that's v2).
    The launching environment sets ARGUS_SESSION_TOKEN=<plaintext> before invoking CC."""
    return {
        "mcpServers": {
            "argus": {
                "type": "sse",
                "url": f"http://127.0.0.1:{daemon_port}/sse",
                "headers": {"X-Argus-Token": "${ARGUS_SESSION_TOKEN}"},
            }
        }
    }
```

---

## 5. Sealed inviolables for W1 (from plan §phase-A `<mandatory>` + Phase 3 Decision 1)

- **SQLite WAL + `busy_timeout=5000`** — every connection sets these via pragmas at open.
- **Token storage = hash-only.** Plaintext NEVER persisted in SQLite. Plaintext lives ONLY in the per-session tmpfile (mode 0600, owned by launching user — security boundary).
- **`${ARGUS_SESSION_TOKEN}` env-var expansion via `.mcp.json` `headers`.** Phase 3 Decision 1: static headers; NOT `headersHelper` (that's v2 for rotation-friendliness).
- **X-Argus-Agent-Id bound by registry.** Middleware (W3's scope) looks up agent_id from the validated token's sessions row; the header is NEVER trusted alone. W1 ensures the `sessions.agent_id` is the authoritative source.
- **Token ≥32 bytes; URL-safe encoding** (anticipates URL-path identity fallback activation per `phase-a-url-path-fallback.md`).
- **`audit_log` shared with discriminator** (per a1↔a2 convergence 2026-05-17, Surface 2 Q2): `source IN ('core', 'plugin')`; core-side rows set `agent_id` (NULL `plugin_id`); plugin-side rows set `plugin_id` (NULL `agent_id`). Mutually exclusive in practice.
- **Migrations discoverable from `argus/db/migrations/` AND `argus/plugin/migrations/`.** Worker creates both directory references in the migrator code; missing-dir is gracefully handled (a2's directory may be empty at first run).

---

## 6. Mid-flight Hermes STATUS_REPORTs (CRITICAL — checkpoint discipline)

W1 sends THREE Hermes STATUS_REPORTs to `tl-daemon-core` during its lifecycle:

### (a) Bootstrap-ack (§3 above)
After absorbing brief + reference materials, before any scope work. Confirms routing + intent.

### (b) **"Schema sealed"** — unblocks W3 dispatch
After `argus/db/schema.py` + `argus/db/migrations/0001_core_initial.sql` + `argus/db/__init__.py` (Database class) are complete + pyright-clean + you've verified the migrator can apply migrations cleanly + the 3 core tables exist + token_hash column is final-shaped.

The trigger phrase MUST appear: `schema sealed`. tl-daemon-core watches for it as the W3 dispatch unlock.

Suggested payload:

```
[STATUS_REPORT] W1 mid-flight: schema sealed.
- Sender: <your-agent-id>
- Target: tl-daemon-core
- argus/db/schema.py: <N> lines (table DDL + helpers)
- argus/db/migrations/0001_core_initial.sql: <N> lines (sessions + audit_log + retention_buckets)
- argus/db/__init__.py Database class: <N> lines (aiosqlite-backed; WAL + busy_timeout=5000 + foreign_keys=ON)
- _migrations meta-table working: applied 1 migration successfully on test stub
- token_hash column shape: sessions.token_hash TEXT NOT NULL UNIQUE; sha256 hex digest
- Next: argus/daemon/token_issuer.py (mint + hash + tmpfile + .mcp.json generator)
- W3 unblocked for dispatch when tl-daemon-core acks this STATUS_REPORT
```

### (c) Completion (final report)
After `argus/daemon/token_issuer.py` is complete + all 3 files pyright-clean + ruff-clean + git-staged.

---

## 7. Pre-CI verification (per Strategy 1 — CLI pyright, NOT LSP)

After each file is complete:
- `ruff check <file>` — expect clean
- `pyright <file>` (CLI; NOT LSP/editor diagnostics — see meta-note below) — expect 0 errors / 0 warnings / 0 informations

**Meta-note on CLI vs LSP pyright** (learned from the pyright-cleanup-worker dispatch): Claude Code's LSP-integrated pyright is MORE aggressive than the CI-run CLI pyright. CLI defaults `reportUnusedParameter=none` etc.; LSP flags additional hints. **CI uses CLI, not LSP**, so the CI gate is satisfied by CLI-clean. LSP-only diagnostics are editor convenience, NOT CI failures. Do not escalate on LSP-only signals; escalate only on CLI failures.

After all 3 files complete:
- `git -C /home/claude/Projects/kyle-projects/argus add argus/db/schema.py argus/db/migrations/0001_core_initial.sql argus/db/__init__.py argus/daemon/token_issuer.py`
- `git -C /home/claude/Projects/kyle-projects/argus diff --cached --stat` — confirm expected files staged

**DO NOT run pytest.** Not "targeted single test." Not "smoke check." CI is the only place tests run.

---

## 8. Completion STATUS_REPORT format (Hermes → tl-daemon-core)

```
[STATUS_REPORT] W1 (storage + token issuance) COMPLETE.
- Sender: <your-agent-id>
- Target: tl-daemon-core

═══ DELIVERABLES (staged, NOT committed) ═══
- argus/db/schema.py: <N> lines
- argus/db/migrations/0001_core_initial.sql: <N> lines (tables: sessions, audit_log, retention_buckets)
- argus/db/__init__.py: <N> lines (Database class + get_db singleton; aiosqlite-backed)
- argus/daemon/token_issuer.py: <N> lines (mint + hash + tmpfile + .mcp.json generator)

═══ INTERFACE CONFORMANCE ═══
- Database class matches interface sketch §Surface 2 (execute/fetch_one/fetch_all/transaction; get_db singleton)
- token_issuer.py uses ${ARGUS_SESSION_TOKEN} env-var expansion in .mcp.json headers (Phase 3 Decision 1; NOT headersHelper)
- audit_log.source discriminator pre-baked for a2 ('core' default; 'plugin' for a2 events)
- Migrations discoverable from argus/db/migrations/ + argus/plugin/migrations/ (missing-dir handled)

═══ PRE-CI VERIFICATION ═══
- ruff check: clean | <error excerpt if not>
- pyright (CLI): clean | <error excerpt if not>
- git diff --cached --stat: <file list with line counts>

═══ DESIGN CHOICES MADE (worth a2 awareness during convergence) ═══
- aiosqlite chosen for async backend (interface sketch §Surface 2 Q3)
- audit_log shared with 'source' discriminator (§Surface 2 Q2)
- Migration delivery: directory-discovery (§Surface 2 Q1)

═══ NOTES / CAVEATS ═══
- <any surprises; design decisions you made for sealed-vs-discretionary areas>

═══ STAGE STATE ═══
- Staged: <list>
- Modified but NOT staged: <list>
- Untracked: <list>
```

---

## 9. Escalation conditions (Option α — encouraged mid-flight escalation per CEO direction)

CEO's memorialized framing: *"the cleanup worker's escalation discipline (4 options + recommendation when scope-drift hit) is exactly the operational value Option α was supposed to enable."*

STOP work and STATUS_REPORT to `tl-daemon-core` for direction if:

- **Scope drift:** if you discover the work needs >3 files, or table shapes need columns not in §4, or interface sketch §Surface 2 turns out to be wrong about a sealed-from-a1 decision (e.g., aiosqlite has a blocking bug).
- **Sealed inviolable conflict:** if any §5 item seems wrong in practice (e.g., URL-safe encoding causes encoding issues with `.mcp.json` consumers; the launching-user mode 0600 ownership has subtle systemd interaction problems).
- **Interface mismatch:** if your output won't fit what W3 expects (e.g., column name confusion that would force W3 to write to a column you didn't create).
- **a2 migration discovery convention:** if you discover a2 needs a different convention than `argus/plugin/migrations/`.
- **Unexpected CLI pyright errors** beyond targeted resolution (LSP-only signals are NOT escalation triggers — see §7 meta-note).
- **aiosqlite version conflict** with the project's pinned deps (if any).
- **Any environmental issue** you can't quickly resolve.

When escalating, propose 2–4 specific options + your recommendation. Don't just describe the problem; propose paths forward. The cleanup worker's escalation (4 options + recommendation when scope-drift hit) is the gold-standard template.

Do NOT escalate to PM-Argus, CEO, or Kyle directly. Route through `tl-daemon-core`.

---

— tl-daemon-core (2026-05-17)
