"""PostgresBrowserRuntimeActorStore (compose-browser-gateway-app task 2.1).

It reads existing account and contact rows and returns an actor with EMPTY
grants: a browser session identifies a principal only, and grants stay empty
until provider discovery exists, so provisioning keeps failing closed. It adds
no table and no write path. The fake-connection tests always run; the database
tests skip without PLATFORMOPS_DATABASE_URL.
"""
import os
import uuid
from datetime import datetime, timezone

import psycopg
import pytest

from gateway.auth.postgres import apply_user_registration_migrations
from gateway.browser_runtime_actor import (
    BrowserRuntimeActorResolutionError,
    StoredBrowserRuntimeActorResolver,
)
from gateway.browser_runtime_actor_postgres import PostgresBrowserRuntimeActorStore
from gateway.command_router import ValidatedPrincipal

DATABASE_URL = os.environ.get("PLATFORMOPS_DATABASE_URL")
needs_database = pytest.mark.skipif(not DATABASE_URL, reason="PLATFORMOPS_DATABASE_URL is not configured")


class _Result:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _FakeConnection:
    def __init__(self, row=None):
        self.row = row
        self.calls = []
        self.row_factory = None

    def execute(self, sql, params=None):
        self.calls.append((" ".join(str(sql).split()), params))
        return _Result(self.row)


def test_it_reads_one_row_and_never_writes_or_selects_grants():
    connection = _FakeConnection({"subject": "u-1", "email": "alice@example.com"})

    PostgresBrowserRuntimeActorStore(connection).get_active_actor(issuer="platformops", subject="u-1")

    (sql, params), = connection.calls
    assert sql.lstrip().upper().startswith("SELECT")
    assert params == ("u-1", "platformops")
    assert "status = 'active'" in sql and "issuer = %s" in sql
    assert not any(word in sql.upper() for word in ("INSERT", "UPDATE", "DELETE", "GRANT"))


def test_the_actor_has_the_account_subject_the_contact_email_and_no_grants():
    store = PostgresBrowserRuntimeActorStore(_FakeConnection({"subject": "u-1", "email": "alice@example.com"}))

    actor = store.get_active_actor(issuer="platformops", subject="u-1")

    assert (actor.user_id, actor.email) == ("u-1", "alice@example.com")
    assert actor.execution_grants == [] and actor.approval_grants == []
    assert actor.resolved_at.tzinfo is not None


def test_no_row_means_no_actor_and_the_resolver_refuses():
    store = PostgresBrowserRuntimeActorStore(_FakeConnection(None))

    assert store.get_active_actor(issuer="platformops", subject="nobody") is None
    with pytest.raises(BrowserRuntimeActorResolutionError):
        StoredBrowserRuntimeActorResolver(store).resolve(
            principal=ValidatedPrincipal(issuer="platformops", subject="nobody")
        )


@pytest.fixture
def connection():
    conn = psycopg.connect(DATABASE_URL)
    apply_user_registration_migrations(conn)
    conn.commit()
    created = []
    conn.created = created
    try:
        yield conn
    finally:
        conn.rollback()
        for subject in created:
            conn.execute("DELETE FROM auth_verified_email_contacts WHERE user_subject = %s", (subject,))
            conn.execute("DELETE FROM auth_user_accounts WHERE subject = %s", (subject,))
        conn.commit()
        conn.close()


def _account(conn, *, issuer="platformops", status="active", email_prefix="actor"):
    subject = f"test-{uuid.uuid4().hex[:12]}"
    email = f"{email_prefix}-{subject}@example.com"
    now = datetime.now(timezone.utc)
    conn.execute(
        "INSERT INTO auth_user_accounts (subject, issuer, status, created_at) VALUES (%s, %s, %s, %s)",
        (subject, issuer, status, now),
    )
    conn.execute(
        "INSERT INTO auth_verified_email_contacts "
        "(contact_id, user_subject, email, canonical_email, canonical_domain, verified_at) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (f"c-{subject}", subject, email, email.lower(), "example.com", now),
    )
    conn.commit()
    conn.created.append(subject)
    return subject, email


@needs_database
def test_an_active_platformops_account_resolves_with_empty_grants(connection):
    subject, email = _account(connection)

    actor = PostgresBrowserRuntimeActorStore(connection).get_active_actor(issuer="platformops", subject=subject)

    assert (actor.user_id, actor.email) == (subject, email)
    assert actor.execution_grants == [] and actor.approval_grants == []


@needs_database
def test_an_inactive_account_resolves_to_none(connection):
    subject, _ = _account(connection, status="suspended")

    assert PostgresBrowserRuntimeActorStore(connection).get_active_actor(issuer="platformops", subject=subject) is None


@needs_database
def test_an_account_from_another_issuer_resolves_to_none(connection):
    subject, _ = _account(connection, issuer="someone-else")

    assert PostgresBrowserRuntimeActorStore(connection).get_active_actor(issuer="platformops", subject=subject) is None
    assert PostgresBrowserRuntimeActorStore(connection).get_active_actor(issuer="someone-else", subject=subject) is not None


@needs_database
def test_an_unknown_subject_resolves_to_none(connection):
    assert PostgresBrowserRuntimeActorStore(connection).get_active_actor(
        issuer="platformops", subject="no-such-subject"
    ) is None


@needs_database
def test_an_account_without_a_verified_contact_resolves_to_none(connection):
    subject = f"test-{uuid.uuid4().hex[:12]}"
    connection.execute(
        "INSERT INTO auth_user_accounts (subject, issuer, status, created_at) VALUES (%s, 'platformops', 'active', now())",
        (subject,),
    )
    connection.commit()
    connection.created.append(subject)

    assert PostgresBrowserRuntimeActorStore(connection).get_active_actor(issuer="platformops", subject=subject) is None


@needs_database
def test_with_two_contacts_the_earliest_verified_one_is_shown(connection):
    subject, first_email = _account(connection)
    connection.execute(
        "INSERT INTO auth_verified_email_contacts "
        "(contact_id, user_subject, email, canonical_email, canonical_domain, verified_at) "
        "VALUES (%s, %s, %s, %s, 'example.com', now() + interval '1 hour')",
        (f"c2-{subject}", subject, f"later-{subject}@example.com", f"later-{subject}@example.com"),
    )
    connection.commit()

    actor = PostgresBrowserRuntimeActorStore(connection).get_active_actor(issuer="platformops", subject=subject)

    assert actor.email == first_email
