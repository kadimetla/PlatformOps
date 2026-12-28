"""The whole sign-in flow with fakes (first-slice 4.5, compose 3.4).

Request a link through `/login`, take the token from the delivered link,
confirm it, use the returned cookie and proof on `/runs`, and get "no authorized
target" because the signed-in actor has no grants. In-memory stores only, so it
runs everywhere; the same flow against PostgreSQL is in test_gateway_app.py.
"""
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from gateway.auth.registration import (
    InMemoryUserRegistrationStore,
    InMemoryVerificationAttemptStore,
    RegistrationService,
)
from gateway.auth.verification_links import LinkingVerificationDelivery
from gateway.browser_runtime_actor import StoredBrowserRuntimeActorResolver, browser_runtime_actor
from gateway.browser_sessions import (
    BrowserSessionAuthenticator,
    BrowserSessionIssuer,
    BrowserSessionSigningKey,
    InMemoryBrowserSessionRepository,
    StaticBrowserSessionSigningKeyProvider,
)
from gateway.command_router import ControlPlaneCommandRouter
from gateway.login_confirmation_handler import LoginConfirmationHandler
from gateway.login_registration_handler import build_login_registration_handler
from tests.transports.test_http import _DirectFake, _ORIGIN, _command_body, _run_input
from transports.http import create_app


class _Links:
    """Stands in for the console adapter: keeps the finished link."""

    def __init__(self):
        self.links = []

    def send_link(self, *, email, link):
        self.links.append(link)


class _EveryActiveAccountHasNoGrants:
    """What the PostgreSQL store does for an active account: an actor, no grants."""

    def get_active_actor(self, *, issuer, subject):
        return browser_runtime_actor(subject=subject, email="signed-in@example.com")


def _served(model):
    sessions = InMemoryBrowserSessionRepository(csrf_hmac_key=b"test-csrf-key")
    keys = StaticBrowserSessionSigningKeyProvider(
        BrowserSessionSigningKey(key_id="k", secret=b"test-signing-key-that-is-at-least-32-bytes"))
    links = _Links()
    service = RegistrationService(
        attempts=InMemoryVerificationAttemptStore(), users=InMemoryUserRegistrationStore(),
        delivery=LinkingVerificationDelivery(_ORIGIN, links), token_hmac_key=b"test-key")
    app = create_app(
        model=model,
        authenticator=BrowserSessionAuthenticator(repository=sessions, signing_keys=keys, expected_origin=_ORIGIN),
        actor_resolver=StoredBrowserRuntimeActorResolver(_EveryActiveAccountHasNoGrants()),
        command_router=ControlPlaneCommandRouter({"login_registration": build_login_registration_handler(service)}),
        confirmation=LoginConfirmationHandler(service, browser_sessions=BrowserSessionIssuer(
            repository=sessions, signing_keys=keys, csrf_hmac_key=b"test-csrf-key")),
        agent_mode=True,
    )
    return TestClient(app), links


def _model():
    return _DirectFake(
        AIMessage(content="", tool_calls=[{"name": "provision", "args": {"request": "deploy invoices"}, "id": "p1"}]),
        AIMessage(content="No target."),
    )


def test_a_user_signs_in_by_link_and_provisioning_fails_closed_for_the_actor_with_no_grants():
    client, links = _served(_model())
    origin = {"origin": _ORIGIN}

    requested = client.post("/commands", json=_command_body("/login", {"email": "alice@example.com"}), headers=origin)
    (link,) = links.links
    token = urlsplit(link).fragment.removeprefix("token=")
    confirmed = client.post("/auth/confirmation/confirm", json={"token": token}, headers=origin)
    client.cookies.set("platformops_session", confirmed.headers["set-cookie"].split(";")[0].split("=", 1)[1])
    run = client.post("/runs", json=_run_input(
        "t1", "r1", text="deploy invoices", forwarded_props={"scope": "aiq:it/invoices/dev"}),
        headers={**origin, "x-csrf-proof": confirmed.json()["csrf_proof"]})

    assert requested.status_code == 200 and link.startswith(f"{_ORIGIN}/login#token=")
    assert confirmed.status_code == 200 and set(confirmed.json()) == {"subject", "csrf_proof"}
    assert run.status_code == 200
    assert "target not found or not accessible" in run.text
    assert '"ready_to_route":false' in run.text and '"approval_required":false' in run.text


def test_without_confirming_the_link_nothing_is_authenticated():
    client, links = _served(_model())
    origin = {"origin": _ORIGIN}
    client.post("/commands", json=_command_body("/login", {"email": "alice@example.com"}), headers=origin)

    run = client.post("/runs", json=_run_input("t1", "r1", text="deploy invoices"), headers=origin)

    assert links.links and run.status_code == 401


def test_a_proof_from_one_session_does_not_authenticate_another_users_cookie():
    client, links = _served(_model())
    origin = {"origin": _ORIGIN}
    tokens = []
    for email in ("alice@example.com", "bob@example.com"):
        client.post("/commands", json=_command_body("/login", {"email": email}), headers=origin)
        tokens.append(urlsplit(links.links[-1]).fragment.removeprefix("token="))
    alice = client.post("/auth/confirmation/confirm", json={"token": tokens[0]}, headers=origin)
    bob = client.post("/auth/confirmation/confirm", json={"token": tokens[1]}, headers=origin)
    client.cookies.set("platformops_session", alice.headers["set-cookie"].split(";")[0].split("=", 1)[1])

    run = client.post("/runs", json=_run_input("t1", "r1", text="deploy invoices"),
                      headers={**origin, "x-csrf-proof": bob.json()["csrf_proof"]})

    assert run.status_code == 401
