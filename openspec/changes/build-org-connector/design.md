## Context
| Piece | State |
|---|---|
| Device-code login primitives and CLI writing a local `ActorSession` file | Real (`gateway/auth/login.py`, `cli.py`) |
| Gateway auth for non-browser clients | None; browser cookie + CSRF only |
| Browser session issuer/repository pattern (opaque, hashed at rest) | Real (`gateway/browser_sessions*.py`) |
| Bundle and receipt types | Proposed in `define-request-bundle-and-approval-receipt` |
| Reviewer inbox, Work items | Proposed, not built |

## Decisions

### Client credential: exchange, do not reuse
The local client completes device-code login with the IdP, then posts the
identity token over TLS to `POST /auth/cli/exchange`. The gateway verifies it
with the existing claim verification, derives the principal and organization
affiliation server-side, and returns a short-lived opaque bearer. The gateway
stores only a hash, as the browser session repository does. The identity
token is not retained or forwarded, and the bearer is not a JWT carrying
authority.

A bearer in an `Authorization` header is not an ambient credential, so no
CSRF proof is required; the exchange route is rate-limited and returns a
generic failure for any invalid token.

### Submission API
| Route | Behavior |
|---|---|
| `POST /bundles` | Validate and re-derive digests, reject authority keys, authorize the principal for the plan's scope live, store idempotently by digest, record the authenticated requester |
| `GET /bundles/{digest}` | Status (`pending_review`, `approved`, `rejected`, `expired`) for the requester and eligible reviewers |
| `GET /bundles/{digest}/receipt` | The signed receipt once issued, same audience |

Unauthorized and nonexistent digests are indistinguishable. Review itself
reuses the existing review handlers; this change records the submission and
exposes status, and the inbox integration comes with `build-reviewer-inbox`.

### ReviewChannel boundary
```python
class ReviewChannel(Protocol):
    def submit(self, bundle) -> SubmissionRef: ...
    def status(self, ref) -> BundleStatus: ...
    def receipt(self, ref) -> ApprovalReceipt | None: ...
```
The org gateway implementation is first. A Git-PR or chat channel only has to
implement this protocol.

### Client delivery
The connector drains the `build-local-store` outbox: it sends with
exponential backoff and jitter, treats a repeated digest as success, and
polls status until a terminal state. It verifies a receipt's signature
before showing "approved", stores it, and never treats it as authority.
Offline, bundles stay `pending`.

### Credential storage on the client
The bearer and any refresh material are kept in the OS keyring when
available, otherwise an owner-only file. They are never written to SQLite.

### Revocation
The gateway can revoke a CLI session; the client treats `401` as "log in
again" and keeps its outbox.

## Risks / Trade-offs
- [Risk] Bearer theft from a laptop. -> Mitigation: short lifetime, server-side
  revocation, keyring storage, no authority in the token.
- [Risk] Replay of a submit. -> Mitigation: digest idempotency and the
  requester derived from the session.
- [Trade-off] Polling adds latency; server-sent updates can come later.

## Migration Plan
1. Gateway CLI session issuer, repository and exchange route.
2. Submission repository and routes.
3. `ReviewChannel` interface and org implementation.
4. Connector: login, outbox delivery, polling, receipt verification.
5. Docs; end-to-end test with fakes.
