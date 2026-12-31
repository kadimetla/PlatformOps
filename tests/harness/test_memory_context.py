"""Loading conversation context within a size budget (build-ops-agent-context task 2.2).

The context is the longest run of the most recent turns whose estimated size fits
the budget. It is always a contiguous end of the thread, oldest first, and never
starts with an assistant turn. Size is estimated from UTF-8 bytes, a heuristic and
not a tokenizer. No model, no credentials, no database.
"""
import asyncio
import random

import pytest
from langchain_core.messages import AIMessage

from harness.agent_loop import AgentLoop
from harness.memory.context import (
    TURN_OVERHEAD_TOKENS,
    estimate_turn_tokens,
    load_context,
    select_recent,
)
from harness.memory.scope import MemoryScope
from harness.memory.store import InMemoryMemoryStore, StoredTurn
from harness.tool_registry import ToolRegistry

SCOPE = MemoryScope(org_id="org", user_id="usr_priya", thread_id="t1")


def _turn(turn_id, role, text):
    return StoredTurn(turn_id=turn_id, role=role, text=text)


def _costing(tokens):
    """Text whose estimated size is exactly `tokens` (at least the per-turn overhead)."""
    return "a" * (3 * (tokens - TURN_OVERHEAD_TOKENS))


def _users(*costs):
    return [_turn(index + 1, "user", _costing(cost)) for index, cost in enumerate(costs)]


def _filled_store(turns):
    store = InMemoryMemoryStore()
    for turn in turns:
        store.append_turn(SCOPE, turn.role, turn.text)
    return store


# --- the estimate -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", 4),
        ("a", 5),
        ("aaa", 5),
        ("aaaa", 6),
        ("é", 5),          # 2 bytes
        ("日", 5),          # 3 bytes
        ("日本", 6),    # 6 bytes
        ("\U0001f600", 6),      # 4 bytes
    ],
)
def test_the_estimate_is_utf8_bytes_over_three_rounded_up_plus_a_fixed_overhead(text, expected):
    assert estimate_turn_tokens(text) == expected


def test_a_longer_text_never_costs_less():
    costs = [estimate_turn_tokens("a" * length) for length in range(0, 80)]

    assert costs == sorted(costs)


# --- selecting the recent turns ----------------------------------------------------------


def test_everything_that_fits_comes_back_oldest_first():
    turns = _users(10, 10, 10)

    assert select_recent(turns, 1000) == turns


def test_no_turns_gives_an_empty_context():
    assert select_recent([], 100) == []


@pytest.mark.parametrize(("budget", "kept"), [(30, 3), (29, 2), (20, 2), (19, 1), (10, 1), (9, 0)])
def test_the_budget_boundary_is_exact(budget, kept):
    turns = _users(10, 10, 10)

    assert select_recent(turns, budget) == turns[len(turns) - kept :]


def test_the_oldest_turns_are_the_ones_dropped():
    turns = _users(10, 10, 10, 10)

    assert [turn.turn_id for turn in select_recent(turns, 25)] == [3, 4]


def test_a_turn_in_the_middle_is_never_skipped_to_reach_older_ones():
    turns = _users(10, 10, 500, 10, 10)

    assert [turn.turn_id for turn in select_recent(turns, 100)] == [4, 5]


def test_when_the_newest_turn_alone_is_too_big_the_context_is_empty():
    turns = _users(10, 10, 500)

    assert select_recent(turns, 100) == []


def test_the_context_never_starts_with_an_assistant_turn():
    turns = [
        _turn(1, "user", _costing(10)),
        _turn(2, "assistant", _costing(10)),
        _turn(3, "user", _costing(10)),
        _turn(4, "assistant", _costing(10)),
    ]

    kept = select_recent(turns, 35)  # the last three would start with an assistant turn

    assert [turn.turn_id for turn in kept] == [3, 4]
    assert kept[0].role == "user"


def test_several_leading_assistant_turns_are_all_dropped():
    turns = [_turn(1, "assistant", "a"), _turn(2, "assistant", "b"), _turn(3, "user", "c")]

    assert [turn.turn_id for turn in select_recent(turns, 1000)] == [3]


def test_a_thread_of_only_assistant_turns_gives_an_empty_context():
    assert select_recent([_turn(1, "assistant", "a"), _turn(2, "assistant", "b")], 1000) == []


