"""PostgreSQL specifics of the memory store (build-ops-agent-context task 1.3, turns).

What the shared contract cannot show: the migration is recorded and repeatable,
the database itself refuses a bad role or a blank key, order does not depend on
the wall clock (this machine's clock jumps), separate connections see committed
turns, and concurrent writers do not lose or merge turns. Needs
PLATFORMOPS_DATABASE_URL and an isolated development database. Each test runs in
its own throwaway schema, so the migration file is applied fresh every time and
nothing is left behind.
"""
import os
import threading

import psycopg
import pytest

from harness.memory.postgres import (
    PostgresMemoryStore,
    apply_memory_migrations,
    require_memory_migrated,
)
from harness.memory.scope import MemoryScope
from tests.harness._memory_pg import isolated_schema

DATABASE_URL = os.environ.get("PLATFORMOPS_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DATABASE_URL, reason="PLATFORMOPS_DATABASE_URL is not configured"),
]

ORG = "org-pg"


@pytest.fixture
def schema():
    with isolated_schema(DATABASE_URL) as connect:
        yield connect


@pytest.fixture
def connection(schema):
    connection = schema()
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


@pytest.fixture
def migrated(connection):
    apply_memory_migrations(connection)
    return connection


def _scope(user="u1", thread="t1"):
    return MemoryScope(org_id=ORG, user_id=user, thread_id=thread)


def _recorded(connection):
    return connection.execute(
        "SELECT version FROM memory_schema_migrations WHERE version = %s", ("001_memory_turns",)
    ).fetchall()


def test_the_migration_creates_the_tables_records_itself_and_can_be_applied_again(connection):
    apply_memory_migrations(connection)
    apply_memory_migrations(connection)

    assert len(_recorded(connection)) == 1


def test_the_migration_is_recorded_again_if_its_record_is_lost(migrated):
    migrated.execute("DELETE FROM memory_schema_migrations")
    migrated.commit()

    apply_memory_migrations(migrated)

    assert len(_recorded(migrated)) == 1


def test_an_empty_database_fails_the_check_naming_the_gap(connection):
    with pytest.raises(RuntimeError, match="001_memory_turns"):
        require_memory_migrated(connection)


def test_a_migrated_database_passes_the_check_and_a_lost_record_fails_it(migrated):
    require_memory_migrated(migrated)

    migrated.execute("DELETE FROM memory_schema_migrations WHERE version = %s", ("001_memory_turns",))
    with pytest.raises(RuntimeError, match="001_memory_turns"):
        require_memory_migrated(migrated)


def test_the_check_works_on_a_connection_whose_rows_are_dicts(migrated):
    from psycopg.rows import dict_row

    migrated.row_factory = dict_row

    require_memory_migrated(migrated)


def test_the_database_itself_refuses_a_role_that_is_not_user_or_assistant(migrated):
    with pytest.raises(psycopg.errors.CheckViolation):
        migrated.execute(
            "INSERT INTO memory_turns (org_id, user_id, thread_id, role, body) VALUES (%s, 'u', 't', 'system', 'x')",
            (ORG,),
        )


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
@pytest.mark.parametrize("column", ["org_id", "user_id", "thread_id"])
def test_the_database_itself_refuses_a_blank_key(migrated, column, blank):
    values = {"org_id": ORG, "user_id": "u", "thread_id": "t"}
    values[column] = blank

    with pytest.raises(psycopg.errors.CheckViolation):
        migrated.execute(
            "INSERT INTO memory_turns (org_id, user_id, thread_id, role, body) VALUES (%s, %s, %s, 'user', 'x')",
            (values["org_id"], values["user_id"], values["thread_id"]),
        )


def test_order_follows_the_append_order_and_not_the_wall_clock(migrated):
    store = PostgresMemoryStore(migrated)
    scope = _scope()
    store.append_turn(scope, "user", "first appended")
    # A row the clock calls older, appended later: the order must still be append order.
    migrated.execute(
        "INSERT INTO memory_turns (org_id, user_id, thread_id, role, body, created_at) "
        "VALUES (%s, %s, %s, 'assistant', 'second appended', TIMESTAMPTZ '2000-01-01 00:00:00+00')",
        (scope.org_id, scope.user_id, scope.thread_id),
    )
    migrated.commit()

    assert [turn.text for turn in store.load_turns(scope)] == ["first appended", "second appended"]


def test_a_turn_is_committed_and_visible_to_another_connection(schema, migrated):
    PostgresMemoryStore(migrated).append_turn(_scope(), "user", "durable")

    other = schema()
    try:
        assert [turn.text for turn in PostgresMemoryStore(other).load_turns(_scope())] == ["durable"]
    finally:
        other.close()


def test_a_refused_append_leaves_nothing_behind_and_the_connection_still_works(migrated):
    store = PostgresMemoryStore(migrated)
    scope = _scope()

    with pytest.raises(ValueError):
        store.append_turn(scope, "system", "nope")
    store.append_turn(scope, "user", "fine")

    assert [turn.text for turn in store.load_turns(scope)] == ["fine"]


def test_concurrent_writers_lose_no_turn_and_get_distinct_ids(schema, migrated):
    scope = _scope(thread="busy")
    writers, per_writer = 8, 10
    ids, errors = [], []
    lock = threading.Lock()

    def write(worker):
        own = schema()
        try:
            store = PostgresMemoryStore(own)
            for index in range(per_writer):
                turn = store.append_turn(scope, "user", f"w{worker}-{index}")
                with lock:
                    ids.append(turn.turn_id)
        except Exception as error:  # surfaced below
            errors.append(error)
        finally:
            own.close()

    threads = [threading.Thread(target=write, args=(worker,)) for worker in range(writers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(ids) == len(set(ids)) == writers * per_writer
    stored = PostgresMemoryStore(migrated).load_turns(scope)
    assert len(stored) == writers * per_writer
    assert [turn.turn_id for turn in stored] == sorted(turn.turn_id for turn in stored)
    for worker in range(writers):  # each writer's own turns keep their order
        own = [turn.text for turn in stored if turn.text.startswith(f"w{worker}-")]
        assert own == [f"w{worker}-{index}" for index in range(per_writer)]


def test_a_database_with_only_the_turns_migration_fails_the_check(migrated):
    migrated.execute("DELETE FROM memory_schema_migrations WHERE version = %s", ("002_memory_summaries",))

    with pytest.raises(RuntimeError, match="002_memory_summaries"):
        require_memory_migrated(migrated)


@pytest.mark.parametrize(("body", "turn_ids"), [("  ", [1]), ("x", [])])
def test_the_database_itself_refuses_a_summary_with_no_text_or_no_sources(migrated, body, turn_ids):
    with pytest.raises(psycopg.errors.CheckViolation):
        migrated.execute(
            "INSERT INTO memory_summaries (org_id, user_id, thread_id, body, turn_ids) "
            "VALUES (%s, 'u', 't', %s, %s::bigint[])",
            (ORG, body, turn_ids),
        )
