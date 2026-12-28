# Tasks

## 1. Composition root

- [ ] 1.1 Define frozen gateway settings parsed from the environment; verify
  missing/malformed values and production + local-key combinations stop startup
  and that importing the module opens no connection.
  *(Partly done 2026-12-25, not ticked: `gateway/settings.py` covers the database URL,
  the browser origin, the CSRF HMAC key, the environment and the agent-mode flag, with
  tests; the session audience and lifetime, the registration-token HMAC key and the
  key-provider choice are still open and land with 1.3 and 1.4. Evidence so far:
  `tests/gateway/test_settings.py`, `tests/transports/test_gateway_app.py`.)*
- [ ] 1.2 Add the app factory and a `uvicorn --factory` entry point wiring the
  authenticator, session issuer, actor resolver, and only the configured
  command handlers; verify an unconfigured workflow returns 404 from `/commands`.
  *(Partly done 2026-12-25, not ticked: `transports/gateway_app.py` is a
  `uvicorn --factory` entry point that wires the authenticator and refuses to start on a bad
  setting, an unreachable or unmigrated database, or a development key in production, and
  `/commands` is absent. The session issuer is not wired and the actor resolver resolves
  nobody until 2.1 lands. Evidence: `tests/transports/test_gateway_app.py`.
  Update 2026-12-28: the issuer, the actor store, `/login` and the confirmation routes are now
  wired, so `/commands` serves `/login` only; other commands stay absent. Still open here:
  the session lifetime, the key-provider choice and the production key provider (1.3, 1.4).)*

- [ ] 1.3 (Amendment 2026-12-20) Add settings for the trusted-proxy CIDR list,
  a bounded session lifetime, the verification-delivery adapter, and the key
  provider; verify a malformed CIDR list, an out-of-range lifetime, and an
  unknown adapter each stop startup, and that an unset proxy list trusts none.
- [ ] 1.4 (Amendment) Require a production key provider for the session
  signing key, CSRF HMAC key and registration-token HMAC key when the
  environment is production; verify production without one fails closed and
  the local-environment provider is still refused. Depends on
  `define-org-deployment-topology` 2.1; until it lands, production startup
  failing is the expected result.

## 2. Runtime actor store

- [x] 2.1 Implement `PostgresBrowserRuntimeActorStore` over
  `auth_user_accounts` + `auth_verified_email_contacts` with empty grants;
  verify inactive, unknown, and wrong-issuer subjects resolve to none (database
  tests skip without `PLATFORMOPS_DATABASE_URL`, plus a fake-connection unit
  test that runs always).
  *(`gateway/browser_runtime_actor_postgres.py`; wired into `transports/gateway_app.py` over
  the same connection. Run against the compose PostgreSQL 2026-12-25: 9 store tests and the
  real-account test passed with no skips.)* — evidence: `tests/gateway/test_postgres_browser_runtime_actor.py::test_it_reads_one_row_and_never_writes_or_selects_grants`, `::test_the_actor_has_the_account_subject_the_contact_email_and_no_grants`, `::test_no_row_means_no_actor_and_the_resolver_refuses` (always run), and with a database `::test_an_inactive_account_resolves_to_none`, `::test_an_account_from_another_issuer_resolves_to_none`, `::test_an_unknown_subject_resolves_to_none`; `tests/transports/test_gateway_app.py::test_actors_are_resolved_from_the_postgresql_store_over_the_same_connection`

## 3. Public confirmation endpoints

- [x] 3.1 Introduce the single verification-link construction boundary before
  adding delivery implementations. It SHALL produce a login-page URL with the
  opaque token in its fragment, never a query or path; verify fake delivery
  receives that fragment-only link and diagnostics/log redaction never records
  it. (`VerificationEmailDelivery` currently accepts only `email` and `token`,
  so no current link builder can be relied on.)
  *(`gateway/auth/verification_links.py`: `build_verification_link` and `LinkingVerificationDelivery`, which implements `VerificationEmailDelivery` over a link sender so no adapter builds a URL. Not wired into the factory yet; that is 3b.3.)* — evidence: `tests/gateway/auth/test_verification_links.py::test_the_token_is_only_in_the_fragment_of_the_login_page`, `::test_delivery_hands_the_adapter_a_finished_fragment_only_link`, `::test_a_token_that_would_not_survive_a_fragment_is_refused`, `::test_a_delivery_failure_keeps_the_generic_response_and_records_no_link_token_or_address`, `::test_the_real_service_delivers_a_link_whose_token_confirms_the_attempt`
