"""Verification-link construction and the console adapter
(compose-browser-gateway-app tasks 3.1 and 3b.1).

The link boundary is the only place a URL is built: the token goes in the
fragment of the login page, never in a path or query, so a mail scanner's GET
carries no token. Adapters receive a finished link and build nothing.
"""
import io
from urllib.parse import urlsplit

import pytest

from gateway.auth.registration import (
    InMemoryUserRegistrationStore,
    InMemoryVerificationAttemptStore,
    RegistrationService,
)
from gateway.auth.verification_links import (
    ConsoleLinkSender,
    LinkingVerificationDelivery,
    build_verification_link,
)

ORIGIN = "http://localhost:5173"
TOKEN = "tok_AbC-123_xyz"


class _Sender:
    def __init__(self, error=None):
        self.links = []
        self.error = error

    def send_link(self, *, email, link):
        if self.error:
            raise self.error
        self.links.append((email, link))


def test_the_token_is_only_in_the_fragment_of_the_login_page():
    link = build_verification_link(ORIGIN, TOKEN)

    parts = urlsplit(link)
    assert (parts.scheme, parts.netloc, parts.path) == ("http", "localhost:5173", "/login")
    assert parts.query == ""
    assert parts.fragment == f"token={TOKEN}"
    assert TOKEN not in link.split("#")[0]


def test_a_trailing_slash_on_the_origin_does_not_change_the_link():
    assert build_verification_link(ORIGIN + "/", TOKEN) == build_verification_link(ORIGIN, TOKEN)


@pytest.mark.parametrize("token", ["", "a b", "a#b", "a?b", "a/b"])
def test_a_token_that_would_not_survive_a_fragment_is_refused(token):
    with pytest.raises(ValueError):
        build_verification_link(ORIGIN, token)


def test_delivery_hands_the_adapter_a_finished_fragment_only_link():
    sender = _Sender()

    LinkingVerificationDelivery(ORIGIN, sender).send_verification(email="alice@example.com", token=TOKEN)

    assert sender.links == [("alice@example.com", f"{ORIGIN}/login#token={TOKEN}")]


def test_the_console_adapter_prints_only_the_link_and_not_the_address():
    out = io.StringIO()

    ConsoleLinkSender("local", stream=out).send_link(email="alice@example.com", link=f"{ORIGIN}/login#token={TOKEN}")

    assert out.getvalue().strip() == f"{ORIGIN}/login#token={TOKEN}"
    assert "alice" not in out.getvalue()


def test_the_console_adapter_refuses_production_before_writing_anything():
    out = io.StringIO()

    with pytest.raises(RuntimeError):
        ConsoleLinkSender("production", stream=out)

    assert out.getvalue() == ""


def test_the_console_adapter_defaults_to_stderr_not_stdout(capsys):
    ConsoleLinkSender("local").send_link(email="a@example.com", link=f"{ORIGIN}/login#token={TOKEN}")

    captured = capsys.readouterr()
    assert captured.out == "" and TOKEN in captured.err


class _Diagnostics:
    def __init__(self):
        self.details = []

    def record_delivery_failure(self, *, detail):
        self.details.append(detail)


def _service(sender, diagnostics):
    return RegistrationService(
        attempts=InMemoryVerificationAttemptStore(),
        delivery=LinkingVerificationDelivery(ORIGIN, sender),
        token_hmac_key=b"test-key",
        diagnostics=diagnostics,
        users=InMemoryUserRegistrationStore(),
    )


def test_a_delivery_failure_keeps_the_generic_response_and_records_no_link_token_or_address():
    leaky = RuntimeError(f"smtp refused alice@example.com for {ORIGIN}/login#token={TOKEN}")
    diagnostics = _Diagnostics()

    response = _service(_Sender(error=leaky), diagnostics).request_registration("alice@example.com")

    assert response.model_dump() == _service(_Sender(), _Diagnostics()).request_registration("alice@example.com").model_dump()
    recorded = " ".join(diagnostics.details)
    assert diagnostics.details and "alice" not in recorded and TOKEN not in recorded and "#token" not in recorded


def test_the_real_service_delivers_a_link_whose_token_confirms_the_attempt():
    sender = _Sender()
    service = _service(sender, _Diagnostics())

    service.request_registration("alice@example.com")

    (email, link), = sender.links
    token = urlsplit(link).fragment.removeprefix("token=")
    assert email == "alice@example.com"
    assert service.verification_intent(token) is True
