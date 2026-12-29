# Design

## Context

Grounded in the code at the end of `unify-browser-agui-control-plane`:

| Piece | State |
|---|---|
| `transports.http.create_app(model, authenticator, actor_resolver, command_router=None)` | Real; no module-level `app` |
| `BrowserSessionIssuer`, `BrowserSessionAuthenticator`, `PostgresBrowserSessionRepository` | Real (`gateway/browser_sessions*.py`) |
| `LoginConfirmationHandler.inspect_intent/confirm` | Real, gateway-only; **no HTTP route** |
| `StoredBrowserRuntimeActorResolver` | Real; only an in-memory store exists |
| `LocalEnvironmentBrowserSessionSigningKeyProvider` | Real; refuses `PLATFORMOPS_ENVIRONMENT=production` |
| `ControlPlaneCommandRouter` + handlers | Real; per-test wiring only |
| Production signing-key provider (secret manager) | Not implemented, out of scope |

## Decisions

### Factory, not a module-level app

The old `app = create_app(...)` ran at import time and needed env/session state;
`build-agui-a2ui-transport/design.md` kept it harmless only because it needed
no I/O. A composed app needs a database connection and keys, so the entry point
SHALL be a factory (`uvicorn --factory`) and importing any module SHALL NOT
open a connection, read a key, or call a model.

### Explicit settings, deny by default

Settings are a frozen object parsed once from the environment: database URL,
expected browser origin, session audience/TTL, signing-key provider choice,
CSRF HMAC key, registration token HMAC key. Missing or malformed values raise
at startup. `PLATFORMOPS_ENVIRONMENT=production` with the local-environment
signing-key provider is refused (already enforced by that provider; the factory
must not catch it). The expected origin is configured, never inferred from a
request header.

### Runtime actor store reads existing tables

`PostgresBrowserRuntimeActorStore.get_active_actor(issuer, subject)` returns an
`Actor` from `auth_user_accounts` (status active, matching issuer) joined to
`auth_verified_email_contacts` for the display email, with **empty** execution
and approval grants. It adds no table and no write path. Grants remain empty
until provider discovery exists, so provisioning keeps failing closed. An
inactive account, unknown subject, or wrong issuer returns `None` (resolver then
403s).

### Public confirmation routes

The handler's own docstring splits confirmation into a non-consuming intent
check and a consuming confirm. The delivery boundary constructs a link to the
browser login page with the opaque token in its URL **fragment**, for example
`https://app.example/login#token=<opaque-token>`. A fragment is not sent in the
browser's HTTP request, so a mail scanner can fetch only the token-free login
page and the token is absent from server access logs and referrers.

The login page reads the fragment locally, removes it immediately with
`history.replaceState`, and sends the token only in the bodies of same-origin
POST requests. This refines `build-user-registration`'s scanner-safe
confirmation decision: the browser page is the emailed-link GET; the first
server operation involving the token is the non-consuming POST intent check.
The handler remains unchanged.

- `POST /auth/confirmation/intent` -> `{valid: bool}`; never consumes.
- `POST /auth/confirmation/confirm` -> on success `Set-Cookie` from
  `BrowserSessionSetCookie.as_header()` and body `{subject, csrf_proof}`; on an
  invalid, expired, or already-consumed token a generic 400 with no
  distinguishing detail.

These are public: no cookie is required, but the same configured-origin check
applies, and responses carry `Cache-Control: no-store`. The cookie value never
appears in a body, log line, or error. These routes issue a session; they never
mint grants or write a runtime actor.

The public `/login` command also requires that configured Origin but does not
require a CSRF proof, because it precedes session creation. It receives an
internal rate-limit source derived only from the direct network peer address;
it never trusts a client-supplied payload or forwarded-address header. A future
trusted-proxy configuration may define a verified forwarded-address policy.

The existing `VerificationEmailDelivery.send_verification(email, token)`
boundary does not yet construct a URL. Introducing the fragment-only link
builder is therefore an explicit prerequisite; no delivery implementation may
invent a query-token URL independently.

### Amendment 2026-12-28: sign-in is atomic (Codex review)
Two gaps in the first confirmation and registration implementation, both
confirmed against the real database before the fix:
- **One active link per email was not enforced.** The partial index on active
  attempts is not unique, so 12 simultaneous `/login` requests left 12 live
  links. `save_new_attempt` now takes a transaction-scoped advisory lock keyed on
  the canonical email, so the invalidate-then-insert pair is serialized and
  exactly one link stays active.
- **A link could be spent by a failed sign-in.** Consuming the link, creating the
  account and issuing the session ran as separate commits, so a failure in a
  later step returned an error with the link already consumed. The confirmation
  now runs inside one transaction on the shared connection
  (`LoginConfirmationHandler(..., transaction=connection.transaction)`); a
  failure rolls back the consume and the account, and the error still
  propagates, so the same link can be retried.
Not changed: the in-memory doubles have no rollback, and two simultaneous
confirmations of one link still succeed exactly once.

### Command router composition

