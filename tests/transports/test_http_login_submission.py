"""The public in-chat login submission is email-only (build-chat-workflow-context 3.6).

`/login` needs no session, so its payload is the whole attack surface: it accepts
an email address and nothing else. A rejected submission must start no
registration, deliver no link, set no cookie and echo nothing back. The real
registration service is used, so "no delivery" means no attempt was started.
"""
import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from gateway.auth.registration import (
    InMemoryUserRegistrationStore,
    InMemoryVerificationAttemptStore,
    RegistrationService,
)
from gateway.command_router import CommandInvocation, CommandRoute, ControlPlaneCommand, ControlPlaneCommandRouter
from gateway.login_registration_handler import build_login_registration_handler
from tests.transports.test_http import _ORIGIN, _app_and_session, _command_body, _fake
from transports.http import create_app

EMAIL = "alice@example.com"

# Every kind of authority-bearing field task 3.6 names, in the spellings a client
# might use. None may ride along with the email.
FORBIDDEN = [
    "route", "path", "organization", "organization_id", "org", "organizationId", "target", "target_scope",
    "scope", "provider", "provider_account", "role", "role_arn", "roles", "grant", "grants", "execution_grants",
    "credential", "credentials", "token", "verification_token", "magic_link_token", "jwt", "session",
    "session_token", "cookie", "platformops_session", "csrf", "csrf_proof", "x-csrf-proof", "csrfProof",
]


class _Delivery:
    def __init__(self):
        self.sent = []

    def send_verification(self, *, email, token):
        self.sent.append(email)


def _service():
    delivery = _Delivery()
    return RegistrationService(
        attempts=InMemoryVerificationAttemptStore(), users=InMemoryUserRegistrationStore(),
        delivery=delivery, token_hmac_key=b"test-key",
    ), delivery


def _client(service):
    authenticator, resolver, _ = _app_and_session()
    router = ControlPlaneCommandRouter({"login_registration": build_login_registration_handler(service)})
    return TestClient(create_app(model=_fake(), authenticator=authenticator, actor_resolver=resolver,
                                 command_router=router))


def _login(client, payload):
    return client.post("/commands", json=_command_body("/login", payload), headers={"origin": _ORIGIN})


@pytest.mark.parametrize("field", FORBIDDEN)
def test_an_authority_bearing_field_is_rejected_and_nothing_starts(field):
    service, delivery = _service()
    client = _client(service)

    response = _login(client, {"email": EMAIL, field: "https://attacker.example/x"})

    # Two layers can answer: a shared denylist that names the key, and behind it
    # the strict allow-list model. Either way it is a 400, and the value is never echoed.
    assert response.status_code == 400
    assert response.json()["detail"] in {"invalid login payload", f"payload field {field!r} is not accepted"}
    assert "attacker" not in response.text
    assert "set-cookie" not in response.headers
    assert delivery.sent == []


@pytest.mark.parametrize("payload", [
    {}, {"email": ""}, {"email": None}, {"email": 5}, {"email": ["a@example.com"]}, {"email": "a" * 321},
    {"email": {"address": EMAIL}},
])
def test_a_missing_or_malformed_email_is_rejected_and_nothing_starts(payload):
    service, delivery = _service()

    response = _login(_client(service), payload)

    assert response.status_code == 400 and response.json() == {"detail": "invalid login payload"}
    assert delivery.sent == []


def test_a_valid_email_still_works_without_any_session_and_after_rejections():
    service, delivery = _service()
    client = _client(service)
    _login(client, {"email": EMAIL, "role": "admin"})

    response = _login(client, {"email": EMAIL})

    assert response.status_code == 200
    assert delivery.sent == [EMAIL]


@pytest.mark.parametrize("field", ["role", "csrf_proof", "target", "token"])
def test_the_handler_itself_refuses_extra_fields_so_it_is_safe_without_the_http_check(field):
    service, delivery = _service()
    handler = build_login_registration_handler(service)

    with pytest.raises(ValidationError):
        asyncio.run(handler(CommandInvocation(
            route=CommandRoute(ControlPlaneCommand.LOGIN, "login_registration", False),
            principal=None, payload={"email": EMAIL, field: "x"}, source="203.0.113.9")))

    assert delivery.sent == []
