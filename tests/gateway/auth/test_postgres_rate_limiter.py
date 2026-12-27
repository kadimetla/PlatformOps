"""PostgresRegistrationRateLimiter (compose-browser-gateway-app task 3c.1).

A shared limiter: limits survive a restart and hold across instances, the check
and the insert are atomic under concurrent requests, the address is stored only
as a keyed digest, and old events are purged. Fake-connection tests always run;
database tests skip without PLATFORMOPS_DATABASE_URL.
"""
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from gateway.auth.rate_limit_postgres import (
    PostgresRegistrationRateLimiter,
    apply_registration_rate_migrations,
)

DATABASE_URL = os.environ.get("PLATFORMOPS_DATABASE_URL")
needs_database = pytest.mark.skipif(not DATABASE_URL, reason="PLATFORMOPS_DATABASE_URL is not configured")
KEY = b"test-rate-key-0123456789abcdef0123"
NOW = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)


class _Result:
    def __init__(self, row=None):
        self._row = row

    def fetchone(self):
        return self._row


class _Transaction:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeConnection:
    def __init__(self, counts=(0, 0)):
        self.calls = []
        self.counts = list(counts)
        self.row_factory = None

    def transaction(self):
        return _Transaction()

    def execute(self, sql, params=None):
        sql = " ".join(str(sql).split())
        self.calls.append((sql, params))
        if sql.upper().startswith("SELECT COUNT"):
            return _Result({"n": self.counts.pop(0)})
        return _Result()


def test_it_locks_then_purges_then_counts_then_inserts_in_that_order():
    connection = _FakeConnection()

    assert PostgresRegistrationRateLimiter(connection, hmac_key=KEY).allow(
        canonical_email="alice@example.com", source="203.0.113.7", now=NOW) is True

    kinds = [sql.split(" ")[0].upper() + (" LOCK" if "advisory" in sql else "") for sql, _ in connection.calls]
    assert kinds == ["SELECT LOCK", "SELECT LOCK", "DELETE", "SELECT", "SELECT", "INSERT"]


def test_the_address_is_never_stored_or_sent_in_the_clear():
    connection = _FakeConnection()

    PostgresRegistrationRateLimiter(connection, hmac_key=KEY).allow(
        canonical_email="alice@example.com", source="203.0.113.7", now=NOW)

    everything = repr(connection.calls)
    assert "alice" not in everything and "example.com" not in everything


def test_the_stored_digest_depends_on_the_key():
    def stored_digest(key):
        connection = _FakeConnection()
        PostgresRegistrationRateLimiter(connection, hmac_key=key).allow(
            canonical_email="alice@example.com", source=None, now=NOW)
        return connection.calls[-1][1][0]

    assert stored_digest(KEY) != stored_digest(b"another-key-0123456789abcdef01234")


def test_a_denied_request_records_nothing():
    connection = _FakeConnection(counts=(3, 0))

    allowed = PostgresRegistrationRateLimiter(connection, hmac_key=KEY).allow(
        canonical_email="alice@example.com", source="203.0.113.7", now=NOW)

    assert allowed is False
    assert not any(sql.upper().startswith("INSERT") for sql, _ in connection.calls)


def test_without_a_source_only_the_email_is_counted_and_locked():
    connection = _FakeConnection()

    PostgresRegistrationRateLimiter(connection, hmac_key=KEY).allow(
        canonical_email="alice@example.com", source=None, now=NOW)

    assert sum("advisory" in sql for sql, _ in connection.calls) == 1
    assert sum(sql.upper().startswith("SELECT COUNT") for sql, _ in connection.calls) == 1


def test_an_empty_key_is_refused():
    with pytest.raises(ValueError):
        PostgresRegistrationRateLimiter(_FakeConnection(), hmac_key=b"")


