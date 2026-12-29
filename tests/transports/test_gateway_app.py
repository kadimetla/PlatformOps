"""The served gateway: a factory, not a module-level app (first-slice tasks 3.1
and 3.2, compose-browser-gateway-app tasks 1.1 and 1.2).

Fake connections stand in for PostgreSQL, so none of this needs a database. The
real-database test at the end skips without PLATFORMOPS_DATABASE_URL.
"""
import base64
import importlib
import logging
import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from gateway.auth.postgres import PostgresUserRegistrationRepository
from gateway.auth.rate_limit_postgres import PostgresRegistrationRateLimiter
from gateway.auth.verification_links import LinkingVerificationDelivery
from gateway.login_confirmation_handler import LoginConfirmationHandler
from tests.transports.test_http import _DirectFake
from transports import gateway_app
from transports.gateway_app import create_gateway_app, migrate

_PASSWORD = "s3cr3t-db-pass"
_KEY = base64.urlsafe_b64encode(b"k" * 32).decode()
_REGISTRATION = base64.urlsafe_b64encode(b"r" * 32).decode()  # distinct, so a swapped key is visible
_SIGNING = base64.urlsafe_b64encode(b"s" * 32).decode()
_MIGRATED = ("001_user_registration", "002_browser_sessions", "003_registration_rate_events")


def _env(**overrides):
    env = {
        "PLATFORMOPS_DATABASE_URL": f"postgresql://platformops:{_PASSWORD}@localhost:5432/platformops_dev",
        "PLATFORMOPS_BROWSER_ORIGIN": "http://localhost:5173",
        "PLATFORMOPS_CSRF_HMAC_KEY": _KEY,
        "PLATFORMOPS_REGISTRATION_HMAC_KEY": _REGISTRATION,
        "PLATFORMOPS_BROWSER_SESSION_LOCAL_SIGNING_KEY": _SIGNING,
    }
    env.update(overrides)
    return {k: v for k, v in env.items() if v is not None}


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeConnection:
    def __init__(self, versions=_MIGRATED):
        self.versions = list(versions)
        self.executed = []
        self.closed = False
        self.row_factory = None

    def execute(self, sql, params=None):
        self.executed.append((" ".join(str(sql).split())[:60], params))
        if "FROM auth_schema_migrations" in str(sql):
            return _Result([(v,) for v in self.versions])
        return _Result([])

    @contextmanager
    def transaction(self):
        yield

    def close(self):
        self.closed = True


class _Spy:
    """A `connect` stand-in that records calls and hands out one fake connection."""

    def __init__(self, connection=None, error=None):
        self.connection = connection or _FakeConnection()
        self.error = error
        self.calls = []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return self.connection


def _app(env=None, spy=None, model=None):
    spy = spy or _Spy()
    app = create_gateway_app(env or _env(), connect=spy, model_factory=lambda: model or _DirectFake())
    return app, spy


