"""The memory store contract and its in-memory fake (build-ops-agent-context 1.2).

Turns are the conversation context of one thread: what a person said and what
the agent answered, in order. A turn is only ever user or assistant text, the
same rule the loop applies, so a stored line can never come back as a system or
tool message. Every read and write needs a `MemoryScope`; another person's turns
are never returned. The in-memory store is a test double; the durable store is
PostgreSQL (`harness.memory.postgres`).
"""
import itertools
from dataclasses import dataclass
from typing import Protocol

from harness.memory.scope import MemoryScope

TURN_ROLES = ("user", "assistant")


@dataclass(frozen=True)
class StoredTurn:
    turn_id: int
    role: str
    text: str


class MemoryStore(Protocol):
    def append_turn(self, scope: MemoryScope, role: str, text: str) -> StoredTurn: ...

    def load_turns(self, scope: MemoryScope, *, limit: int | None = None) -> list[StoredTurn]:
        """The thread's turns oldest first; with `limit`, only the most recent ones."""
        ...


def check_scope(scope: object) -> None:
    if not isinstance(scope, MemoryScope):
        raise ValueError("a MemoryScope is required")


def check_turn(role: object, text: object) -> None:
    if not isinstance(role, str) or role not in TURN_ROLES:
        raise ValueError("a turn's role must be user or assistant")
    if not isinstance(text, str) or "\x00" in text:
        raise ValueError("a turn's text must be a string without NUL characters")


def check_limit(limit: object) -> None:
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 1):
        raise ValueError("limit must be a positive integer")


class InMemoryMemoryStore:
    def __init__(self) -> None:
        self._turns: dict[MemoryScope, list[StoredTurn]] = {}
        self._ids = itertools.count(1)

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