The composed router registers only handlers whose dependencies are configured;
an unconfigured workflow stays absent so `/commands` answers 404 for it (the
router's existing "workflow is not enabled"). No handler is registered with a
stub that always succeeds.

## Amendment 2026-12-20: gaps found against the code

Four findings, each checked in the repository, change this design. Earlier
text stays as written; where it is now wrong, the note below supersedes it.

| Finding | Evidence | Resolution below |
|---|---|---|
| No email is ever sent | `VerificationEmailDelivery` (`gateway/auth/registration.py:267`) has only test fakes | Delivery adapters |
| Rate limiting is per-process and the source is the proxy | `InMemoryRegistrationRateLimiter` docstring: "production injects a shared limiter"; `/login` uses `request.client.host` (`transports/http.py`) | Shared, proxy-aware abuse controls |
| Production cannot start | `LocalEnvironmentBrowserSessionSigningKeyProvider` refuses production; no secret-manager provider exists | Key provider dependency |
| A reload forces a new email link | Session TTL 900 s, no refresh (`build-browser-session-auth` design); CSRF proof held only in browser memory (`frontend/src/lib/browserSession.ts`) | Session continuity |

### Verification email delivery adapters

`VerificationEmailDelivery.send_verification(email, token)` stays the
boundary; the link-construction boundary (task 3.1) wraps it so no adapter
builds a URL. Two adapters, chosen by settings:

- **Console** (development only): writes the fragment-only link to the
  process console. It refuses to run when `PLATFORMOPS_ENVIRONMENT=production`.
- **SMTP** (first production adapter): standard-library `smtplib`, TLS
  required (implicit TLS or STARTTLS, never plaintext), credentials from the
  key/secret provider. Provider-specific mail APIs are later adapters behind
  the same protocol.

A delivery failure keeps the generic pending response, is recorded through
`RegistrationDiagnostics` without the address or token, and never reveals
whether the address exists. The link and token never appear in logs.

### Shared, proxy-aware abuse controls

**Supersedes** "reuse `RegistrationService`'s existing rate limiting" below
and the sentence deferring a trusted-proxy policy: the existing limiter is
in-memory, resets on restart and is not shared across instances.

- A PostgreSQL-backed `RegistrationRateLimiter` records bounded events
  (hashed canonical email, source, time) in a new table, with the same
  per-email and per-source limits and a retention purge. The in-memory
  limiter remains for tests.
- Source derivation: `PLATFORMOPS_TRUSTED_PROXY_CIDRS` lists the proxies that
  may speak for a client. If the direct peer is **not** in that list, the
  source is the peer address and any forwarded header is ignored. If it is,
  the source is the right-most `X-Forwarded-For` entry that is not itself a
  trusted proxy. Unset means no proxy is trusted. A malformed value stops
  startup.
- Without this, every user behind an ingress shares one source bucket and a
  single burst suppresses link delivery for everyone.

### Production key provider dependency

The session signing key, CSRF HMAC key and registration-token HMAC key are
read through a provider interface. In production the factory requires a
production provider and fails closed without one; the local-environment
provider continues to refuse production. The production provider is supplied
by `define-org-deployment-topology` (task 2.1). Until it exists, production
startup is expected to fail, which is the safe default and not a defect.

### Session continuity after a reload

The CSRF proof is intentionally browser-memory-only, so a reload drops it
while the HttpOnly cookie remains. Add `POST /auth/session/restore`:

- Requires the valid session cookie **and** the exact configured Origin; no
  CSRF proof is required because that proof is what is being restored.
- Rotates the proof (the repository gains `rotate_csrf(session_id)`; the old
  proof stops working), returns only `{subject, csrf_proof}`, and sets
  `Cache-Control: no-store`.
- Does **not** extend the session expiry, so it is not a sliding session.
- Cross-site pages cannot read the response (same-origin policy) and are
  stopped by the Origin check. Script already running in the app could call
  it, but such script can already make authenticated requests with the proof
  in memory, so it gains persistence of access only for the cookie's lifetime.

The session lifetime becomes a bounded setting (default unchanged at 900 s).
Whether to raise the default is an open question; this change makes it
configurable and does not raise it silently.

### Open questions

- Default session lifetime, and whether an idle versus absolute limit is
  wanted (decision for the owners of `build-browser-session-auth`).
- SMTP only for the first production adapter, or a hosted mail API first.

## Risks / Trade-offs

- [Risk] (Amendment) A trusted-proxy list set too broadly lets a client spoof
  its source -> Mitigation: default to trusting no proxy, use the right-most
  untrusted entry, and test spoofed headers from untrusted peers.
- [Risk] (Amendment) The restore route widens what a cookie alone can do ->
  Mitigation: exact Origin required, proof rotation, no expiry extension, and
  the argument above that it grants no new power over what in-page script
  already has.
- [Risk] The cookie is always `Secure`; browser handling of plain-HTTP local
  development is not portable, especially outside `localhost` -> Mitigation:
  document local HTTPS as the supported cross-browser development path; do not
  weaken the cookie attribute for dev. Browser-specific localhost behavior is
  a compatibility check, not an authorization exception.
- [Risk] Public routes invite token guessing -> Mitigation: reuse
  `RegistrationService`'s one-time consumption; the routes add no new token
  logic. (Corrected 2026-12-20: the existing rate limiter is in-memory and
  per-process; see the shared limiter in the Amendment section.)
- [Risk] A cross-site page could trigger login-email delivery -> Mitigation:
  require the exact configured Origin even though this public entry point has
  no CSRF proof, and apply per-email plus direct-peer rate limits.
- [Risk] Duplicate ownership with `build-chat-workflow-context` 3.7-3.8 ->
  Mitigation: this change ends at the HTTP endpoint and composition; the
  browser/in-chat login flow stays there.

## Migration Plan

1. Settings + factory with fakes; no behavior change to existing routes.
2. Postgres actor store behind the existing resolver protocol.
3. Public confirmation routes.
4. Docs corrected; `uvicorn --factory` documented in place of `transports.http:app`.
