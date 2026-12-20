# Proposal

## Why

`unify-browser-agui-control-plane` made `create_app(...)` require an
authenticator, a runtime-actor resolver and (optionally) a command router, and
removed the module-level `app`. Nothing builds those dependencies outside
tests, so the gateway cannot be served, and no HTTP route exposes the
already-built `LoginConfirmationHandler`, so a browser cannot obtain the
session cookie or CSRF proof at all. `docs/WEB_CHAT_APP.md` records both as
"Not implemented"; this change closes the server side of them.

The browser side of the same flow (public `/login` submission, in-memory CSRF
holding, identity/context refresh) is already owned by
`build-chat-workflow-context` tasks 3.6-3.8 and is not repeated here.

> **Amended 2026-12-20.** Grounding this change against the code found four
> gaps that would keep real login from working even with every original task
> done: (1) no `VerificationEmailDelivery` implementation exists outside test
> fakes, so nobody receives a link; (2) the only registration rate limiter is
> in-memory, and the peer address is the proxy's address behind any load
> balancer, so one bucket would throttle every user; (3) production cannot
> start because no production signing-key provider exists; (4) the 15-minute
> session plus a browser-memory-only CSRF proof means each page reload forces
> a new emailed link. The four added bullets below and the "Amendment"
> section in `design.md` address them. The original scope is unchanged.

## What Changes

- Add an app factory that composes the authenticator, session issuer,
  runtime-actor resolver, registration/confirmation handlers and command router
  from explicit settings, and fails closed on missing or unsafe configuration.
- Add a PostgreSQL-backed `BrowserRuntimeActorStore` over the existing
  `auth_user_accounts` and `auth_verified_email_contacts` tables.
- Add public HTTP routes for passwordless confirmation: a non-consuming intent
  check and a consuming confirm that sets the HttpOnly cookie and returns only
  `{subject, csrf_proof}`.
- Replace the removed `uvicorn transports.http:app` entry point with a
  `--factory` entry point; correct the docs that still describe the old one.
- (Amendment) Add verification-email delivery adapters: a console adapter for
  development that refuses production, and a standard-library SMTP adapter
  that requires TLS, selected by settings.
- (Amendment) Add shared, proxy-aware registration abuse controls: a
  PostgreSQL-backed rate limiter and a configured trusted-proxy policy for
  deriving the request source.
- (Amendment) Make production startup depend on a production key provider for
  the session signing key, CSRF HMAC key and registration-token HMAC key, with
  the provider supplied by `define-org-deployment-topology`.
- (Amendment) Add `POST /auth/session/restore`, which re-issues a rotated CSRF
  proof for a still-valid cookie so a page reload does not force a new emailed
  link, and make the session lifetime a bounded setting.

## Capabilities

### New Capabilities

- `browser-gateway-composition`: Fail-closed composition and public
  confirmation endpoints for the browser AG-UI gateway.

### Modified Capabilities

(none) -- `browser-agui-control-plane` requirements are unchanged; this change
supplies their runtime dependencies.

## Impact

- New `gateway/` composition and actor-store modules, a new ASGI factory
  module, and two public routes in `transports/http.py`.
- No new authority path: the principal still comes only from the validated
  cookie, grants still come only from provider discovery (empty today).
- No cloud credential, provider binding, or JWT reaches the browser.
- Does not implement browser login UI, durable conversations, or a production
  secret-manager signing-key provider. (Amended 2026-12-20: it now *depends on*
  that provider; until `define-org-deployment-topology` supplies one, the
  composed gateway refuses to start in production by design.)
- (Amendment) Adds one PostgreSQL migration (`gateway/auth/migrations/003_*`)
  for registration rate-limit events, and a CSRF-rotation method on the
  browser session repository (in-memory and PostgreSQL).
