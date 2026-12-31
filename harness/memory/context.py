"""Conversation context within a size budget (build-ops-agent-context task 2.2).

The context is the longest run of the most recent turns whose estimated size fits
the budget, oldest first. It is always a contiguous end of the thread (a turn is
never skipped to reach older ones) and it never starts with an assistant turn: if
the cut falls between a question and its answer, the orphaned answer is dropped,
since a model provider may reject a conversation that opens with one (not verified).
When even the newest turn does not fit, the context is empty.

Size is a heuristic, not a tokenizer: UTF-8 bytes over three, rounded up, plus a
fixed overhead per turn. It over-counts plain English and can under-count code or
symbols, so the budget is a guard rail to tune, not an exact limit. Each turn costs
at least the overhead, so a budget can never need more than `budget // overhead`
turns, which bounds how many the store is asked for.
"""
from collections.abc import Sequence

from harness.memory.scope import MemoryScope
from harness.memory.store import MemoryStore, StoredTurn

BYTES_PER_TOKEN = 3
TURN_OVERHEAD_TOKENS = 4


def estimate_turn_tokens(text: str) -> int:
    return -(-len(text.encode("utf-8")) // BYTES_PER_TOKEN) + TURN_OVERHEAD_TOKENS


def _check_budget(budget_tokens: object) -> None:
    if not isinstance(budget_tokens, int) or isinstance(budget_tokens, bool) or budget_tokens < 1:
        raise ValueError("budget_tokens must be a positive integer")


def select_recent(turns: Sequence[StoredTurn], budget_tokens: int) -> list[StoredTurn]:
    """`turns` oldest first; the most recent ones that fit, oldest first."""
    _check_budget(budget_tokens)
    chosen: list[StoredTurn] = []
    used = 0
    for turn in reversed(turns):
        cost = estimate_turn_tokens(turn.text)
        if used + cost > budget_tokens:
            break
        chosen.append(turn)
        used += cost
    chosen.reverse()
    first_user = next((i for i, turn in enumerate(chosen) if turn.role == "user"), len(chosen))
    return chosen[first_user:]


def load_context(
    store: MemoryStore, scope: MemoryScope, *, budget_tokens: int
) -> list[tuple[str, str]]:
    """The thread's recent turns as `(role, text)` pairs, ready for `AgentLoop.run(context=...)`."""
    _check_budget(budget_tokens)
    turns = store.load_turns(scope, limit=budget_tokens // TURN_OVERHEAD_TOKENS + 1)
    return [(turn.role, turn.text) for turn in select_recent(turns, budget_tokens)]
