## Why
The local tool must submit request bundles to the org and retrieve signed
receipts. Today nothing authenticates a non-browser client to the gateway:
device-code login exists (`gateway/auth/cli.py`, `gateway/auth/login.py`) but
only writes a local session file, and the browser path uses HttpOnly cookies
plus CSRF. `compose-browser-gateway-app` and the unified browser control plane
deliberately removed any server-local session file from authorization. A
client credential and a submission API are missing.

## What Changes
- Add a **CLI gateway session**: after the existing device-code flow, the
  client exchanges the verified identity token for a short-lived, opaque,
  server-stored bearer credential; the principal is derived server-side.
- Add gateway routes to submit a bundle (idempotent by digest), read its
  status, and fetch its receipt, authorized to the requester and eligible
  reviewers only.
- Add a `ReviewChannel` interface (submit, status, receipt) with an org
  gateway implementation; other channels are later changes.
- Add the local connector: login, submit from the outbox with retry and
  backoff, poll status, verify and cache receipts, work offline.

## Capabilities
### New Capabilities
- `org-bundle-submission`: gateway-side CLI session and bundle submission/status/receipt routes.
- `local-org-connector`: client-side login, outbox delivery, polling, receipt verification.

### Modified Capabilities
(none)

## Impact
- New gateway modules and routes, a PostgreSQL migration for submissions and
  CLI sessions, and a new connector package.
- Depends on `define-request-bundle-and-approval-receipt` (bundle and
  receipt types) and `build-local-store` (outbox and cache).
- Reuses `gateway/auth/` identity-token verification; no new identity
  provider.
- Out of scope: Git-PR and chat review channels, the reviewer inbox UI
  (`build-reviewer-inbox`), org-wide Work queues (`build-work-items`).
