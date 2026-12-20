## Context
| Piece | State |
|---|---|
| Org persistence | PostgreSQL only; in-memory fakes exist for tests |
| SQLite anywhere in the repo or `pyproject.toml` | None |
| Local session file for CLI login (`gateway/auth/cli.py` `write_session`) | Real, separate file |
| Server-owned conversations (`build-chat-conversations`) | Proposed, not built |

## Decisions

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

### Standard library, WAL, atomic transitions
`sqlite3` with write-ahead logging and one transaction per outbox state
change. Enqueue is idempotent: inserting an existing digest returns the
existing row. A crash mid-submit leaves the row `pending` or `submitted`,
never lost or duplicated.

### Migrations
Numbered SQL files applied in order inside a transaction. A database whose
schema version is newer than the code refuses to open. This mirrors the
fail-closed posture of the PostgreSQL migrations.

### Hygiene
- The database file is created with owner-only permissions in a per-user
  data directory.
- Credentials, bearer tokens, private keys and raw ID tokens are never
  written to it; the connector holds those elsewhere.
- Retention: purge acknowledged outbox rows and old cache entries on a
  configurable schedule; an explicit `purge` removes everything.
- Encryption at rest relies on disk encryption; not added here.

### Interface and fake
A `LocalStore` protocol with SQLite and in-memory implementations so the
connector and workflows are tested without touching disk.

## Risks / Trade-offs
- [Risk] Local data mistaken for org truth. -> Mitigation: `fetched_at`,
  stale labels, and no authorization path reads the cache.
- [Risk] Plan contents are sensitive. -> Mitigation: bundles are
  credential-free by contract; retention and purge; owner-only file mode.
- [Trade-off] A second storage engine to maintain, bounded to local tool data.

## Open Questions
- How `local_conversations` reconcile with server-owned conversations once
  `build-chat-conversations` lands (cache versus separate local-mode feature).

## Migration Plan
1. Interface, in-memory fake, schema and migration runner.
2. SQLite implementation and outbox semantics.
3. Hygiene (permissions, retention, purge).
