"""The memory scopes: the trusted keys every memory record carries.

Organization, user and thread (build-ops-agent-context task 1.1). The user comes
from the resolved actor and nowhere else; the organization and thread are given
by the harness from the verified context. Nothing a person or a model types is a
way to name another user, and a scope with a blank key does not exist.
Conversation context is keyed by `MemoryScope`; facts outlive a thread and are
keyed by `UserScope`.
"""
from dataclasses import dataclass

from gateway.auth.schemas import Actor


def _key(name: str, value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-blank string")


@dataclass(frozen=True)
class MemoryScope:
    org_id: str
    user_id: str
    thread_id: str

    def __post_init__(self) -> None:
        for name in ("org_id", "user_id", "thread_id"):
            _key(name, getattr(self, name))

    @classmethod
    def for_actor(cls, actor: Actor, org_id: str, thread_id: str) -> "MemoryScope":
        return cls(org_id=org_id, user_id=actor.user_id, thread_id=thread_id)


@dataclass(frozen=True)
class UserScope:
    org_id: str
    user_id: str

    def __post_init__(self) -> None:
        for name in ("org_id", "user_id"):
            _key(name, getattr(self, name))

    @classmethod
    def for_actor(cls, actor: Actor, org_id: str) -> "UserScope":
        return cls(org_id=org_id, user_id=actor.user_id)
