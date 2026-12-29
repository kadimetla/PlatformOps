"""The served gateway: an app factory, not a module-level app.

    uvicorn --factory transports.gateway_app:create_gateway_app
    python -m transports.gateway_app migrate

Importing this module opens no connection, reads no key and builds no model; the
factory does that, from explicit settings (`gateway/settings.py`), and stops
startup on a missing or malformed setting, a development signing key in
production, an unreachable database, or a database that is not migrated.

PostgreSQL is required in local development and production (decided
2026-12-25). In-memory stores are test doubles and are not used here.

Environment: PLATFORMOPS_DATABASE_URL, PLATFORMOPS_BROWSER_ORIGIN,
PLATFORMOPS_CSRF_HMAC_KEY, PLATFORMOPS_REGISTRATION_HMAC_KEY and, outside
production, PLATFORMOPS_BROWSER_SESSION_LOCAL_SIGNING_KEY are required (base64url
keys of at least 32 bytes). PLATFORMOPS_ENVIRONMENT (local|production, default
local), PLATFORMOPS_AGENT_MODE (true|false, default false),
PLATFORMOPS_VERIFICATION_DELIVERY (console, the default and only adapter yet) and
PLATFORMOPS_TRUSTED_PROXY_CIDRS (comma-separated CIDRs of proxies that may speak
for a client; unset trusts none) are optional. The model comes
from PLATFORMOPS_MODEL and PLATFORMOPS_LITELLM_API_BASE as before.

Sign-in is passwordless: `/login` (the only registered command) sends a link
through the configured adapter, and the confirmation endpoints turn it into a
session. In local development the adapter is the console, which writes the link
to stderr; it refuses production. Runtime actors come from the PostgreSQL account
tables with empty grants, so a signed-in user without a grant gets "target not
found or not accessible" from `/runs`.
"""
import hashlib
import hmac
import logging
import os
import sys
from typing import Any, Callable, Mapping

import psycopg
from fastapi import FastAPI

from gateway.auth.postgres import PostgresUserRegistrationRepository, apply_user_registration_migrations
from gateway.auth.rate_limit_postgres import PostgresRegistrationRateLimiter, apply_registration_rate_migrations
from gateway.auth.registration import RegistrationService
from gateway.auth.verification_links import ConsoleLinkSender, LinkingVerificationDelivery
from gateway.browser_runtime_actor import StoredBrowserRuntimeActorResolver
from gateway.browser_runtime_actor_postgres import PostgresBrowserRuntimeActorStore
from gateway.browser_sessions import (
    BrowserSessionAuthenticator,
    BrowserSessionIssuer,
    LocalEnvironmentBrowserSessionSigningKeyProvider,
)
from gateway.command_router import ControlPlaneCommandRouter
from gateway.login_confirmation_handler import LoginConfirmationHandler
from gateway.login_registration_handler import build_login_registration_handler
from gateway.browser_sessions_postgres import (
    PostgresBrowserSessionRepository,
    apply_browser_session_migrations,
)
from gateway.settings import GatewaySettings, database_label, read_database_url
from transports.http import _build_model, create_app

_log = logging.getLogger("platformops.gateway")
_REQUIRED_MIGRATIONS = ("001_user_registration", "002_browser_sessions", "003_registration_rate_events")
_MIGRATE_HINT = "run `python -m transports.gateway_app migrate`"


def _make_startup_visible() -> None:
    """uvicorn configures only its own loggers, so with no handler anywhere the
    startup line (database and mode) would be dropped. Add one only then."""
    if not _log.hasHandlers():
        _log.addHandler(logging.StreamHandler())
        _log.setLevel(logging.INFO)


class _LogDiagnostics:
    """Delivery failures are logged as the service already redacted them: no
    address, token or link."""

    def record_delivery_failure(self, *, detail: str) -> None:
        _log.warning("verification delivery failed: %s", detail)


