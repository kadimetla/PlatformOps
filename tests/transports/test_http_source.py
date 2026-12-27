"""The `/login` source comes from the trusted-proxy policy (compose task 3c.2)."""
from fastapi.testclient import TestClient

from gateway.auth.client_source import parse_trusted_proxy_cidrs
from gateway.command_router import ControlPlaneCommandRouter
from tests.transports.test_http import _ORIGIN, _app_and_session, _command_body, _fake
from transports.http import create_app


def _seen_sources(*, peer, headers, trusted=None):
    seen = []

    async def login(invocation):
        seen.append(invocation.source)
        return {"message": "verification pending"}

    authenticator, resolver, _ = _app_and_session()
    options = {} if trusted is None else {"trusted_proxies": parse_trusted_proxy_cidrs(trusted)}
    client = TestClient(
        create_app(model=_fake(), authenticator=authenticator, actor_resolver=resolver,
                   command_router=ControlPlaneCommandRouter({"login_registration": login}), **options),
        client=(peer, 50000),
    )
    response = client.post("/commands", json=_command_body("/login", {"email": "alice@example.com"}),
                           headers={"origin": _ORIGIN, **headers})
    assert response.status_code == 200
    return seen


def test_by_default_no_proxy_is_trusted_and_the_header_is_ignored():
    assert _seen_sources(peer="203.0.113.9", headers={"x-forwarded-for": "198.51.100.1"}) == ["203.0.113.9"]


def test_a_spoofed_header_from_an_untrusted_peer_is_ignored():
    assert _seen_sources(peer="203.0.113.9", headers={"x-forwarded-for": "198.51.100.1"},
                         trusted="10.0.0.0/8") == ["203.0.113.9"]


def test_a_trusted_proxy_speaks_for_the_client():
    assert _seen_sources(peer="10.1.2.3", headers={"x-forwarded-for": "198.51.100.1"},
                         trusted="10.0.0.0/8") == ["198.51.100.1"]


def test_two_users_behind_one_proxy_are_two_sources():
    one = _seen_sources(peer="10.1.2.3", headers={"x-forwarded-for": "198.51.100.1"}, trusted="10.0.0.0/8")
    two = _seen_sources(peer="10.1.2.3", headers={"x-forwarded-for": "198.51.100.2"}, trusted="10.0.0.0/8")

    assert one != two
