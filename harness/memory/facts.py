"""Typed facts about what a person prefers or follows (build-ops-agent-context 3.1).

A fact is identified by its kind and subject. Changing it adds a version; earlier
versions stay. Each fact carries at least one topic from a fixed list, so it can
be selected by what a request is about. The store holds only what a person said
or what was inferred about them: `admin` facts are organization facts, which come
from reviewed files and are never written here. A fact is data, never authority.

Nothing here refuses a credential-shaped value yet (task 3.4).
"""
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

_ALLOWED_TYPES = Path(__file__).parents[2] / "infra" / "allowed-resource-types.json"
TOPICS = frozenset(json.loads(_ALLOWED_TYPES.read_text())["allowed_resource_types"]) | {
    "naming",
    "region",
    "tagging",
}
FACT_KINDS = ("preference", "convention")
STORED_SOURCES = ("user_stated", "inferred")


@dataclass(frozen=True)
class Fact:
    kind: str
    subject: str
    value: str
    source: str
    tags: tuple[str, ...]
    version: int
    changed_by: str
    changed_at: datetime


def check_fact(
    kind: object, subject: object, value: object, source: object, tags: Sequence[object]
) -> tuple[str, ...]:
    """Refuse a malformed fact; return its tags sorted and without repeats."""
    if kind not in FACT_KINDS:
        raise ValueError("a fact's kind must be preference or convention")
    if source not in STORED_SOURCES:
        raise ValueError("a stored fact's source must be user_stated or inferred")
    for name, text in (("subject", subject), ("value", value)):
        if not isinstance(text, str) or not text.strip() or "\x00" in text:
            raise ValueError(f"a fact's {name} must be a non-blank string without NUL characters")
    if (
        isinstance(tags, str)
        or not tags
        or any(not isinstance(tag, str) or tag not in TOPICS for tag in tags)
    ):
        raise ValueError("a fact needs at least one tag, each from the topic list")
    return tuple(sorted(set(tags)))
