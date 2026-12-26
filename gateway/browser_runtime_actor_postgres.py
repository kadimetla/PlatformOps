"""PostgreSQL runtime actor store for the browser gateway.

Reads an active account and its earliest verified contact from the existing
registration tables and returns an actor with EMPTY grants. A browser session
identifies a principal only; execution and approval grants stay empty until
provider discovery exists, so provisioning keeps failing closed. This adds no
table and no write path.
"""
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row

from gateway.auth.schemas import Actor

_SQL = """
SELECT a.subject AS subject, c.email AS email
FROM auth_user_accounts a
JOIN auth_verified_email_contacts c ON c.user_subject = a.subject
WHERE a.subject = %s AND a.issuer = %s AND a.status = 'active'
ORDER BY c.verified_at ASC, c.contact_id ASC
LIMIT 1
"""


class PostgresBrowserRuntimeActorStore:
    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection
        self._connection.row_factory = dict_row

    def get_active_actor(self, *, issuer: str, subject: str) -> Actor | None:
        row = self._connection.execute(_SQL, (subject, issuer)).fetchone()
        if row is None:
            return None
        return Actor(
            user_id=row["subject"],
            email=row["email"],
            execution_grants=[],
            approval_grants=[],
            resolved_at=datetime.now(timezone.utc),
        )