- [x] 3.2 Add `POST /auth/confirmation/intent` and `/confirm` over the existing
  `LoginConfirmationHandler`; verify they accept a body token only, cookie set,
  body limited to `subject` + `csrf_proof`, no-store caching, generic failure
  for invalid/expired/consumed tokens, and intent check never consuming.
  *(`transports/http.py`: `create_app(confirmation=...)` registers the routes only when a handler is configured. They require the exact Origin before reading the body, accept a strict `{"token": ...}` body of 1 to 512 characters and nothing else, and have no GET, so a mail scanner can neither inspect nor consume a link. Every response, failures included, is `Cache-Control: no-store`; malformed bodies get one fixed `invalid request` and nothing is echoed. Not wired yet: the factory does not build or pass a handler until 3b.3, so the served app still has no sign-in route.)* — evidence: `tests/transports/test_http_confirmation.py::test_a_valid_token_confirms_with_a_cookie_and_only_subject_and_proof`, `::test_the_intent_check_does_not_consume_and_the_token_then_confirms_exactly_once`, `::test_an_unknown_expired_and_consumed_token_fail_identically_with_no_cookie`, `::test_a_missing_or_wrong_origin_is_refused_before_the_token_is_touched`, `::test_a_token_in_the_query_or_path_is_not_accepted`, `::test_a_malformed_body_is_a_generic_400_that_does_not_echo_the_input`, `::test_a_get_cannot_consume_or_inspect_so_a_mail_scanner_is_harmless`, `::test_the_routes_are_absent_when_no_handler_is_configured`
- [x] 3.3 Coordinate with `build-chat-workflow-context` task 3.8 for the login
  page fragment bridge: remove the fragment with `history.replaceState` before
  any confirmation request, then POST it only to the two same-origin routes.
  *(built as the login page in first-slice 4.3; `build-chat-workflow-context` 3.8 also covers browser identity and context refresh, which this does not, so 3.8 stays open.)* — evidence: `frontend/tests/confirmation.test.mjs::removes the fragment before any request is made`, `::sends the token only in the body of two same-origin POSTs, intent first`, `::on success the proof goes to browserSession memory and not into the result`, `::an invalid link never reaches the consuming request`, `::a failure status is never trusted even when its body looks like success`, `::starting twice (React StrictMode) confirms once`, `::neither the token nor the proof is ever logged`
- [x] 3.4 Verify an end-to-end fake flow: confirm -> cookie + proof -> `/runs`
  authenticated -> provision fails closed for the empty-grant actor.
  *(In-memory stores, no database, runs everywhere. The same flow through the real factory against the compose PostgreSQL passed on 2026-12-28; that test skips without `PLATFORMOPS_DATABASE_URL`.)* — evidence: `tests/transports/test_http_signin_flow.py::test_a_user_signs_in_by_link_and_provisioning_fails_closed_for_the_actor_with_no_grants`, `::test_without_confirming_the_link_nothing_is_authenticated`, `::test_a_proof_from_one_session_does_not_authenticate_another_users_cookie`

## 3a. Public login hardening

- [x] 3a.1 Require the configured Origin for the public `/login` command and
  reject missing/cross-site origins before workflow invocation; verify it does
  not require a CSRF proof before a session exists.
- [x] 3a.2 Thread only the direct network peer address through the trusted
  command invocation to registration rate limiting; verify one source cannot
  trigger delivery for multiple addresses past its limit, and no forwarded
  address or client payload is trusted.
- [x] 3a.3 Verify malformed, missing, and invalid browser cookies reject
  protected commands before routing.

## 3b. Verification email delivery (Amendment 2026-12-20)

- [x] 3b.1 Add the console adapter for development behind the link-construction
  boundary from 3.1; verify it prints only the fragment-only link and refuses
  `PLATFORMOPS_ENVIRONMENT=production`.
  *(`ConsoleLinkSender` writes to stderr, never stdout; it refuses production when constructed, so startup fails before any link can be written. Selecting it from settings is 3b.3.)* — evidence: `tests/gateway/auth/test_verification_links.py::test_the_console_adapter_prints_only_the_link_and_not_the_address`, `::test_the_console_adapter_refuses_production_before_writing_anything`, `::test_the_console_adapter_defaults_to_stderr_not_stdout`
- [ ] 3b.2 Add the standard-library SMTP adapter requiring TLS with credentials
  from the key provider; verify plaintext connections are refused and no
  address, token or link appears in logs or diagnostics.
