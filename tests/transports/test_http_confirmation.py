"""POST /auth/confirmation/intent and /confirm (compose task 3.2).

The real registration service and session issuer are used, so the token and
cookie are genuine. The routes exist only when a handler is configured, accept
the token only in a same-origin POST body, set the session cookie on success,
return only `subject` and `csrf_proof`, and fail identically for an invalid,
expired or consumed token. No response may carry the token or the session JWT.
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from gateway.auth.registration import (
    InMemoryUserRegistrationStore,
    InMemoryVerificationAttemptStore,
    RegistrationService,
)
from gateway.browser_sessions import (
    BrowserSessionIssuer,
    BrowserSessionSigningKey,
    InMemoryBrowserSessionRepository,
    StaticBrowserSessionSigningKeyProvider,
)
from gateway.login_confirmation_handler import LoginConfirmationHandler
from tests.transports.test_http import _ORIGIN, _app_and_session, _fake
from transports.http import create_app

_ROUTES = ("/auth/confirmation/intent", "/auth/confirmation/confirm")


class _Delivery:
    def __init__(self):
        self.token = None

    def send_verification(self, *, email, token):
        self.token = token


def _client(*, with_handler=True, token_ttl_seconds=900):
    delivery = _Delivery()
    service = RegistrationService(
        attempts=InMemoryVerificationAttemptStore(),
        users=InMemoryUserRegistrationStore(),
        delivery=delivery,
        token_hmac_key=b"test-key",
        token_ttl_seconds=token_ttl_seconds,
    )
    handler = LoginConfirmationHandler(
        service,
        browser_sessions=BrowserSessionIssuer(
            repository=InMemoryBrowserSessionRepository(csrf_hmac_key=b"test-csrf-key"),
            signing_keys=StaticBrowserSessionSigningKeyProvider(
                BrowserSessionSigningKey(key_id="test-key", secret=b"test-signing-key-that-is-at-least-32-bytes")
            ),
            csrf_hmac_key=b"test-csrf-key",
        ),
    )
    authenticator, resolver, _ = _app_and_session()
    options = {"confirmation": handler} if with_handler else {}
    app = create_app(model=_fake(), authenticator=authenticator, actor_resolver=resolver, **options)
    return TestClient(app), service, delivery


def _token(service, delivery, now=None):
    service.request_registration("alice@example.com", now=now)
    return delivery.token


def _post(client, route, body, *, origin=_ORIGIN):
    headers = {"origin": origin} if origin is not None else {}
    return client.post(route, json=body, headers=headers)


def test_the_routes_are_absent_when_no_handler_is_configured():
    client, _, _ = _client(with_handler=False)

    assert [_post(client, route, {"token": "x"}).status_code for route in _ROUTES] == [404, 404]


def test_a_valid_token_confirms_with_a_cookie_and_only_subject_and_proof():
    client, service, delivery = _client()
    token = _token(service, delivery)

    response = _post(client, "/auth/confirmation/confirm", {"token": token})

    assert response.status_code == 200
    assert set(response.json()) == {"subject", "csrf_proof"}
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("platformops_session=") and "HttpOnly" in cookie and "Secure" in cookie
    jwt = cookie.split(";")[0].split("=", 1)[1]
    assert jwt not in response.text and token not in response.text and token not in cookie
    assert response.headers["cache-control"] == "no-store"


def test_the_intent_check_does_not_consume_and_the_token_then_confirms_exactly_once():
    client, service, delivery = _client()
    token = _token(service, delivery)

    first = _post(client, "/auth/confirmation/intent", {"token": token})
    second = _post(client, "/auth/confirmation/intent", {"token": token})
    confirmed = _post(client, "/auth/confirmation/confirm", {"token": token})
    replay = _post(client, "/auth/confirmation/confirm", {"token": token})

    assert first.json() == second.json() == {"valid": True}
    assert "set-cookie" not in first.headers and first.headers["cache-control"] == "no-store"
    assert confirmed.status_code == 200 and replay.status_code != 200
    assert _post(client, "/auth/confirmation/intent", {"token": token}).json() == {"valid": False}


def test_an_unknown_expired_and_consumed_token_fail_identically_with_no_cookie():
    client, service, delivery = _client(token_ttl_seconds=60)
    long_ago = datetime.now(timezone.utc) - timedelta(hours=2)
    expired = _token(service, delivery, now=long_ago)
    consumed_client, consumed_service, consumed_delivery = _client()
    consumed = _token(consumed_service, consumed_delivery)
    assert _post(consumed_client, "/auth/confirmation/confirm", {"token": consumed}).status_code == 200

    outcomes = [
        _post(client, "/auth/confirmation/confirm", {"token": "no-such-token"}),
        _post(client, "/auth/confirmation/confirm", {"token": expired}),
        _post(consumed_client, "/auth/confirmation/confirm", {"token": consumed}),
    ]

    assert len({(r.status_code, r.text) for r in outcomes}) == 1
    assert all(r.status_code == 400 and "set-cookie" not in r.headers for r in outcomes)
    assert all(r.headers["cache-control"] == "no-store" for r in outcomes)


@pytest.mark.parametrize("route", _ROUTES)
@pytest.mark.parametrize("origin", [None, "https://evil.example", _ORIGIN + "/", "http://platformops.example"])
def test_a_missing_or_wrong_origin_is_refused_before_the_token_is_touched(route, origin):
    client, service, delivery = _client()
    token = _token(service, delivery)

    response = _post(client, route, {"token": token}, origin=origin)

    assert response.status_code == 403 and "set-cookie" not in response.headers and token not in response.text
    assert _post(client, "/auth/confirmation/intent", {"token": token}).json() == {"valid": True}


@pytest.mark.parametrize("route", _ROUTES)
def test_a_token_in_the_query_or_path_is_not_accepted(route):
    client, service, delivery = _client()
    token = _token(service, delivery)

    response = client.post(f"{route}?token={token}", headers={"origin": _ORIGIN})

    assert response.status_code == 400 and token not in response.text
    assert _post(client, "/auth/confirmation/intent", {"token": token}).json() == {"valid": True}


@pytest.mark.parametrize("route", _ROUTES)
@pytest.mark.parametrize("body", [{}, {"token": ""}, {"token": 5}, {"token": "x", "extra": 1}, {"token": "x" * 513}, []])
def test_a_malformed_body_is_a_generic_400_that_does_not_echo_the_input(route, body):
    client, _, _ = _client()

    response = _post(client, route, body)

    assert response.status_code == 400 and response.json() == {"detail": "invalid request"}


@pytest.mark.parametrize("route", _ROUTES)
def test_a_get_cannot_consume_or_inspect_so_a_mail_scanner_is_harmless(route):
    client, service, delivery = _client()
    token = _token(service, delivery)

    response = client.get(route, headers={"origin": _ORIGIN})

    assert response.status_code == 405
    assert _post(client, "/auth/confirmation/intent", {"token": token}).json() == {"valid": True}
