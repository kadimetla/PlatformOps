"""PostgreSQL store for turns, summaries and facts (build-ops-agent-context 1.3, 2.3, 3.1).

Order is the database's own sequence (`turn_id`, `summary_id`), never the wall clock. Every
query names the organization and user, and the thread for turns and summaries,
so a thread id shared by two people cannot cross. Each write is one transaction; each read ends its own, so
the connection is not left open mid-transaction.
"""
import json
from collections.abc import Sequence
from pathlib import Path

import psycopg
from psycopg.rows import dict_row, tuple_row

from harness.memory.facts import Fact, check_fact
from harness.memory.scope import MemoryScope, UserScope
from harness.memory.store import (
    StoredSummary,
    StoredTurn,
    check_limit,
    check_scope,
    check_summary,
    check_turn,
    check_user_scope,
)

_MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_VERSIONS = ("001_memory_turns", "002_memory_summaries", "003_memory_facts")
_FACT_COLUMNS = "kind, subject, value, source, tags, version, user_id, changed_at"


def apply_memory_migrations(connection: psycopg.Connection) -> None:
    with connection.transaction():
        for version in _VERSIONS:  # the first one creates the record table
            connection.execute((_MIGRATIONS_DIR / f"{version}.sql").read_text())
            connection.execute(
                "INSERT INTO memory_schema_migrations (version) VALUES (%s) ON CONFLICT DO NOTHING",
                (version,),
            )


def require_memory_migrated(connection: psycopg.Connection) -> None:
    try:
        with connection.cursor(row_factory=tuple_row) as cursor:
            rows = cursor.execute("SELECT version FROM memory_schema_migrations").fetchall()
    except psycopg.errors.UndefinedTable:
        connection.rollback()
        rows = []
    applied = {row[0] for row in rows}
    missing = [version for version in _VERSIONS if version not in applied]
    if missing:
        raise RuntimeError(f"the memory store is not migrated (missing {', '.join(missing)})")


class PostgresMemoryStore:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def append_turn(self, scope: MemoryScope, role: str, text: str) -> StoredTurn:
        check_scope(scope)
        check_turn(role, text)
        with self._connection.transaction():
            with self._connection.cursor(row_factory=dict_row) as cursor:
                row = cursor.execute(
                    "INSERT INTO memory_turns (org_id, user_id, thread_id, role, body) "
                    "VALUES (%s, %s, %s, %s, %s) RETURNING turn_id",
                    (scope.org_id, scope.user_id, scope.thread_id, role, text),
                ).fetchone()
        return StoredTurn(turn_id=row["turn_id"], role=role, text=text)

    def load_turns(self, scope: MemoryScope, *, limit: int | None = None) -> list[StoredTurn]:
        check_scope(scope)
        check_limit(limit)
        query = (
            "SELECT turn_id, role, body FROM memory_turns "
            "WHERE org_id = %s AND user_id = %s AND thread_id = %s ORDER BY turn_id DESC"
        )
        params: list = [scope.org_id, scope.user_id, scope.thread_id]
        if limit is not None:
            query += " LIMIT %s"
            params.append(limit)
        with self._connection.transaction():
            with self._connection.cursor(row_factory=dict_row) as cursor:
                rows = cursor.execute(query, params).fetchall()
        return [StoredTurn(turn_id=r["turn_id"], role=r["role"], text=r["body"]) for r in reversed(rows)]

    def save_summary(
        self, scope: MemoryScope, text: str, turn_ids: Sequence[int]
    ) -> StoredSummary:
        check_scope(scope)
        check_summary(text, turn_ids)
        with self._connection.transaction():
            with self._connection.cursor(row_factory=dict_row) as cursor:
                row = cursor.execute(
                    "INSERT INTO memory_summaries (org_id, user_id, thread_id, body, turn_ids) "
                    "VALUES (%s, %s, %s, %s, %s) RETURNING summary_id",
                    (scope.org_id, scope.user_id, scope.thread_id, text, list(turn_ids)),
                ).fetchone()
        return StoredSummary(row["summary_id"], text, tuple(turn_ids))

    def latest_summary(self, scope: MemoryScope) -> StoredSummary | None:
        check_scope(scope)
        with self._connection.transaction():
            with self._connection.cursor(row_factory=dict_row) as cursor:
                row = cursor.execute(
                    "SELECT summary_id, body, turn_ids FROM memory_summaries "
                    "WHERE org_id = %s AND user_id = %s AND thread_id = %s "
                    "ORDER BY summary_id DESC LIMIT 1",
                    (scope.org_id, scope.user_id, scope.thread_id),
                ).fetchone()
        if row is None:
            return None
        return StoredSummary(row["summary_id"], row["body"], tuple(row["turn_ids"]))

    def put_fact(
        self,
        scope: UserScope,
        *,
        kind: str,
        subject: str,
        value: str,
        source: str,
        tags: Sequence[str],
    ) -> Fact:
        check_user_scope(scope)
        tags = check_fact(kind, subject, value, source, tags)
        identity = (scope.org_id, scope.user_id, kind, subject)
        with self._connection.transaction():
            with self._connection.cursor(row_factory=dict_row) as cursor:
                # One writer per fact at a time, so two changes cannot take one version.
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    (json.dumps(identity),),
                )
                row = cursor.execute(
                    "INSERT INTO memory_facts "
                    "(org_id, user_id, kind, subject, version, value, source, tags) "
                    "SELECT %s, %s, %s, %s, COALESCE(MAX(version), 0) + 1, %s, %s, %s "
                    "FROM memory_facts "
                    "WHERE org_id = %s AND user_id = %s AND kind = %s AND subject = %s "
                    f"RETURNING {_FACT_COLUMNS}",
                    (*identity, value, source, list(tags), *identity),
                ).fetchone()
        return _fact(row)

    def current_facts(self, scope: UserScope) -> list[Fact]:
        check_user_scope(scope)
        facts = self._select_facts(
            f"SELECT DISTINCT ON (kind, subject) {_FACT_COLUMNS} FROM memory_facts "
            "WHERE org_id = %s AND user_id = %s ORDER BY kind, subject, version DESC",
            (scope.org_id, scope.user_id),
        )
        # Sorted here so the order does not depend on the database's collation.
        return sorted(facts, key=lambda fact: (fact.kind, fact.subject))

    def fact_history(self, scope: UserScope, kind: str, subject: str) -> list[Fact]:
        check_user_scope(scope)
        return self._select_facts(
            f"SELECT {_FACT_COLUMNS} FROM memory_facts "
            "WHERE org_id = %s AND user_id = %s AND kind = %s AND subject = %s ORDER BY version",
            (scope.org_id, scope.user_id, kind, subject),
        )

    def _select_facts(self, query: str, params: tuple) -> list[Fact]:
        with self._connection.transaction():
            with self._connection.cursor(row_factory=dict_row) as cursor:
                rows = cursor.execute(query, params).fetchall()
        return [_fact(row) for row in rows]


def _fact(row: dict) -> Fact:
    return Fact(
        row["kind"], row["subject"], row["value"], row["source"], tuple(row["tags"]),
        version=row["version"], changed_by=row["user_id"], changed_at=row["changed_at"],
    )
