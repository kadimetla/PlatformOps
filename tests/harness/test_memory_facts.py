"""Typed user facts with history (build-ops-agent-context task 3.1).

One set of tests runs against the in-memory fake and the PostgreSQL adapter. A
fact belongs to one person in one organization, whatever the thread. Changing a
value adds a version and keeps the old one with who and when. The PostgreSQL
runs need PLATFORMOPS_DATABASE_URL and an isolated development database.
"""
import os
import threading
from datetime import datetime, timezone

import pytest

from gateway.auth.schemas import Actor
from harness.memory.facts import TOPICS
from harness.memory.scope import MemoryScope, UserScope
from harness.memory.store import InMemoryMemoryStore

DATABASE_URL = os.environ.get("PLATFORMOPS_DATABASE_URL")
_NEEDS_DATABASE = [
    pytest.mark.integration,
    pytest.mark.skipif(not DATABASE_URL, reason="PLATFORMOPS_DATABASE_URL is not configured"),
]


@pytest.fixture(params=["memory", pytest.param("postgres", marks=_NEEDS_DATABASE)])
def store(request):
    if request.param == "memory":
        yield InMemoryMemoryStore()
        return
    from harness.memory.postgres import PostgresMemoryStore, apply_memory_migrations
    from tests.harness._memory_pg import isolated_schema

    with isolated_schema(DATABASE_URL) as connect:
        connection = connect()
        try:
            apply_memory_migrations(connection)
            yield PostgresMemoryStore(connection)
        finally:
            connection.close()


PRIYA = UserScope(org_id="org-a", user_id="usr_priya")


def _put(store, scope=PRIYA, value="us-east-1", **changes):
    fields = {
        "kind": "preference",
        "subject": "default region",
        "value": value,
        "source": "user_stated",
        "tags": ("region",),
    } | changes
    return store.put_fact(scope, **fields)


def _history(store, scope=PRIYA):
    return store.fact_history(scope, "preference", "default region")


def test_the_topics_are_the_allowed_resource_types_and_the_general_ones():
    assert TOPICS == {
        "AWS::S3::Bucket",
        "AWS::CloudFront::Distribution",
        "naming",
        "region",
        "tagging",
    }


def test_the_user_scope_takes_the_user_from_the_actor():
    actor = Actor(
        user_id="usr_priya", email="priya@example.com", resolved_at=datetime.now(timezone.utc)
    )

    assert UserScope.for_actor(actor, "org-a") == PRIYA


@pytest.mark.parametrize(("org", "user"), [("", "u"), ("  ", "u"), ("o", ""), ("o", None)])
def test_a_user_scope_with_a_blank_key_does_not_exist(org, user):
    with pytest.raises(ValueError):
        UserScope(org_id=org, user_id=user)


def test_a_fact_comes_back_as_it_was_written(store):
    written = _put(store, tags=("region", "AWS::S3::Bucket", "region"))

    assert store.current_facts(PRIYA) == [written]
    assert (written.kind, written.subject, written.value, written.source) == (
        "preference",
        "default region",
        "us-east-1",
        "user_stated",
    )
    assert written.tags == ("AWS::S3::Bucket", "region")
    assert written.version == 1 and written.changed_by == "usr_priya"
    assert isinstance(written.changed_at, datetime) and written.changed_at.tzinfo


def test_a_changed_value_is_current_and_the_old_one_stays_with_who_and_when(store):
    first = _put(store, value="us-east-1")
    second = _put(store, value="eu-west-1")

    assert store.current_facts(PRIYA) == [second]
    assert _history(store) == [first, second]
    assert [fact.version for fact in _history(store)] == [1, 2]
    assert first.value == "us-east-1" and first.changed_by == "usr_priya" and first.changed_at


def test_current_facts_are_one_per_kind_and_subject(store):
    _put(store, subject="default region")
    _put(store, subject="bucket prefix", value="acme-", tags=("naming",))
    _put(store, kind="convention", subject="default region", value="us-west-2")

    assert [(f.kind, f.subject) for f in store.current_facts(PRIYA)] == [
        ("convention", "default region"),
        ("preference", "bucket prefix"),
        ("preference", "default region"),
    ]
    assert all(f.version == 1 for f in store.current_facts(PRIYA))


@pytest.mark.parametrize(
    "other",
    [UserScope("org-a", "usr_tom"), UserScope("org-b", "usr_priya")],
    ids=["user", "org"],
)
def test_another_persons_or_organizations_facts_are_never_returned(store, other):
    _put(store)

    assert store.current_facts(other) == []
    assert _history(store, other) == []
    assert _put(store, other).version == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"tags": ()},
        {"tags": []},
        {"tags": "region"},
        {"tags": ("databases",)},
        {"tags": ("region", "databases")},
        {"tags": (None,)},
        {"kind": "secret"},
        {"source": "model"},
        {"source": "admin"},
        {"subject": " "},
        {"subject": "a\x00b"},
        {"value": ""},
        {"value": None},
        {"value": "a\x00b"},
    ],
)
def test_a_fact_that_is_not_well_formed_is_refused_and_nothing_is_stored(store, changes):
    with pytest.raises(ValueError):
        _put(store, **changes)

    assert store.current_facts(PRIYA) == []


@pytest.mark.parametrize(
    "not_a_scope", [None, "usr_priya", MemoryScope("org-a", "usr_priya", "t1")]
)
def test_a_read_or_write_without_a_user_scope_is_refused(store, not_a_scope):
    with pytest.raises(ValueError):
        _put(store, not_a_scope)
    with pytest.raises(ValueError):
        store.current_facts(not_a_scope)
    with pytest.raises(ValueError):
        _history(store, not_a_scope)


@pytest.mark.parametrize("_run", [pytest.param("postgres", marks=_NEEDS_DATABASE)])
def test_concurrent_changes_to_one_fact_each_get_their_own_version(_run):
    from harness.memory.postgres import PostgresMemoryStore, apply_memory_migrations
    from tests.harness._memory_pg import isolated_schema

    errors = []
    with isolated_schema(DATABASE_URL) as connect:
        with connect() as setup:
            apply_memory_migrations(setup)

        def write(worker):
            with connect() as own:
                try:
                    for index in range(5):
                        _put(PostgresMemoryStore(own), value=f"w{worker}-{index}")
                except Exception as error:  # surfaced below
                    errors.append(error)

        threads = [threading.Thread(target=write, args=(worker,)) for worker in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        with connect() as check:
            versions = [fact.version for fact in _history(PostgresMemoryStore(check))]

    assert errors == []
    assert versions == list(range(1, 41))
