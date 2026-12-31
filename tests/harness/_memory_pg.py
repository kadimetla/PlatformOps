"""A throwaway PostgreSQL schema per test, so the migration file runs fresh each time.

Used by the memory store tests. Everything is created in a schema named for the
test run and dropped afterwards; nothing is written to the shared tables.
"""
import contextlib
import uuid

import psycopg


@contextlib.contextmanager
def isolated_schema(database_url: str):
    """Yield `connect()`, which opens connections whose search_path is the throwaway schema."""
    schema = f"memtest_{uuid.uuid4().hex[:12]}"
    admin = psycopg.connect(database_url, autocommit=True)
    admin.execute(f'CREATE SCHEMA "{schema}"')

    def connect() -> psycopg.Connection:
        return psycopg.connect(database_url, options=f"-c search_path={schema}")

    try:
        yield connect
    finally:
        admin.execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.close()