@pytest.fixture
def connect():
    opened = []

    def make():
        conn = psycopg.connect(DATABASE_URL, autocommit=True)
        opened.append(conn)
        return conn

    boot = make()
    apply_registration_rate_migrations(boot)
    yield make
    cleanup = psycopg.connect(DATABASE_URL, autocommit=True)
    cleanup.execute("DELETE FROM auth_registration_rate_events WHERE source LIKE 'test-%'")
    cleanup.close()
    for conn in opened:
        conn.close()


def _email():
    return f"user-{uuid.uuid4().hex[:10]}@example.com"


def _source():
    return f"test-{uuid.uuid4().hex[:10]}"


@needs_database
def test_the_per_email_limit_holds_and_a_different_email_is_unaffected(connect):
    limiter = PostgresRegistrationRateLimiter(connect(), hmac_key=KEY, max_per_email=3)
    email = _email()

    results = [limiter.allow(canonical_email=email, source=_source(), now=NOW) for _ in range(5)]

    assert results == [True, True, True, False, False]
    assert limiter.allow(canonical_email=_email(), source=_source(), now=NOW) is True


@needs_database
def test_the_per_source_limit_holds_across_different_emails(connect):
    limiter = PostgresRegistrationRateLimiter(connect(), hmac_key=KEY, max_per_source=4)
    source = _source()

    results = [limiter.allow(canonical_email=_email(), source=source, now=NOW) for _ in range(6)]

    assert results == [True] * 4 + [False] * 2


@needs_database
def test_limits_hold_across_two_instances_and_a_simulated_restart(connect):
    email, source = _email(), _source()
    first = PostgresRegistrationRateLimiter(connect(), hmac_key=KEY, max_per_email=3)
    assert [first.allow(canonical_email=email, source=source, now=NOW) for _ in range(2)] == [True, True]

    second = PostgresRegistrationRateLimiter(connect(), hmac_key=KEY, max_per_email=3)
    assert second.allow(canonical_email=email, source=source, now=NOW) is True
    assert first.allow(canonical_email=email, source=source, now=NOW) is False
    restarted = PostgresRegistrationRateLimiter(connect(), hmac_key=KEY, max_per_email=3)
    assert restarted.allow(canonical_email=email, source=source, now=NOW) is False


@needs_database
def test_concurrent_requests_cannot_exceed_the_limit(connect):
    email = _email()
    results, barrier = [], threading.Barrier(12)

    def attempt():
        limiter = PostgresRegistrationRateLimiter(connect(), hmac_key=KEY, max_per_email=3)
        barrier.wait()
        results.append(limiter.allow(canonical_email=email, source=_source(), now=NOW))

    threads = [threading.Thread(target=attempt) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]

    assert len(results) == 12 and results.count(True) == 3


@needs_database
def test_the_limit_clears_when_the_window_has_passed(connect):
    limiter = PostgresRegistrationRateLimiter(connect(), hmac_key=KEY, max_per_email=1, window_seconds=900)
    email, source = _email(), _source()
    assert limiter.allow(canonical_email=email, source=source, now=NOW) is True
    assert limiter.allow(canonical_email=email, source=source, now=NOW + timedelta(seconds=899)) is False

    assert limiter.allow(canonical_email=email, source=source, now=NOW + timedelta(seconds=901)) is True


@needs_database
def test_expired_events_are_purged_and_the_email_is_stored_only_as_a_digest(connect):
    conn = connect()
    limiter = PostgresRegistrationRateLimiter(conn, hmac_key=KEY, window_seconds=900)
    email, source, other = _email(), _source(), _source()
    limiter.allow(canonical_email=email, source=source, now=NOW)

    limiter.allow(canonical_email=_email(), source=other, now=NOW + timedelta(hours=2))

    inspector = connect()  # the limiter sets dict_row on its own connection
    rows = inspector.execute("SELECT email_digest, source FROM auth_registration_rate_events WHERE source = ANY(%s)",
                             ([source, other],)).fetchall()
    assert [r[1] for r in rows] == [other]
    assert all(email not in str(r) and len(r[0]) == 64 for r in rows)
