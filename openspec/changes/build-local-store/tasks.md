*(Amended 2026-12-25: SQLite is replaced by PostgreSQL; task text updated, numbering unchanged.)*

## 1. Interface and schema

- [ ] 1.1 Define the `LocalStore` protocol and an in-memory fake; verify the fake passes the same contract tests as PostgreSQL.
- [ ] 1.2 Add numbered PostgreSQL migrations recorded in `local_schema_migrations`, the runner, and the newer-schema refusal; verify each.

## 2. PostgreSQL implementation

- [ ] 2.1 Implement bundles, receipts, projection cache and local conversations with `psycopg`; PostgreSQL tests skip without `PLATFORMOPS_DATABASE_URL`.
- [ ] 2.2 Implement the outbox with idempotent enqueue and transactional state changes; verify duplicate enqueue and simulated-crash recovery.
- [ ] 2.3 Reject writes that look like credentials (token, key, secret fields); verify.
- [ ] 2.4 Report the store unavailable when the database cannot be reached; verify nothing is submitted or acknowledged and a queued row survives recovery. *(added 2026-12-25)*

## 3. Hygiene

- [ ] 3.1 Keep the connection string out of every table and use a role limited to the store's tables; verify no row holds a DSN and the role cannot read org tables.
- [ ] 3.2 Add retention purge and the explicit full purge; verify.
- [ ] 3.3 Add `fetched_at` and stale labeling to cache reads; verify no authorization code path reads the cache.

## 4. Documentation and verification

- [ ] 4.1 Add a docs note stating what the local store holds and what it never holds; index it in `docs/HARNESS_DESIGN.md`.
- [ ] 4.2 Run focused tests against an isolated development database and `openspec validate build-local-store --strict`.
