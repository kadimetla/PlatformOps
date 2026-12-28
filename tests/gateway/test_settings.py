"""Frozen gateway settings parsed from the environment (first-slice task 3.1,
compose-browser-gateway-app task 1.1). Missing or malformed values stop startup,
and no message or repr ever carries the database password or a key."""
import base64
import dataclasses

import pytest

from gateway.settings import GatewaySettings

_PASSWORD = "s3cr3t-db-pass"
_KEY = base64.urlsafe_b64encode(b"k" * 32).decode()
_REGISTRATION = base64.urlsafe_b64encode(b"r" * 32).decode()


def _env(**overrides):
    env = {
        "PLATFORMOPS_DATABASE_URL": f"postgresql://platformops:{_PASSWORD}@localhost:5432/platformops_dev",
        "PLATFORMOPS_BROWSER_ORIGIN": "http://localhost:5173",
        "PLATFORMOPS_CSRF_HMAC_KEY": _KEY,
        "PLATFORMOPS_REGISTRATION_HMAC_KEY": _REGISTRATION,
    }
    env.update(overrides)
    return {k: v for k, v in env.items() if v is not None}


def test_a_complete_local_environment_parses_with_safe_defaults():
    settings = GatewaySettings.from_environment(_env())

    assert settings.environment == "local"
    assert settings.browser_origin == "http://localhost:5173"
    assert settings.agent_mode is False
    assert settings.csrf_hmac_key == b"k" * 32


def test_the_settings_are_frozen():
    settings = GatewaySettings.from_environment(_env())

    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.agent_mode = True


def test_the_database_label_names_host_port_and_name_but_never_the_password_or_user():
    settings = GatewaySettings.from_environment(_env())

    assert settings.database_label == "localhost:5432/platformops_dev"
    assert _PASSWORD not in settings.database_label and "platformops:" not in settings.database_label


def test_repr_hides_the_database_url_and_the_key():
    text = repr(GatewaySettings.from_environment(_env()))

    assert _PASSWORD not in text and _KEY not in text and "kkkk" not in text


@pytest.mark.parametrize("name", [
    "PLATFORMOPS_DATABASE_URL", "PLATFORMOPS_BROWSER_ORIGIN", "PLATFORMOPS_CSRF_HMAC_KEY",
])
def test_a_missing_required_setting_stops_startup_and_names_it(name):
    with pytest.raises(ValueError, match=name):
        GatewaySettings.from_environment(_env(**{name: None}))


@pytest.mark.parametrize("url", [
    "mysql://u:p@localhost/db",       # not PostgreSQL
    "sqlite:///local.db",             # SQLite is not a supported topology
    "postgresql://u:p@/db",           # no host
    "postgresql://u:p@localhost",     # no database name
    "postgresql://u:p@localhost/",    # empty database name
    "not a url",
])
def test_a_malformed_or_non_postgres_database_url_is_refused_without_echoing_it(url):
    with pytest.raises(ValueError) as error:
        GatewaySettings.from_environment(_env(PLATFORMOPS_DATABASE_URL=url))

    assert "PLATFORMOPS_DATABASE_URL" in str(error.value) and url not in str(error.value)


@pytest.mark.parametrize("origin", [
    "https://platformops.example/",          # trailing slash
    "https://platformops.example/app",       # a path
    "https://platformops.example?x=1",       # a query
    "https://u:p@platformops.example",       # userinfo
    "ftp://platformops.example",             # not http(s)
    "platformops.example",                   # no scheme
    "http://platformops.example",            # plain http off localhost
])
def test_the_browser_origin_must_be_an_exact_origin_and_https_off_localhost(origin):
    with pytest.raises(ValueError, match="PLATFORMOPS_BROWSER_ORIGIN"):
        GatewaySettings.from_environment(_env(PLATFORMOPS_BROWSER_ORIGIN=origin))


