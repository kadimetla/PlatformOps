"""The memory scope (build-ops-agent-context task 1.1).

A scope is the trusted key every memory record carries: organization, user and
thread. The user comes from the resolved actor and nowhere else, so nothing a
person or a model types can name another user. A scope with a blank key does not
exist. No credentials, no database.
"""
import dataclasses
import inspect
from datetime import datetime, timezone

import pytest

from gateway.auth.schemas import Actor
from harness.memory.scope import MemoryScope


def _actor(user_id="usr_priya"):
    return Actor(user_id=user_id, email="priya@acme.example", resolved_at=datetime.now(timezone.utc))


def test_the_user_comes_from_the_actor():
    scope = MemoryScope.for_actor(_actor("usr_priya"), org_id="org_acme", thread_id="t1")

    assert (scope.org_id, scope.user_id, scope.thread_id) == ("org_acme", "usr_priya", "t1")


def test_nothing_but_the_actor_can_set_the_user_through_for_actor():
    parameters = list(inspect.signature(MemoryScope.for_actor).parameters)

    assert parameters == ["actor", "org_id", "thread_id"]


def test_two_actors_with_the_same_org_and_thread_get_different_scopes():
    first = MemoryScope.for_actor(_actor("usr_a"), org_id="org_acme", thread_id="t1")
    second = MemoryScope.for_actor(_actor("usr_b"), org_id="org_acme", thread_id="t1")

    assert first != second


@pytest.mark.parametrize("bad", ["", " ", "\t\n", None, 7, ["x"], b"org"])
@pytest.mark.parametrize("field", ["org_id", "user_id", "thread_id"])
def test_a_missing_or_blank_key_is_refused(field, bad):
    keys = {"org_id": "org_acme", "user_id": "usr_priya", "thread_id": "t1"}
    keys[field] = bad

    with pytest.raises(ValueError):
        MemoryScope(**keys)


def test_a_blank_key_is_refused_through_for_actor_too():
    with pytest.raises(ValueError):
        MemoryScope.for_actor(_actor(), org_id="", thread_id="t1")
    with pytest.raises(ValueError):
        MemoryScope.for_actor(_actor(), org_id="org_acme", thread_id="  ")
    with pytest.raises(ValueError):
        MemoryScope.for_actor(_actor(""), org_id="org_acme", thread_id="t1")


def test_a_scope_cannot_be_changed_after_it_is_made():
    scope = MemoryScope.for_actor(_actor(), org_id="org_acme", thread_id="t1")

    with pytest.raises(dataclasses.FrozenInstanceError):
        scope.user_id = "usr_other"


def test_equal_scopes_are_equal_and_hash_alike():
    a = MemoryScope(org_id="o", user_id="u", thread_id="t")
    b = MemoryScope(org_id="o", user_id="u", thread_id="t")

    assert a == b and hash(a) == hash(b) and len({a, b}) == 1
