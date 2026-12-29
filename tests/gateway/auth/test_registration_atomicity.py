"""Sign-in is atomic (Codex review, 2026-12-28).

1. Concurrent requests for one email must leave exactly ONE active verification
   link. The active-attempt index is not unique, so `save_new_attempt` serializes
   per email with a transaction-scoped advisory lock.
2. Consuming a link, creating the account and persisting the browser session are
   one transaction. If any later step fails, the link is NOT spent and no account
   is left behind, so the user can retry the same link.

Fake-connection and recorder tests always run; database tests skip without
PLATFORMOPS_DATABASE_URL.
"""
import os
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from gateway.auth.postgres import PostgresUserRegistrationRepository, apply_user_registration_migrations
from gateway.auth.registration import (
    InMemoryUserRegistrationStore,
    InMemoryVerificationAttemptStore,
    RegistrationService,
    VerificationAttempt,
    digest_verification_token,
)
from gateway.browser_sessions import (
    BrowserSessionIssuer,
    BrowserSessionSigningKey,
    InMemoryBrowserSessionRepository,
    StaticBrowserSessionSigningKeyProvider,
)
from gateway.login_confirmation_handler import LoginConfirmationHandler

DATABASE_URL = os.environ.get("PLATFORMOPS_DATABASE_URL")
needs_database = pytest.mark.skipif(not DATABASE_URL, reason="PLATFORMOPS_DATABASE_URL is not configured")
NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


def _attempt(email, secret):
    return VerificationAttempt(
        canonical_email=email, token_digest=digest_verification_token(secret, hmac_key=b"k"),
        created_at=NOW, expires_at=NOW + timedelta(minutes=15))


# ---- finding 1: one active link per email -------------------------------------

class _Transaction:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeConnection:
    def __init__(self):
        self.calls = []
        self.row_factory = None

    def transaction(self):
        return _Transaction()

    def execute(self, sql, params=None):
        self.calls.append((" ".join(str(sql).split()), params))
        return self


def test_saving_an_attempt_locks_on_the_email_before_touching_any_row():
    connection = _FakeConnection()

    PostgresUserRegistrationRepository(connection).save_new_attempt(_attempt("alice@example.com", "t"), now=NOW)

    kinds = [("LOCK" if "advisory" in sql else sql.split(" ")[0].upper()) for sql, _ in connection.calls]
    assert kinds == ["LOCK", "UPDATE", "INSERT"]
    assert connection.calls[0][1] == ("verification-attempt:alice@example.com",)


@pytest.fixture
def database():
    boot = psycopg.connect(DATABASE_URL, autocommit=True)
    apply_user_registration_migrations(boot)
    yield boot
    boot.close()


