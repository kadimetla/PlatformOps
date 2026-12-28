"""Frozen gateway settings, parsed once from the environment.

Importing this module reads nothing and connects to nothing; `from_environment`
does the parsing, and every failure names the variable and never its value, so
a database password or a key cannot reach a log or a traceback through here.

PostgreSQL is the store in local development and production (decided
2026-12-25), so the database URL is required and must be a PostgreSQL URL.
"""
import os
from dataclasses import dataclass, field
from typing import Mapping
from urllib.parse import urlsplit

from gateway.auth.client_source import Network, parse_trusted_proxy_cidrs
from gateway.browser_sessions import _decode_base64url_secret

_ENVIRONMENTS = ("local", "production")
_LOCAL_HOSTS = ("localhost", "127.0.0.1")
_MIN_KEY_BYTES = 32


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name)
    if not value:
        raise ValueError(f"{name} is required")
    return value


def read_database_url(env: Mapping[str, str]) -> str:
    url = _required(env, "PLATFORMOPS_DATABASE_URL")
    try:
        parts = urlsplit(url)
        valid = (
            parts.scheme in ("postgresql", "postgres")
            and bool(parts.hostname)
            and bool(parts.path.strip("/"))
        )
        parts.port  # noqa: B018 -- raises ValueError for a malformed port
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(
            "PLATFORMOPS_DATABASE_URL must be a postgresql:// URL with a host and a database name"
        ) from None
    return url


def database_label(url: str) -> str:
    """host:port/database -- safe to log; never the user or the password."""
    parts = urlsplit(url)
    return f"{parts.hostname}:{parts.port or 5432}/{parts.path.strip('/')}"


def _read_origin(env: Mapping[str, str], environment: str) -> str:
    origin = _required(env, "PLATFORMOPS_BROWSER_ORIGIN")
    try:
        parts = urlsplit(origin)
        port = f":{parts.port}" if parts.port else ""
        exact = (
            parts.scheme in ("http", "https")
            and bool(parts.hostname)
            and parts.username is None
            and parts.path == ""
            and not parts.query
            and not parts.fragment
            and parts.netloc == f"{parts.hostname}{port}"
        )
        local_http = environment == "local" and parts.hostname in _LOCAL_HOSTS
        valid = exact and (parts.scheme == "https" or local_http)
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(
            "PLATFORMOPS_BROWSER_ORIGIN must be an exact origin such as https://host[:port] "
            "(plain http only for localhost in the local environment)"
        ) from None
    return origin


def _read_key(env: Mapping[str, str], name: str) -> bytes:
    encoded = _required(env, name)
    try:
        key = _decode_base64url_secret(encoded)
        if len(key) < _MIN_KEY_BYTES:
            raise ValueError
    except ValueError:
        raise ValueError(
            f"{name} must be base64url text decoding to at least {_MIN_KEY_BYTES} bytes"
        ) from None
    return key


_DELIVERY_ADAPTERS = ("console",)


def _read_delivery(env: Mapping[str, str]) -> str:
    value = env.get("PLATFORMOPS_VERIFICATION_DELIVERY", "console")
    if value not in _DELIVERY_ADAPTERS:
        raise ValueError(
            f"PLATFORMOPS_VERIFICATION_DELIVERY must be one of: {', '.join(_DELIVERY_ADAPTERS)}"
        )
    return value


def _read_bool(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = env.get(name)
    if raw is None:
        return default
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    raise ValueError(f"{name} must be true or false")


@dataclass(frozen=True)
class GatewaySettings:
    environment: str
    database_url: str = field(repr=False)
    browser_origin: str
    csrf_hmac_key: bytes = field(repr=False)
    registration_hmac_key: bytes = field(repr=False)
    agent_mode: bool
    trusted_proxy_cidrs: tuple[Network, ...] = ()
    verification_delivery: str = "console"

    @property
    def database_label(self) -> str:
        return database_label(self.database_url)

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> "GatewaySettings":
        env = os.environ if environ is None else environ
        environment = env.get("PLATFORMOPS_ENVIRONMENT", "local")
        if environment not in _ENVIRONMENTS:
            raise ValueError("PLATFORMOPS_ENVIRONMENT must be local or production")
        return cls(
            environment=environment,
            database_url=read_database_url(env),
            browser_origin=_read_origin(env, environment),
            csrf_hmac_key=_read_key(env, "PLATFORMOPS_CSRF_HMAC_KEY"),
            registration_hmac_key=_read_key(env, "PLATFORMOPS_REGISTRATION_HMAC_KEY"),
            agent_mode=_read_bool(env, "PLATFORMOPS_AGENT_MODE", False),
            trusted_proxy_cidrs=parse_trusted_proxy_cidrs(env.get("PLATFORMOPS_TRUSTED_PROXY_CIDRS")),
            verification_delivery=_read_delivery(env),
        )
