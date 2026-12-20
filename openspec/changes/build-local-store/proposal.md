## Why
A local ops tool needs durable state that survives restarts and works
offline: draft request bundles, a queue of submissions waiting for the org,
cached receipts, and cached read-only views. The org's persistence is
PostgreSQL-only (six `*_postgres.py` adapters and seven SQL migrations using
`timestamptz`, `FOR UPDATE` and `text[]`), so porting it to SQLite would
duplicate security-critical tables. The local tool's own data is different
and small, and fits SQLite.

## What Changes
- Add a local store behind a small interface, with a SQLite implementation
  using the standard library and an in-memory fake for tests.
- Tables: bundles (drafts), outbox (pending submissions), receipts (cache),
  projection cache (read-only org views), local conversations (local mode
  only), and a schema version table.
- Add an idempotent, atomic outbox keyed by bundle digest.
- Version the schema with numbered migrations; refuse a newer schema.
- Never store credentials, tokens or signing keys in the store.

## Capabilities
### New Capabilities
- `local-store`: non-authoritative local state, outbox semantics, migrations, hygiene.

### Modified Capabilities
(none)

## Impact
- New local store package and migrations; no change to the gateway or the
  existing PostgreSQL adapters.
- No new third-party dependency (stdlib `sqlite3`).
- Depends on the bundle schema from `define-request-bundle-and-approval-receipt`.
- Out of scope: syncing with the org (`build-org-connector`), encryption at
  rest beyond file permissions, and shared multi-user local databases.