def test_https_origins_and_local_http_origins_are_accepted():
    for origin in ("https://platformops.example", "https://platformops.example:8443",
                   "http://localhost:5173", "http://127.0.0.1:5173"):
        assert GatewaySettings.from_environment(_env(PLATFORMOPS_BROWSER_ORIGIN=origin)).browser_origin == origin


def test_plain_http_localhost_is_refused_in_production():
    with pytest.raises(ValueError, match="PLATFORMOPS_BROWSER_ORIGIN"):
        GatewaySettings.from_environment(
            _env(PLATFORMOPS_ENVIRONMENT="production", PLATFORMOPS_BROWSER_ORIGIN="http://localhost:5173")
        )


@pytest.mark.parametrize("key", ["", "not base64 !!", base64.urlsafe_b64encode(b"short").decode()])
def test_a_missing_malformed_or_short_csrf_key_is_refused_without_echoing_it(key):
    with pytest.raises(ValueError) as error:
        GatewaySettings.from_environment(_env(PLATFORMOPS_CSRF_HMAC_KEY=key))

    assert "PLATFORMOPS_CSRF_HMAC_KEY" in str(error.value)
    assert not key or key not in str(error.value)


def test_environment_and_agent_mode_accept_only_known_values():
    assert GatewaySettings.from_environment(_env(PLATFORMOPS_AGENT_MODE="true")).agent_mode is True
    assert GatewaySettings.from_environment(_env(PLATFORMOPS_AGENT_MODE="FALSE")).agent_mode is False
    with pytest.raises(ValueError, match="PLATFORMOPS_AGENT_MODE"):
        GatewaySettings.from_environment(_env(PLATFORMOPS_AGENT_MODE="yes"))
    with pytest.raises(ValueError, match="PLATFORMOPS_ENVIRONMENT"):
        GatewaySettings.from_environment(_env(PLATFORMOPS_ENVIRONMENT="staging"))


def test_importing_the_module_reads_no_environment_and_opens_nothing():
    import importlib, gateway.settings as module

    importlib.reload(module)  # would raise if import parsed the environment or connected


def test_trusted_proxies_default_to_none_and_are_parsed_when_set():
    assert GatewaySettings.from_environment(_env()).trusted_proxy_cidrs == ()

    settings = GatewaySettings.from_environment(_env(PLATFORMOPS_TRUSTED_PROXY_CIDRS="10.0.0.0/8"))

    assert [str(n) for n in settings.trusted_proxy_cidrs] == ["10.0.0.0/8"]


def test_a_malformed_trusted_proxy_setting_stops_startup():
    with pytest.raises(ValueError, match="PLATFORMOPS_TRUSTED_PROXY_CIDRS"):
        GatewaySettings.from_environment(_env(PLATFORMOPS_TRUSTED_PROXY_CIDRS="10.0.0.5/8"))


def test_the_registration_key_is_required_sized_and_never_shown():
    with pytest.raises(ValueError, match="PLATFORMOPS_REGISTRATION_HMAC_KEY"):
        GatewaySettings.from_environment(_env(PLATFORMOPS_REGISTRATION_HMAC_KEY=None))
    with pytest.raises(ValueError, match="PLATFORMOPS_REGISTRATION_HMAC_KEY"):
        GatewaySettings.from_environment(_env(PLATFORMOPS_REGISTRATION_HMAC_KEY="c2hvcnQ"))

    settings = GatewaySettings.from_environment(_env())

    assert settings.registration_hmac_key == b"r" * 32
    assert settings.registration_hmac_key != settings.csrf_hmac_key
    assert _REGISTRATION not in repr(settings) and _KEY not in repr(settings)


def test_the_delivery_adapter_defaults_to_console_and_an_unknown_one_stops_startup():
    assert GatewaySettings.from_environment(_env()).verification_delivery == "console"

    with pytest.raises(ValueError, match="PLATFORMOPS_VERIFICATION_DELIVERY"):
        GatewaySettings.from_environment(_env(PLATFORMOPS_VERIFICATION_DELIVERY="carrier-pigeon"))
