"""Shared PostgreSQL registration rate limiter.

Per-email and per-source limits that survive a restart and hold across
instances. The check and the insert run in one transaction under advisory locks
on the two keys, so concurrent requests cannot both pass a limit. The email is
stored only as a keyed digest, and events older than the window are deleted on
each call, which keeps the table bounded without a job.
"""
import hashlib
import hmac
from datetime import datetime, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

_MIGRATION_PATH = Path(__file__).parent / "migrations" / "003_registration_rate_events.sql"
_LOCK = "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))"


def apply_registration_rate_migrations(connection: psycopg.Connection) -> None:
    """Apply the rate-event table after the user-registration migration."""
    with connection.transaction():
        connection.execute(_MIGRATION_PATH.read_text())
        connection.execute(
            "INSERT INTO auth_schema_migrations (version) VALUES (%s) ON CONFLICT DO NOTHING",
            ("003_registration_rate_events",),
        )


class PostgresRegistrationRateLimiter:
    def __init__(
        self,
        connection: psycopg.Connection,
        *,
        hmac_key: bytes,
        max_per_email: int = 3,
        max_per_source: int = 10,
        window_seconds: int = 900,
    ) -> None:
        if not hmac_key:
            raise ValueError("rate limiter HMAC key cannot be empty")
        self._connection = connection
        self._connection.row_factory = dict_row
        self._key = hmac_key
        self._max_per_email = max_per_email
        self._max_per_source = max_per_source
        self._window = timedelta(seconds=window_seconds)

    def allow(self, *, canonical_email: str, source: str | None, now: datetime) -> bool:
        digest = hmac.new(self._key, canonical_email.encode(), hashlib.sha256).hexdigest()
        since = now - self._window
        with self._connection.transaction():
            # Email lock first, then source: a fixed order cannot deadlock.
            self._connection.execute(_LOCK, (f"registration-email:{digest}",))
            if source:
                self._connection.execute(_LOCK, (f"registration-source:{source}",))
            self._connection.execute("DELETE FROM auth_registration_rate_events WHERE created_at <= %s", (since,))
            emails = self._count("email_digest = %s", digest, since)
            sources = self._count("source = %s", source, since) if source else 0
            if emails >= self._max_per_email or sources >= self._max_per_source:
                return False
            self._connection.execute(
                "INSERT INTO auth_registration_rate_events (email_digest, source, created_at) VALUES (%s, %s, %s)",
                (digest, source, now),
            )
            return True

    def _count(self, condition: str, value: str, since: datetime) -> int:
        row = self._connection.execute(
            f"SELECT count(*) AS n FROM auth_registration_rate_events WHERE {condition} AND created_at > %s",
            (value, since),
        ).fetchone()
        return row["n"]