- [x] 3b.3 Select the adapter from settings in the factory; verify a delivery
  failure keeps the generic pending response and is recorded without the
  address or token.
  *(`transports/gateway_app.py` builds the registration service from the PostgreSQL repository and limiter, the link boundary and the console adapter chosen by `PLATFORMOPS_VERIFICATION_DELIVERY`, and registers `/login` and the confirmation routes; `migrate` and the startup check now include 003. `PLATFORMOPS_REGISTRATION_HMAC_KEY` is required, and the limiter's key is derived from it per purpose. Only the console adapter exists; SMTP is 3b.2.)* — evidence: `tests/transports/test_gateway_app.py::test_the_registration_service_is_built_from_postgresql_the_console_adapter_and_the_link_boundary`, `::test_the_served_link_points_at_the_configured_origin_and_is_written_by_the_console_adapter`, `::test_an_unknown_delivery_adapter_stops_startup_before_any_connection`, `::test_production_with_the_console_adapter_stops_startup_and_closes_the_connection`, `::test_delivery_failures_are_logged_without_the_address_or_the_token`, `::test_only_login_is_registered_with_the_command_router_and_confirmation_is_served`, `tests/gateway/auth/test_verification_links.py::test_a_delivery_failure_keeps_the_generic_response_and_records_no_link_token_or_address`

## 3c. Shared, proxy-aware abuse controls (Amendment 2026-12-20)

- [x] 3c.1 Add `gateway/auth/migrations/003_registration_rate_events.sql` and a
  PostgreSQL `RegistrationRateLimiter` with per-email and per-source limits and
  retention purge; verify limits hold across a simulated restart and across two
  limiter instances (database tests skip without `PLATFORMOPS_DATABASE_URL`;
  a fake-connection unit test always runs).
  *(`gateway/auth/rate_limit_postgres.py` and `migrations/003_registration_rate_events.sql`. The check and insert run in one transaction under advisory locks on the email and source keys, so 12 simultaneous requests let exactly 3 through; the email is stored as a keyed digest; events older than the window are deleted on each call. Run against the compose PostgreSQL 2026-12-26: 12 tests passed, repeat runs stable. Not wired yet: `migrate` and the factory do not apply 003 or build this limiter until `/login` is wired in (3b.3), and `_require_migrated` still checks only 001 and 002.)* — evidence: `tests/gateway/auth/test_postgres_rate_limiter.py::test_it_locks_then_purges_then_counts_then_inserts_in_that_order`, `::test_the_address_is_never_stored_or_sent_in_the_clear`, `::test_a_denied_request_records_nothing`, `::test_the_stored_digest_depends_on_the_key`, and with a database `::test_limits_hold_across_two_instances_and_a_simulated_restart`, `::test_concurrent_requests_cannot_exceed_the_limit`, `::test_the_per_source_limit_holds_across_different_emails`, `::test_expired_events_are_purged_and_the_email_is_stored_only_as_a_digest`
- [x] 3c.2 Derive the `/login` source from the trusted-proxy policy: peer
  address unless the peer is a trusted proxy, then the right-most untrusted
  `X-Forwarded-For` entry; verify a spoofed header from an untrusted peer is
  ignored and that two users behind one trusted proxy do not share a bucket.
  *(`gateway/auth/client_source.py`; `PLATFORMOPS_TRUSTED_PROXY_CIDRS` is read by `gateway/settings.py` and passed to `create_app` by the factory. Unset trusts no proxy. A malformed value, host bits set (`10.0.0.5/8`) or a catch-all (`0.0.0.0/0`, `::/0`) stops startup without echoing the value. An unreadable or all-trusted header falls back to the peer, the stricter answer. Only the source policy is done: the rate limiter is not yet wired to `/login` (3b.3).)* — evidence: `tests/gateway/auth/test_client_source.py::test_a_spoofed_header_from_an_untrusted_peer_is_ignored`, `::test_two_users_behind_one_trusted_proxy_get_separate_sources`, `::test_the_right_most_untrusted_entry_wins_so_a_client_cannot_prepend_its_own`, `::test_a_malformed_or_catch_all_setting_stops_startup_without_echoing_it`, `tests/transports/test_http_source.py::test_a_spoofed_header_from_an_untrusted_peer_is_ignored`, `::test_two_users_behind_one_proxy_are_two_sources`, `tests/transports/test_gateway_app.py::test_the_trusted_proxy_setting_reaches_the_served_app`

## 3d. Session continuity (Amendment 2026-12-20)

- [ ] 3d.1 Add `rotate_csrf(session_id)` to the browser session repository
  (in-memory and PostgreSQL); verify the old proof stops working and expiry is
  unchanged.
- [ ] 3d.2 Add `POST /auth/session/restore` requiring the valid cookie and the
  exact configured Origin; verify it returns only `subject` and `csrf_proof`,
  sets no-store caching, rejects a missing cookie or wrong Origin with a
  generic failure, and does not extend the session expiry.
- [ ] 3d.3 Coordinate with `build-chat-workflow-context` task 3.8 so the login
  page calls restore on load when a cookie is present, before prompting for a
  new email link.

## 4. Documentation and verification

- [ ] 4.1 Correct `docs/WEB_CHAT_APP.md`, `frontend/README.md`, and
  `deploy/authentik/README.md` in place with dated notes replacing the
  "not implemented" rows and the removed `transports.http:app` command; state
  that local HTTPS is required for portable cross-browser development because
  the session cookie remains `Secure` in every environment.
- [ ] 4.2 Run focused gateway/transport tests with fakes and no live
  credentials; run `openspec validate compose-browser-gateway-app --strict`.