def test_the_same_input_gives_the_same_output():
    turns = _users(7, 12, 9, 30, 4)

    assert select_recent(turns, 40) == select_recent(list(turns), 40)


@pytest.mark.parametrize("budget", [0, -1, True, 1.5, "100", None])
def test_a_budget_that_is_not_a_positive_integer_is_refused(budget):
    with pytest.raises(ValueError):
        select_recent(_users(10), budget)
    with pytest.raises(ValueError):
        load_context(InMemoryMemoryStore(), SCOPE, budget_tokens=budget)


def test_the_budget_always_holds_and_the_choice_is_the_longest_that_fits():
    rng = random.Random(20261231)
    alphabet = ["a", "b c", "é", "日本", "\U0001f600", "line\nbreak"]
    for _ in range(400):
        count = rng.randint(0, 30)
        turns = [
            _turn(i + 1, rng.choice(["user", "assistant"]), "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40))))
            for i in range(count)
        ]
        budget = rng.randint(1, 500)

        kept = select_recent(turns, budget)

        assert sum(estimate_turn_tokens(t.text) for t in kept) <= budget
        assert kept == turns[len(turns) - len(kept) :]  # a contiguous end of the thread
        assert not kept or kept[0].role == "user"


def test_with_user_turns_only_the_choice_is_maximal():
    rng = random.Random(7)
    for _ in range(300):
        turns = _users(*[rng.randint(4, 60) for _ in range(rng.randint(1, 25))])
        budget = rng.randint(1, 300)

        kept = select_recent(turns, budget)

        used = sum(estimate_turn_tokens(t.text) for t in kept)
        older = turns[: len(turns) - len(kept)]
        assert not older or used + estimate_turn_tokens(older[-1].text) > budget


# --- loading from the store ---------------------------------------------------------------


class _SpyStore:
    def __init__(self, inner):
        self.inner = inner
        self.limits = []

    def append_turn(self, scope, role, text):
        return self.inner.append_turn(scope, role, text)

    def load_turns(self, scope, *, limit=None):
        self.limits.append(limit)
        return self.inner.load_turns(scope, limit=limit)


def test_the_context_has_the_shape_the_loop_takes():
    store = _filled_store([_turn(1, "user", "build a site"), _turn(2, "assistant", "which hostname?")])

    assert load_context(store, SCOPE, budget_tokens=1000) == [
        ("user", "build a site"),
        ("assistant", "which hostname?"),
    ]


def test_an_unknown_thread_has_an_empty_context():
    assert load_context(InMemoryMemoryStore(), SCOPE, budget_tokens=1000) == []


def test_only_the_scopes_own_turns_are_loaded():
    store = InMemoryMemoryStore()
    store.append_turn(SCOPE, "user", "priya's")
    other = MemoryScope(org_id="org", user_id="usr_tom", thread_id="t1")
    store.append_turn(other, "user", "tom's")

    assert load_context(store, SCOPE, budget_tokens=1000) == [("user", "priya's")]


def test_a_long_thread_is_read_with_a_bounded_limit_and_gives_the_same_answer_as_a_full_read():
    rng = random.Random(99)
    turns = [_turn(i + 1, "user" if i % 2 == 0 else "assistant", "x" * rng.randint(0, 90)) for i in range(2000)]
    inner = _filled_store(turns)
    spy = _SpyStore(inner)
    budget = 400

    context = load_context(spy, SCOPE, budget_tokens=budget)

    assert spy.limits == [budget // TURN_OVERHEAD_TOKENS + 1]
    stored = inner.load_turns(SCOPE)
    assert context == [(t.role, t.text) for t in select_recent(stored, budget)]


def test_the_context_feeds_the_loop_and_reaches_the_model_in_order():
    class _Model:
        def __init__(self):
            self.seen = []

        def bind_tools(self, tools, **_kwargs):
            return self

        async def ainvoke(self, messages):
            self.seen.append(list(messages))
            return AIMessage(content="Routed.")

    store = _filled_store(
        [_turn(1, "user", "I need a static website"), _turn(2, "assistant", "Which hostname should serve it?")]
    )
    model = _Model()
    context = load_context(store, SCOPE, budget_tokens=1000)

    asyncio.run(AgentLoop(model, ToolRegistry([])).run("system", "invoices.example.com", context=context))

    assert model.seen[0] == [
        ("system", "system"),
        ("user", "I need a static website"),
        ("assistant", "Which hostname should serve it?"),
        ("user", "invoices.example.com"),
    ]