@needs_database
def test_concurrent_requests_for_one_email_leave_exactly_one_active_link(database):
    for _ in range(4):
        email, n = f"race-{uuid.uuid4().hex[:8]}@example.com", 12
        barrier = threading.Barrier(n)

        def request(i):
            connection = psycopg.connect(DATABASE_URL, autocommit=True)
            repository = PostgresUserRegistrationRepository(connection)
            barrier.wait()
            repository.save_new_attempt(_attempt(email, f"t{i}"), now=NOW)
            connection.close()

        threads = [threading.Thread(target=request, args=(i,)) for i in range(n)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        try:
            active = database.execute(
                "SELECT count(*) FROM auth_verification_attempts "
                "WHERE canonical_email = %s AND consumed_at IS NULL AND invalidated_at IS NULL", (email,)).fetchone()[0]
            assert active == 1
        finally:
            database.execute("DELETE FROM auth_verification_attempts WHERE canonical_email = %s", (email,))


# ---- finding 2: consume + account + session are one transaction ---------------

class _RecordingTransaction:
    def __init__(self):
        self.events = []

    @contextmanager
    def __call__(self):
        self.events.append("begin")
        try:
            yield
        except BaseException as error:
            self.events.append(f"rollback:{type(error).__name__}")
            raise
        self.events.append("commit")


class _Delivery:
    token = None

    def send_verification(self, *, email, token):
        self.token = token


class _Recording(InMemoryVerificationAttemptStore):
    def __init__(self, events):
        super().__init__()
        self._events = events

    def consume_email_by_digest(self, digest, *, now):
        self._events.append("consume")
        return super().consume_email_by_digest(digest, now=now)


def _issuer(events=None, fail=False):
    inner = BrowserSessionIssuer(
        repository=InMemoryBrowserSessionRepository(csrf_hmac_key=b"c"),
        signing_keys=StaticBrowserSessionSigningKeyProvider(
            BrowserSessionSigningKey(key_id="k", secret=b"test-signing-key-that-is-at-least-32-bytes")),
        csrf_hmac_key=b"c")

    class Issuer:
        def issue(self, *, subject):
            if events is not None:
                events.append("issue")
            if fail:
                raise RuntimeError("session store unavailable")
            return inner.issue(subject=subject)

    return Issuer()


def _handler(*, fail=False, transaction=None):
    events = transaction.events if transaction is not None else []
    delivery = _Delivery()
    service = RegistrationService(attempts=_Recording(events), users=InMemoryUserRegistrationStore(),
                                  delivery=delivery, token_hmac_key=b"k")
    service.request_registration("alice@example.com")
    handler = LoginConfirmationHandler(service, browser_sessions=_issuer(events, fail), transaction=transaction)
    return handler, delivery.token, events


def test_consume_and_session_issue_happen_inside_one_transaction():
    transaction = _RecordingTransaction()
    handler, token, events = _handler(transaction=transaction)

    assert handler.confirm(token) is not None

    assert events == ["begin", "consume", "issue", "commit"]


def test_a_failure_after_consuming_rolls_the_transaction_back_and_propagates():
    transaction = _RecordingTransaction()
    handler, token, events = _handler(fail=True, transaction=transaction)

    with pytest.raises(RuntimeError, match="session store unavailable"):
        handler.confirm(token)

    assert events == ["begin", "consume", "issue", "rollback:RuntimeError"]


def test_an_invalid_link_changes_nothing_and_still_returns_none():
    transaction = _RecordingTransaction()
    handler, _, _ = _handler(transaction=transaction)

    assert handler.confirm("no-such-token") is None
    assert transaction.events[-1] == "commit"


def _database_handler(*, fail=False):
    connection = psycopg.connect(DATABASE_URL, autocommit=True)
    repository = PostgresUserRegistrationRepository(connection)
    delivery = _Delivery()
    service = RegistrationService(attempts=repository, users=repository, delivery=delivery, token_hmac_key=b"k")
    return (LoginConfirmationHandler(service, browser_sessions=_issuer(fail=fail), transaction=connection.transaction),
            service, delivery, connection)


@needs_database
def test_a_failed_session_step_leaves_the_link_usable_and_no_account_behind(database):
    email = f"atomic-{uuid.uuid4().hex[:8]}@example.com"
    handler, service, delivery, connection = _database_handler(fail=True)
    try:
        service.request_registration(email)
        with pytest.raises(RuntimeError):
            handler.confirm(delivery.token)

        assert handler.inspect_intent(delivery.token).valid is True
        assert database.execute("SELECT count(*) FROM auth_verified_email_contacts WHERE canonical_email = %s",
                                (email,)).fetchone()[0] == 0
        working = LoginConfirmationHandler(service, browser_sessions=_issuer(), transaction=connection.transaction)
        assert working.confirm(delivery.token) is not None
    finally:
        subjects = [r[0] for r in database.execute(
            "SELECT user_subject FROM auth_verified_email_contacts WHERE canonical_email = %s", (email,)).fetchall()]
        database.execute("DELETE FROM auth_verification_attempts WHERE canonical_email = %s", (email,))
        database.execute("DELETE FROM auth_verified_email_contacts WHERE canonical_email = %s", (email,))
        for subject in subjects:
            database.execute("DELETE FROM auth_user_accounts WHERE subject = %s", (subject,))
        connection.close()


@needs_database
def test_two_simultaneous_confirmations_of_one_link_still_succeed_exactly_once(database):
    email = f"once-{uuid.uuid4().hex[:8]}@example.com"
    handler, service, delivery, connection = _database_handler()
    service.request_registration(email)
    token, outcomes, barrier = delivery.token, [], threading.Barrier(2)

    def confirm():
        racer, racer_service, _, racer_connection = _database_handler()
        barrier.wait()
        try:
            outcomes.append(racer.confirm(token) is not None)
        finally:
            racer_connection.close()

    threads = [threading.Thread(target=confirm) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    try:
        assert sorted(outcomes) == [False, True]
    finally:
        subjects = [r[0] for r in database.execute(
            "SELECT user_subject FROM auth_verified_email_contacts WHERE canonical_email = %s", (email,)).fetchall()]
        database.execute("DELETE FROM auth_verification_attempts WHERE canonical_email = %s", (email,))
        database.execute("DELETE FROM auth_verified_email_contacts WHERE canonical_email = %s", (email,))
        for subject in subjects:
            database.execute("DELETE FROM auth_user_accounts WHERE subject = %s", (subject,))
        connection.close()