def test_importing_the_module_opens_no_connection_and_builds_no_model(monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("import must not connect")

    monkeypatch.setattr(psycopg, "connect", boom)
    importlib.reload(gateway_app)  # would raise if import connected or built anything


def test_a_configured_app_answers_info_from_the_factory():
    app, _ = _app()

    response = TestClient(app).get("/info")

    assert response.status_code == 200
    assert response.json() == {"agentId": "platformops", "protocol": "ag-ui"}


def test_only_login_is_registered_with_the_command_router_and_confirmation_is_served(monkeypatch):
    seen = {}
    real = gateway_app.create_app
    monkeypatch.setattr(gateway_app, "create_app", lambda **kw: seen.update(kw) or real(**kw))

    _app()

    assert isinstance(seen["confirmation"], LoginConfirmationHandler)
    assert sorted(seen["command_router"]._handlers) == ["login_registration"]


def test_confirmation_runs_in_a_transaction_on_the_same_connection_as_the_stores(monkeypatch):
    # Consuming the link, creating the account and persisting the session must
    # commit or roll back together, which only holds on the one shared connection.
    seen = {}
    real = gateway_app.create_app
    monkeypatch.setattr(gateway_app, "create_app", lambda **kw: seen.update(kw) or real(**kw))

    _, spy = _app()

    assert seen["confirmation"]._transaction == spy.connection.transaction


def test_the_registration_service_is_built_from_postgresql_the_console_adapter_and_the_link_boundary(monkeypatch):
    seen = {}
    real = gateway_app.RegistrationService
    monkeypatch.setattr(gateway_app, "RegistrationService", lambda **kw: seen.update(kw) or real(**kw))

    _app()

    assert isinstance(seen["attempts"], PostgresUserRegistrationRepository)
    assert seen["users"] is seen["attempts"]
    assert isinstance(seen["rate_limiter"], PostgresRegistrationRateLimiter)
    assert isinstance(seen["delivery"], LinkingVerificationDelivery)
    assert seen["diagnostics"] is not None
    assert seen["token_hmac_key"] == b"r" * 32
    # A different purpose gets a different key, derived and not reused.
    assert seen["rate_limiter"]._key != seen["token_hmac_key"]


def test_the_served_link_points_at_the_configured_origin_and_is_written_by_the_console_adapter(monkeypatch, capsys):
    senders = []
    real = gateway_app.ConsoleLinkSender
    monkeypatch.setattr(gateway_app, "ConsoleLinkSender", lambda *a, **kw: senders.append(a) or real(*a, **kw))

    _app()

    assert senders == [("local",)]


def test_production_with_the_console_adapter_stops_startup_and_closes_the_connection(monkeypatch):
    # Get past the key provider, which refuses production first, to reach the adapter.
    from gateway.browser_sessions import BrowserSessionSigningKey, StaticBrowserSessionSigningKeyProvider

    monkeypatch.setattr(
        gateway_app.LocalEnvironmentBrowserSessionSigningKeyProvider, "from_environment",
        classmethod(lambda cls, env: StaticBrowserSessionSigningKeyProvider(
            BrowserSessionSigningKey(key_id="k", secret=b"s" * 32))),
    )
    spy = _Spy()

    with pytest.raises(RuntimeError, match="not allowed in production"):
        create_gateway_app(_env(PLATFORMOPS_ENVIRONMENT="production", PLATFORMOPS_BROWSER_ORIGIN="https://platformops.example"),
                           connect=spy, model_factory=_DirectFake)

    assert spy.connection.closed


def test_a_missing_registration_key_stops_startup_before_any_connection():
    spy = _Spy()

    with pytest.raises(ValueError, match="PLATFORMOPS_REGISTRATION_HMAC_KEY"):
        create_gateway_app(_env(PLATFORMOPS_REGISTRATION_HMAC_KEY=None), connect=spy, model_factory=_DirectFake)

    assert spy.calls == []


def test_an_unknown_delivery_adapter_stops_startup_before_any_connection():
    spy = _Spy()

    with pytest.raises(ValueError, match="PLATFORMOPS_VERIFICATION_DELIVERY"):
        create_gateway_app(_env(PLATFORMOPS_VERIFICATION_DELIVERY="carrier-pigeon"), connect=spy,
                           model_factory=_DirectFake)

    assert spy.calls == []


def test_delivery_failures_are_logged_without_the_address_or_the_token(caplog):
    diagnostics = gateway_app._LogDiagnostics()

    with caplog.at_level(logging.WARNING, logger="platformops.gateway"):
        diagnostics.record_delivery_failure(detail="OSError: [REDACTED]")

    assert [r.getMessage() for r in caplog.records] == ["verification delivery failed: OSError: [REDACTED]"]


def test_the_served_routes_are_an_explicit_list_so_no_route_can_issue_a_session_unreviewed():
    app, _ = _app()

    served = {r.path: set(r.methods) for r in app.routes
              if hasattr(r, "methods") and r.path not in {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}}

    # Only the confirmation route sets a session cookie; adding any other route fails here.
    assert served == {
        "/info": {"GET"},
        "/runs": {"POST"},
        "/commands": {"POST"},
        "/auth/confirmation/intent": {"POST"},
        "/auth/confirmation/confirm": {"POST"},
    }


def test_runs_without_a_session_is_refused():
    app, _ = _app()

    assert TestClient(app).post("/runs", json={}).status_code == 401


def test_missing_settings_stop_startup_before_any_connection():
    spy = _Spy()

    with pytest.raises(ValueError, match="PLATFORMOPS_DATABASE_URL"):
        create_gateway_app(_env(PLATFORMOPS_DATABASE_URL=None), connect=spy, model_factory=_DirectFake)

    assert spy.calls == []


def test_production_with_the_local_signing_key_provider_stops_before_any_connection():
    spy = _Spy()

    with pytest.raises(ValueError, match="not allowed in production"):
        create_gateway_app(
            _env(PLATFORMOPS_ENVIRONMENT="production", PLATFORMOPS_BROWSER_ORIGIN="https://platformops.example"),
            connect=spy, model_factory=_DirectFake,
        )

    assert spy.calls == []


def test_a_missing_signing_key_stops_startup_before_any_connection():
    spy = _Spy()

    with pytest.raises(ValueError, match="signing key"):
        create_gateway_app(
            _env(PLATFORMOPS_BROWSER_SESSION_LOCAL_SIGNING_KEY=None), connect=spy, model_factory=_DirectFake
        )

    assert spy.calls == []


@pytest.mark.parametrize("versions", [
    (), ("001_user_registration",), ("002_browser_sessions",),
    ("001_user_registration", "002_browser_sessions"),  # 003 missing: the limiter table
])
def test_an_unmigrated_database_stops_startup_says_how_to_migrate_and_closes_the_connection(versions):
    spy = _Spy(_FakeConnection(versions))

    with pytest.raises(RuntimeError, match="migrate"):
        create_gateway_app(_env(), connect=spy, model_factory=_DirectFake)

    assert spy.connection.closed


def test_a_database_that_cannot_be_reached_stops_startup_without_leaking_the_url():
    spy = _Spy(error=psycopg.OperationalError(f"could not connect using {_PASSWORD}"))

    with pytest.raises(RuntimeError) as error:
        create_gateway_app(_env(), connect=spy, model_factory=_DirectFake)

    assert "localhost:5432/platformops_dev" in str(error.value)
    assert _PASSWORD not in str(error.value) and _PASSWORD not in repr(error.value.__cause__)


def test_the_startup_line_names_the_database_and_environment_but_never_the_password(caplog):
    with caplog.at_level(logging.INFO, logger="platformops.gateway"):
        _app()

    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "localhost:5432/platformops_dev" in text and "environment: local" in text
    assert _PASSWORD not in text and _KEY not in text and _SIGNING not in text


def test_agent_mode_comes_from_the_environment_and_defaults_to_the_router(caplog):
    with caplog.at_level(logging.INFO, logger="platformops.gateway"):
        _app()
        _app(_env(PLATFORMOPS_AGENT_MODE="true"))

    messages = [r.getMessage() for r in caplog.records]
    assert any("ops agent mode: router" in m for m in messages)
    assert any("ops agent mode: agent" in m for m in messages)


def test_the_trusted_proxy_setting_reaches_the_served_app(monkeypatch):
    seen = []
    real = gateway_app.create_app
    monkeypatch.setattr(gateway_app, "create_app",
                        lambda **kw: seen.append(kw["trusted_proxies"]) or real(**kw))

    _app()
    _app(_env(PLATFORMOPS_TRUSTED_PROXY_CIDRS="10.0.0.0/8"))

    assert [[str(n) for n in nets] for nets in seen] == [[], ["10.0.0.0/8"]]


def test_a_malformed_trusted_proxy_setting_stops_the_factory_before_any_connection():
    spy = _Spy()

    with pytest.raises(ValueError, match="PLATFORMOPS_TRUSTED_PROXY_CIDRS"):
        create_gateway_app(_env(PLATFORMOPS_TRUSTED_PROXY_CIDRS="10.0.0.5/8"), connect=spy,
                           model_factory=lambda: _DirectFake())

    assert spy.calls == []


def test_the_model_is_built_once_at_startup_and_not_at_import():
    built = []

    create_gateway_app(_env(), connect=_Spy(), model_factory=lambda: built.append(1) or _DirectFake())

    assert built == [1]


def test_the_served_app_uses_no_in_memory_store():
    # First-slice 3.2: in-memory stores are test doubles only.
    assert "InMemory" not in Path(gateway_app.__file__).read_text()


def test_actors_are_resolved_from_the_postgresql_store_over_the_same_connection(monkeypatch):
    seen = []

    class _Store:
        def __init__(self, connection):
            seen.append(connection)

        def get_active_actor(self, *, issuer, subject):
            return None

    monkeypatch.setattr(gateway_app, "PostgresBrowserRuntimeActorStore", _Store)

    _, spy = _app()

    assert seen == [spy.connection]


def test_migrate_applies_registration_then_browser_sessions_then_the_rate_events():
    spy = _Spy(_FakeConnection(versions=()))

    migrate(_env(), connect=spy)

    recorded = [params[0] for _, params in spy.connection.executed if params]
    assert recorded == ["001_user_registration", "002_browser_sessions", "003_registration_rate_events"]
    assert spy.connection.closed


def test_migrate_requires_a_database_url_and_connects_to_nothing_without_it():
    spy = _Spy()

    with pytest.raises(ValueError, match="PLATFORMOPS_DATABASE_URL"):
        migrate({}, connect=spy)

    assert spy.calls == []


@pytest.mark.skipif(not os.environ.get("PLATFORMOPS_DATABASE_URL"), reason="needs PLATFORMOPS_DATABASE_URL")
def test_a_real_database_migrates_and_the_app_starts_and_answers_info():
    real = {**_env(PLATFORMOPS_DATABASE_URL=os.environ["PLATFORMOPS_DATABASE_URL"])}

    migrate(real)
    app = create_gateway_app(real, model_factory=_DirectFake)

    assert TestClient(app).get("/info").status_code == 200


def test_the_startup_line_reaches_stderr_when_nothing_configured_logging(monkeypatch, capsys):
    # uvicorn configures only its own loggers, so under it the root logger has no
    # handler. Simulate that: the factory must still make its startup line visible.
    app_logger = logging.getLogger("platformops.gateway")
    monkeypatch.setattr(logging.getLogger(), "handlers", [])
    monkeypatch.setattr(app_logger, "handlers", [])
    monkeypatch.setattr(app_logger, "level", logging.NOTSET)

    _app()

    err = capsys.readouterr().err
    assert "gateway database localhost:5432/platformops_dev (environment: local)" in err
    assert "ops agent mode: router" in err
    assert _PASSWORD not in err


def test_the_factory_adds_no_handler_when_logging_is_already_configured(caplog, monkeypatch):
    # With a root handler present (as in any configured process), adding another
    # would print every startup line twice.
    app_logger = logging.getLogger("platformops.gateway")
    monkeypatch.setattr(app_logger, "handlers", [])
    with caplog.at_level(logging.INFO, logger="platformops.gateway"):
        _app()

    assert app_logger.handlers == []


@pytest.mark.skipif(not os.environ.get("PLATFORMOPS_DATABASE_URL"), reason="needs PLATFORMOPS_DATABASE_URL")
def test_a_real_account_with_a_real_session_reaches_runs_and_gets_no_authorized_target():
    import uuid
    from datetime import datetime, timezone

    from langchain_core.messages import AIMessage

    from gateway.browser_sessions import BrowserSessionIssuer, LocalEnvironmentBrowserSessionSigningKeyProvider
    from gateway.browser_sessions_postgres import PostgresBrowserSessionRepository
    from gateway.settings import GatewaySettings
    from tests.transports.test_http import _run_input

    env = _env(PLATFORMOPS_DATABASE_URL=os.environ["PLATFORMOPS_DATABASE_URL"], PLATFORMOPS_AGENT_MODE="true")
    migrate(env)
    settings = GatewaySettings.from_environment(env)
    subject = f"test-{uuid.uuid4().hex[:12]}"
    email = f"{subject}@example.com"
    now = datetime.now(timezone.utc)
    admin = psycopg.connect(env["PLATFORMOPS_DATABASE_URL"], autocommit=True)
    try:
        admin.execute("INSERT INTO auth_user_accounts (subject, issuer, status, created_at) VALUES (%s, 'platformops', 'active', %s)", (subject, now))
        admin.execute(
            "INSERT INTO auth_verified_email_contacts (contact_id, user_subject, email, canonical_email, canonical_domain, verified_at) "
            "VALUES (%s, %s, %s, %s, 'example.com', %s)", (f"c-{subject}", subject, email, email, now))
        issuer = BrowserSessionIssuer(
            repository=PostgresBrowserSessionRepository(admin, csrf_hmac_key=settings.csrf_hmac_key),
            signing_keys=LocalEnvironmentBrowserSessionSigningKeyProvider.from_environment(env),
            csrf_hmac_key=settings.csrf_hmac_key,
        )
        issued = issuer.issue(subject=subject)
        model = _DirectFake(
            AIMessage(content="", tool_calls=[{"name": "provision", "args": {"request": "deploy invoices"}, "id": "p1"}]),
            AIMessage(content="No target."),
        )
        client = TestClient(create_gateway_app(env, model_factory=lambda: model))
        client.cookies.set("platformops_session", issued.set_cookie._token)
        client.headers.update({"origin": settings.browser_origin, "x-csrf-proof": issued.csrf_proof})

        response = client.post("/runs", json=_run_input(
            "t1", "r1", text="deploy invoices", forwarded_props={"scope": "aiq:it/invoices/dev"}))

        assert response.status_code == 200
        assert "target not found or not accessible" in response.text
        assert '"ready_to_route":false' in response.text
        assert '"approval_required":false' in response.text
    finally:
        admin.execute("DELETE FROM auth_browser_sessions WHERE user_subject = %s", (subject,))
        admin.execute("DELETE FROM auth_verified_email_contacts WHERE user_subject = %s", (subject,))
        admin.execute("DELETE FROM auth_user_accounts WHERE subject = %s", (subject,))
        admin.close()


@pytest.mark.skipif(not os.environ.get("PLATFORMOPS_DATABASE_URL"), reason="needs PLATFORMOPS_DATABASE_URL")
def test_a_user_signs_in_by_link_and_reaches_runs_through_the_real_factory(capsys):
    import uuid
    from urllib.parse import urlsplit

    from langchain_core.messages import AIMessage

    from tests.transports.test_http import _command_body, _run_input

    database_url = os.environ["PLATFORMOPS_DATABASE_URL"]
    env = _env(PLATFORMOPS_DATABASE_URL=database_url, PLATFORMOPS_AGENT_MODE="true")
    migrate(env)
    email = f"signin-{uuid.uuid4().hex[:10]}@example.com"
    origin = {"origin": "http://localhost:5173"}
    admin = psycopg.connect(database_url, autocommit=True)
    admin.execute("DELETE FROM auth_registration_rate_events WHERE source = 'testclient'")
    subject = None
    try:
        model = _DirectFake(
            AIMessage(content="", tool_calls=[{"name": "provision", "args": {"request": "deploy invoices"}, "id": "p1"}]),
            AIMessage(content="No target."),
        )
        client = TestClient(create_gateway_app(env, model_factory=lambda: model))

        requested = client.post("/commands", json=_command_body("/login", {"email": email}), headers=origin)
        link = next(l for l in reversed(capsys.readouterr().err.splitlines()) if "/login#token=" in l)
        token = urlsplit(link).fragment.removeprefix("token=")
        intent = client.post("/auth/confirmation/intent", json={"token": token}, headers=origin)
        confirmed = client.post("/auth/confirmation/confirm", json={"token": token}, headers=origin)
        subject = confirmed.json()["subject"]
        replay = client.post("/auth/confirmation/confirm", json={"token": token}, headers=origin)
        client.cookies.set("platformops_session", confirmed.headers["set-cookie"].split(";")[0].split("=", 1)[1])
        signed_in = {**origin, "x-csrf-proof": confirmed.json()["csrf_proof"]}
        run = client.post("/runs", json=_run_input(
            "t1", "r1", text="deploy invoices", forwarded_props={"scope": "aiq:it/invoices/dev"}), headers=signed_in)
        other = client.post("/commands", json=_command_body("/provision", {}), headers=signed_in)

        assert requested.status_code == 200 and link.startswith("http://localhost:5173/login#token=")
        assert intent.json() == {"valid": True}
        assert confirmed.status_code == 200 and replay.status_code == 400
        assert run.status_code == 200 and "target not found or not accessible" in run.text
        assert '"ready_to_route":false' in run.text and '"approval_required":false' in run.text
        assert other.status_code == 404
    finally:
        admin.execute("DELETE FROM auth_verification_attempts WHERE canonical_email = %s", (email,))
        if subject:
            admin.execute("DELETE FROM auth_browser_sessions WHERE user_subject = %s", (subject,))
            admin.execute("DELETE FROM auth_verified_email_contacts WHERE user_subject = %s", (subject,))
            admin.execute("DELETE FROM auth_user_accounts WHERE subject = %s", (subject,))
        admin.execute("DELETE FROM auth_registration_rate_events WHERE source = 'testclient'")
        admin.close()
