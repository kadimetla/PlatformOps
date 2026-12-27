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
PLATFORMOPS_CSRF_HMAC_KEY and, outside production,
PLATFORMOPS_BROWSER_SESSION_LOCAL_SIGNING_KEY are required (base64url keys of at
least 32 bytes). PLATFORMOPS_ENVIRONMENT (local|production, default local),
PLATFORMOPS_AGENT_MODE (true|false, default false) and
PLATFORMOPS_TRUSTED_PROXY_CIDRS (comma-separated CIDRs of proxies that may speak
for a client; unset trusts none) are optional. The model comes
from PLATFORMOPS_MODEL and PLATFORMOPS_LITELLM_API_BASE as before.

Runtime actors come from the PostgreSQL account tables with empty grants. Not
wired yet, so the served app has no sign-in route: the session issuer, the
confirmation endpoints and the mail adapter (compose-browser-gateway-app 3.x and
3b.1). A session can only be created by code that holds the signing key, and an
actor without a grant gets "target not found or not accessible" from `/runs`.
"""
import logging
import os
import sys
from typing import Any, Callable, Mapping

import psycopg
from fastapi import FastAPI

from gateway.auth.postgres import apply_user_registration_migrations
from gateway.browser_runtime_actor import StoredBrowserRuntimeActorResolver
from gateway.browser_runtime_actor_postgres import PostgresBrowserRuntimeActorStore
from gateway.browser_sessions import (
    BrowserSessionAuthenticator,
    LocalEnvironmentBrowserSessionSigningKeyProvider,
)
from gateway.browser_sessions_postgres import (
    PostgresBrowserSessionRepository,
    apply_browser_session_migrations,
)
from gateway.settings import GatewaySettings, database_label, read_database_url
from transports.http import _build_model, create_app

_log = logging.getLogger("platformops.gateway")
_REQUIRED_MIGRATIONS = ("001_user_registration", "002_browser_sessions")
_MIGRATE_HINT = "run `python -m transports.gateway_app migrate`"


def _make_startup_visible() -> None:
    """uvicorn configures only its own loggers, so with no handler anywhere the
    startup line (database and mode) would be dropped. Add one only then."""
    if not _log.hasHandlers():
        _log.addHandler(logging.StreamHandler())
        _log.setLevel(logging.INFO)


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
        app = create_app(
            model=(model_factory or _build_model)(),
            authenticator=authenticator,
            actor_resolver=StoredBrowserRuntimeActorResolver(
                PostgresBrowserRuntimeActorStore(connection)
            ),
            agent_mode=settings.agent_mode,
            trusted_proxies=settings.trusted_proxy_cidrs,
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
    """Apply the registration migration, then the browser-session one, which
    depends on it. Both are idempotent."""
    env = os.environ if environ is None else environ
    url = read_database_url(env)
    connection = _open(url, connect)
    try:
        apply_user_registration_migrations(connection)
        apply_browser_session_migrations(connection)
    finally:
        connection.close()
    _log.info("migrated %s", database_label(url))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if sys.argv[1:] != ["migrate"]:
        sys.exit("usage: python -m transports.gateway_app migrate")
    migrate()
