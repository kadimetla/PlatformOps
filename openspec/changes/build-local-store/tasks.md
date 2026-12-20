## 1. Interface and schema

- [ ] 1.1 Define the `LocalStore` protocol and an in-memory fake; verify the fake passes the same contract tests as SQLite.
- [ ] 1.2 Add numbered SQLite migrations, the runner, and the newer-schema refusal; verify each.

## 2. SQLite implementation

- [ ] 2.1 Implement bundles, receipts, projection cache and local conversations with the stdlib driver in WAL mode.
- [ ] 2.2 Implement the outbox with idempotent enqueue and transactional state changes; verify duplicate enqueue and simulated-crash recovery.
- [ ] 2.3 Reject writes that look like credentials (token, key, secret fields); verify.

## 3. Hygiene

- [ ] 3.1 Create the file and directory with owner-only permissions; verify on a temp path.
- [ ] 3.2 Add retention purge and the explicit full purge; verify.
- [ ] 3.3 Add `fetched_at` and stale labeling to cache reads; verify no authorization code path reads the cache.

## 4. Documentation and verification

- [ ] 4.1 Add a docs note stating what the local store holds and what it never holds; index it in `docs/HARNESS_DESIGN.md`.
- [ ] 4.2 Run focused tests with temp directories and `openspec validate build-local-store --strict`.
