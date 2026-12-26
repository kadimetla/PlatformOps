## Context
| Piece | State |
|---|---|
| Org persistence | PostgreSQL only; in-memory fakes exist for tests |
| SQLite anywhere in the repo or `pyproject.toml` | None, and not wanted (2026-12-25) |
| Topology decision | PostgreSQL for local development and production (user, 2026-12-25; also `build-user-registration`) |
| Migration bookkeeping | Existing adapters record each migration in a `*_schema_migrations` table, for example `auth_schema_migrations` |
| Local session file for CLI login (`gateway/auth/cli.py` `write_session`) | Real, separate file |
| Server-owned conversations (`build-chat-conversations`) | Proposed, not built |

## Decisions

*(Amended 2026-12-25: the engine is PostgreSQL, not SQLite. The decisions below are rewritten for
it. What did not change: the store is non-authoritative, the tables, the
outbox semantics, and the interface with an in-memory fake.)*

### Local state is non-authoritative
Nothing in the store grants or proves authority. Anything the org decides
(membership, review eligibility, approval) is re-read from the org gateway.
Cached data records `fetched_at` and is labeled stale when old; no
authorization decision is ever made from it.

### Tables (v1)
| Table | Holds | Notes |
|---|---|---|
| `bundles` | Draft and submitted request bundles by `bundle_digest` | Unique on digest |
| `outbox` | Submission attempts | `state` in pending/submitted/acknowledged/failed, `attempts`, `next_attempt_at`, unique on digest |
| `receipts` | Receipts returned by the org | Informational; signature re-verified on display |
| `projection_cache` | Read-only org views (status, queue summaries) | `fetched_at`, `etag`; never authority |
| `local_conversations` | Transcripts for local mode | Not shared; reconciled with org-owned conversations is an open question |
| `schema_version` | Applied migration number | |

### PostgreSQL, one transaction per state change
`psycopg` with one transaction per outbox state change. Enqueue is idempotent:
`INSERT ... ON CONFLICT (bundle_digest) DO NOTHING`, then read the row. A crash mid-submit leaves the row `pending` or `submitted`,
never lost or duplicated.

### Migrations
Numbered SQL files applied in order inside a transaction and recorded in a
`local_schema_migrations` table, as the existing adapters record theirs. A
database whose recorded version is newer than the code refuses to open.

### Hygiene
- The connection string comes from `PLATFORMOPS_DATABASE_URL` or the
  connector's own configuration and is never written to a table. The store uses
  its own tables and a database role limited to them; org tables are not
  shared with it.
- Credentials, bearer tokens, private keys and raw ID tokens are never
  written to it; the connector holds those elsewhere.
- Retention: purge acknowledged outbox rows and old cache entries on a
  configurable schedule; an explicit `purge` removes everything.
- Encryption at rest relies on disk or database encryption; not added here.

### Interface and fake
A `LocalStore` protocol with PostgreSQL and in-memory implementations so the
connector and workflows are tested without a database. The same contract
tests run against both; the PostgreSQL ones skip without
`PLATFORMOPS_DATABASE_URL` and use an isolated development database.

## Risks / Trade-offs
- [Risk] Local data mistaken for org truth. -> Mitigation: `fetched_at`,
  stale labels, and no authorization path reads the cache.
- [Risk] Plan contents are sensitive. -> Mitigation: bundles are
  credential-free by contract; retention and purge; owner-only file mode.
- [Trade-off] A local run now needs a reachable PostgreSQL, so the local tool
  is not standalone. The supported local profile is the compose service on the
  same machine, which still works offline. If the database is down the store
  reports it and nothing is submitted or acknowledged.

## Open Questions
- How a single-binary local tool gets a PostgreSQL: the compose service, a
  remote development database, or an embedded PostgreSQL. The embedded option
  is unverified; check that it exists as a package and bundles before relying
  on it.
- How `local_conversations` reconcile with server-owned conversations once
  `build-chat-conversations` lands (cache versus separate local-mode feature).

## Migration Plan
1. Interface, in-memory fake, schema and migration runner.
2. PostgreSQL implementation and outbox semantics.
3. Hygiene (role, retention, purge).