def _derive_key(key: bytes, purpose: bytes) -> bytes:
    """One configured secret, one derived key per purpose, never reused raw."""
    return hmac.new(key, purpose, hashlib.sha256).digest()


def _open(url: str, connect: Callable[..., Any] | None):
    try:
        return (connect or psycopg.connect)(url, autocommit=True)
    except psycopg.Error as error:
        raise RuntimeError(
            f"cannot connect to the database at {database_label(url)} ({type(error).__name__})"
        ) from None


def _require_migrated(connection: Any, label: str) -> None:
    try:
        rows = connection.execute("SELECT version FROM auth_schema_migrations").fetchall()
    except psycopg.errors.UndefinedTable:
        rows = []
    present = {row[0] for row in rows}
    missing = [version for version in _REQUIRED_MIGRATIONS if version not in present]
    if missing:
        raise RuntimeError(
            f"database {label} is not migrated (missing {', '.join(missing)}); {_MIGRATE_HINT}"
        )


def create_gateway_app(
    environ: Mapping[str, str] | None = None,
    *,
    connect: Callable[..., Any] | None = None,
    model_factory: Callable[[], Any] | None = None,
) -> FastAPI:
    _make_startup_visible()
    env = os.environ if environ is None else environ
    settings = GatewaySettings.from_environment(env)
    keys = LocalEnvironmentBrowserSessionSigningKeyProvider.from_environment(env)
    connection = _open(settings.database_url, connect)
    try:
        _require_migrated(connection, settings.database_label)
        repository = PostgresBrowserSessionRepository(
            connection, csrf_hmac_key=settings.csrf_hmac_key
        )
        authenticator = BrowserSessionAuthenticator(
            repository=repository, signing_keys=keys, expected_origin=settings.browser_origin
        )
        registrations = PostgresUserRegistrationRepository(connection)
        if settings.verification_delivery == "console":
            sender = ConsoleLinkSender(settings.environment)
        service = RegistrationService(
            attempts=registrations,
            users=registrations,
            delivery=LinkingVerificationDelivery(settings.browser_origin, sender),
            token_hmac_key=settings.registration_hmac_key,
            rate_limiter=PostgresRegistrationRateLimiter(
                connection,
                hmac_key=_derive_key(settings.registration_hmac_key, b"platformops-registration-rate-limit"),
            ),
            diagnostics=_LogDiagnostics(),
        )
        issuer = BrowserSessionIssuer(
            repository=repository, signing_keys=keys, csrf_hmac_key=settings.csrf_hmac_key
        )
        app = create_app(
            model=(model_factory or _build_model)(),
            authenticator=authenticator,
            actor_resolver=StoredBrowserRuntimeActorResolver(
                PostgresBrowserRuntimeActorStore(connection)
            ),
            agent_mode=settings.agent_mode,
            trusted_proxies=settings.trusted_proxy_cidrs,
            command_router=ControlPlaneCommandRouter(
                {"login_registration": build_login_registration_handler(service)}
            ),
            confirmation=LoginConfirmationHandler(
                service, browser_sessions=issuer, transaction=connection.transaction
            ),
        )
    except BaseException:
        connection.close()
        raise
    _log.info(
        "gateway database %s (environment: %s)", settings.database_label, settings.environment
    )
    return app


def migrate(
    environ: Mapping[str, str] | None = None, *, connect: Callable[..., Any] | None = None
) -> None:
    """Apply the registration migration, then the browser-session and rate-event
    ones, which depend on it. All are idempotent."""
    env = os.environ if environ is None else environ
    url = read_database_url(env)
    connection = _open(url, connect)
    try:
        apply_user_registration_migrations(connection)
        apply_browser_session_migrations(connection)
        apply_registration_rate_migrations(connection)
    finally:
        connection.close()
    _log.info("migrated %s", database_label(url))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if sys.argv[1:] != ["migrate"]:
        sys.exit("usage: python -m transports.gateway_app migrate")
    migrate()
