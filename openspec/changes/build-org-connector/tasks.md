## 1. Gateway CLI session

- [ ] 1.1 Add the CLI session issuer and repository (hashed at rest, in-memory plus PostgreSQL); verify expiry and revocation.
- [ ] 1.2 Add `POST /auth/cli/exchange` using existing identity-token verification and server-side principal derivation; verify generic failures and rate limiting.
- [ ] 1.3 Add a bearer authentication dependency distinct from the browser cookie path; verify a cookie is not accepted here and a bearer is not accepted on browser routes.

## 2. Submission routes

- [ ] 2.1 Add the submission repository and PostgreSQL migration.
- [ ] 2.2 Add `POST /bundles` with digest recomputation, authority-key rejection, live scope authorization and idempotency; verify each denial.
- [ ] 2.3 Add `GET /bundles/{digest}` and `/receipt` with non-enumerating authorization; verify unauthorized equals unknown.

## 3. Channel and connector

- [ ] 3.1 Define `ReviewChannel` and the org gateway implementation.
- [ ] 3.2 Build the connector login using the existing device-code primitives and keyring/owner-only file storage; verify no token reaches SQLite or logs.
- [ ] 3.3 Drain the outbox with backoff and jitter and poll status; verify retry, duplicate suppression and offline behavior.
- [ ] 3.4 Verify receipts before showing approved; verify an invalid signature is rejected.

## 4. Documentation and verification

- [ ] 4.1 Add a docs note describing the CLI session and submission flow; index it in `docs/HARNESS_DESIGN.md`.
- [ ] 4.2 Run an end-to-end test with fakes: login, submit, approve with a second principal, receipt retrieved and verified; run `openspec validate build-org-connector --strict`.
