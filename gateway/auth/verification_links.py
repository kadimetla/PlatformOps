"""Verification-link construction and the development console adapter.

The link boundary is the only place a URL is built. The opaque token goes in
the fragment of the browser login page, never in a path or query, so a mail
scanner that follows the link sends a token-free request. Adapters receive a
finished link and build nothing.
"""
import re
import sys
from typing import Protocol, TextIO

# Token alphabet of secrets.token_urlsafe: nothing that changes the meaning of a fragment.
_TOKEN = re.compile(r"[A-Za-z0-9_-]+")


def build_verification_link(origin: str, token: str) -> str:
    if not _TOKEN.fullmatch(token):
        raise ValueError("verification token cannot be placed in a link fragment")
    return f"{origin.rstrip('/')}/login#token={token}"


class VerificationLinkSender(Protocol):
    def send_link(self, *, email: str, link: str) -> None: ...


class LinkingVerificationDelivery:
    """Implements `VerificationEmailDelivery` on top of a link sender."""

    def __init__(self, origin: str, sender: VerificationLinkSender) -> None:
        self._origin = origin
        self._sender = sender

    def send_verification(self, *, email: str, token: str) -> None:
        self._sender.send_link(email=email, link=build_verification_link(self._origin, token))


class ConsoleLinkSender:
    """Development only: writes the link, and nothing else, to stderr."""

    def __init__(self, environment: str, *, stream: TextIO | None = None) -> None:
        if environment == "production":
            raise RuntimeError("the console link sender is not allowed in production")
        self._stream = stream

    def send_link(self, *, email: str, link: str) -> None:
        stream = self._stream if self._stream is not None else sys.stderr
        print(link, file=stream, flush=True)
