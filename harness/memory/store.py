"""The memory store contract and its in-memory fake (build-ops-agent-context 1.2).

Turns are the conversation context of one thread: what a person said and what
the agent answered, in order. A turn is only ever user or assistant text, the
same rule the loop applies, so a stored line can never come back as a system or
tool message. A summary stands in the prompt for older turns and names them;
it never replaces them in the store. Every read and write needs a `MemoryScope`; another person's turns
are never returned. The in-memory store is a test double; the durable store is
PostgreSQL (`harness.memory.postgres`).
"""
import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from harness.memory.facts import Fact, check_fact
from harness.memory.scope import MemoryScope, UserScope

TURN_ROLES = ("user", "assistant")


@dataclass(frozen=True)
class StoredTurn:
    turn_id: int
    role: str
    text: str


@dataclass(frozen=True)
class StoredSummary:
    summary_id: int
    text: str
    turn_ids: tuple[int, ...]


class MemoryStore(Protocol):
    def append_turn(self, scope: MemoryScope, role: str, text: str) -> StoredTurn: ...

    def load_turns(self, scope: MemoryScope, *, limit: int | None = None) -> list[StoredTurn]:
        """The thread's turns oldest first; with `limit`, only the most recent ones."""
        ...

    def save_summary(
        self, scope: MemoryScope, text: str, turn_ids: Sequence[int]
    ) -> StoredSummary: ...

    def latest_summary(self, scope: MemoryScope) -> StoredSummary | None: ...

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
        """Add the next version of the fact with this kind and subject."""
        ...

    def current_facts(self, scope: UserScope) -> list[Fact]:
        """The newest version of each fact, ordered by kind then subject."""
        ...

    def fact_history(self, scope: UserScope, kind: str, subject: str) -> list[Fact]:
        """Every version of one fact, oldest first."""
        ...


def check_user_scope(scope: object) -> None:
    if not isinstance(scope, UserScope):
        raise ValueError("a UserScope is required")


def check_scope(scope: object) -> None:
    if not isinstance(scope, MemoryScope):
        raise ValueError("a MemoryScope is required")


def check_turn(role: object, text: object) -> None:
    if not isinstance(role, str) or role not in TURN_ROLES:
        raise ValueError("a turn's role must be user or assistant")
    if not isinstance(text, str) or "\x00" in text:
        raise ValueError("a turn's text must be a string without NUL characters")


def check_summary(text: object, turn_ids: Sequence[object]) -> None:
    if not isinstance(text, str) or not text.strip() or "\x00" in text:
        raise ValueError("a summary's text must be a non-blank string without NUL characters")
    if (
        not turn_ids
        or any(type(turn_id) is not int or turn_id < 1 for turn_id in turn_ids)
        or any(a >= b for a, b in zip(turn_ids, turn_ids[1:]))
    ):
        raise ValueError("a summary names the turns it covers, as increasing positive ids")


def check_limit(limit: object) -> None:
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 1):
        raise ValueError("limit must be a positive integer")


class InMemoryMemoryStore:
    def __init__(self) -> None:
        self._turns: dict[MemoryScope, list[StoredTurn]] = {}
        self._ids = itertools.count(1)
        self._summaries: dict[MemoryScope, StoredSummary] = {}
        self._summary_ids = itertools.count(1)
        self._facts: dict[UserScope, dict[tuple[str, str], list[Fact]]] = {}

    def append_turn(self, scope: MemoryScope, role: str, text: str) -> StoredTurn:
        check_scope(scope)
        check_turn(role, text)
        turn = StoredTurn(turn_id=next(self._ids), role=role, text=text)
        self._turns.setdefault(scope, []).append(turn)
        return turn

    def load_turns(self, scope: MemoryScope, *, limit: int | None = None) -> list[StoredTurn]:
        check_scope(scope)
        check_limit(limit)
        turns = self._turns.get(scope, [])
        return list(turns if limit is None else turns[-limit:])

    def save_summary(
        self, scope: MemoryScope, text: str, turn_ids: Sequence[int]
    ) -> StoredSummary:
        check_scope(scope)
        check_summary(text, turn_ids)
        summary = StoredSummary(next(self._summary_ids), text, tuple(turn_ids))
        self._summaries[scope] = summary
        return summary

    def latest_summary(self, scope: MemoryScope) -> StoredSummary | None:
        check_scope(scope)
        return self._summaries.get(scope)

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
        versions = self._facts.setdefault(scope, {}).setdefault((kind, subject), [])
        fact = Fact(
            kind, subject, value, source, tags,
            version=len(versions) + 1,
            changed_by=scope.user_id,
            changed_at=datetime.now(timezone.utc),
        )
        versions.append(fact)
        return fact

    def current_facts(self, scope: UserScope) -> list[Fact]:
        check_user_scope(scope)
        return [versions[-1] for _, versions in sorted(self._facts.get(scope, {}).items())]

    def fact_history(self, scope: UserScope, kind: str, subject: str) -> list[Fact]:
        check_user_scope(scope)
        return list(self._facts.get(scope, {}).get((kind, subject), []))
