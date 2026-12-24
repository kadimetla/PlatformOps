"""Predefined-request catalog: schema, loader and validation.

See openspec/changes/build-intake-request-catalog/design.md. A catalog entry
supplies an Intent and optional hints only. It never carries a route, scope,
organization, grant, principal or approval outcome, so the schema is an
allow-list: any field or slot key not declared here is rejected, instead of
trying to recognize authority-bearing names. An invalid catalog raises
CatalogError so startup fails rather than matching against a partial file.
"""
import re
from enum import Enum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from gateway.schemas import Intent

DEFAULT_CATALOG_PATH = Path(__file__).parent / "catalog" / "requests.yaml"
_ID = re.compile(r"^[a-z][a-z0-9_.-]{2,63}$")
_MIN_UTTERANCES = 3
# Hints that may accompany an entry. Add a key only when a workflow needs it.
_ALLOWED_SLOTS = frozenset({"stack_hint"})


class CatalogError(ValueError):
    """The catalog is invalid; it must not be used."""


class Audience(str, Enum):
    GUEST = "guest"
    MEMBER = "member"


def _normalized(text: str) -> str:
    return " ".join(text.split()).casefold()


class CatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    version: int = Field(strict=True, ge=1)
    title: str
    audience: Audience
    intent: Intent
    utterances: tuple[str, ...]
    slots: dict[str, str] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _id_is_a_stable_slug(cls, value: str) -> str:
        if not _ID.match(value):
            raise ValueError("must be a lowercase slug of 3-64 characters starting with a letter")
        return value

    @field_validator("title")
    @classmethod
    def _title_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value

    @field_validator("utterances")
    @classmethod
    def _utterances_are_distinct_and_enough(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not item.strip() for item in value):
            raise ValueError("must not contain a blank utterance")
        if len({_normalized(item) for item in value}) < _MIN_UTTERANCES:
            raise ValueError(f"needs at least {_MIN_UTTERANCES} distinct utterances")
        return value

    @field_validator("slots")
    @classmethod
    def _slots_are_allow_listed(cls, value: dict[str, str]) -> dict[str, str]:
        for key, hint in value.items():
            if key not in _ALLOWED_SLOTS:
                raise ValueError(f"slot {key!r} is not allowed (allowed: {sorted(_ALLOWED_SLOTS)})")
            if not hint.strip():
                raise ValueError(f"slot {key!r} must not be blank")
        return value


class Catalog(BaseModel):
    model_config = ConfigDict(frozen=True)

    entries: tuple[CatalogEntry, ...]

    def visible_to(self, audience: Audience) -> tuple[CatalogEntry, ...]:
        """A guest sees only guest entries; a member sees every entry."""
        if audience is Audience.MEMBER:
            return self.entries
        return tuple(entry for entry in self.entries if entry.audience is Audience.GUEST)


def _describe(label: str, error: ValidationError) -> str:
    return "; ".join(
        f"entry {label}: {'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
        for item in error.errors()
    )


def parse_catalog(raw: Any) -> Catalog:
    if not isinstance(raw, list):
        raise CatalogError("catalog must be a list of entries")
    if not raw:
        raise CatalogError("catalog has no entries")

    entries: list[CatalogEntry] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise CatalogError(f"entry {index} must be a mapping")
        label = str(item.get("id", index))
        try:
            entry = CatalogEntry.model_validate(item)
        except ValidationError as error:
            raise CatalogError(_describe(label, error)) from error
        if entry.id in seen:
            raise CatalogError(f"duplicate catalog id {entry.id!r}")
        seen.add(entry.id)
        entries.append(entry)
    return Catalog(entries=tuple(entries))


def load_catalog(path: Path | str) -> Catalog:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise CatalogError(f"catalog is not valid YAML: {error}") from error
    return parse_catalog(raw)
