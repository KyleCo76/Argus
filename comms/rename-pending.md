# rename-pending.md — structural name log

## argus_exemptions (Phase 7, 2026-05-28)

**Decision:** BORN-CORRECT ADD (not a rename).

**Investigation:**
- Searched `sentinel_exemptions`, `argus_exemptions`, `exemptions` across:
  - `argus/db/migrations/` — no matches in any migration file
  - `argus/sentinel/` — no matches
  - `argus/` — no matches anywhere
- Neither `sentinel_exemptions` nor `argus_exemptions` existed in any migration, column, or code.
- V1-era planning referenced `sentinel_exemptions` but the column was never shipped.

**Action taken:** Created migration `0018_argus_exemptions.sql` adding `claimed_sessions.argus_exemptions TEXT` (JSON array of exempt Sentinel role names).

**Migration file:** `argus/db/migrations/0018_argus_exemptions.sql`
**Owner:** phase7-resources-w1
**Date:** 2026-05-28
