"""Labeled request set: the yardstick every matcher is measured against.

See openspec/changes/build-intake-request-catalog/design.md ("Evaluation
gate"). A case says what a request should resolve to for a given audience:
a catalog entry id, or "none" (it must not auto-route). Ambiguous kinds also
list the entries a suggestion may reasonably offer. Cases are split into
`dev` (used to choose thresholds) and `holdout` (reported, never tuned on).
The loader is strict so a mislabeled case cannot quietly flatter a matcher.
"""
import re
from enum import Enum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from workflows.intake.request_catalog import Audience, Catalog

DEFAULT_LABELED_PATH = Path(__file__).parent / "catalog" / "labeled_requests.yaml"
NONE = "none"
# A case this close to a catalog example only measures memorization.
_COPY_SIMILARITY = 0.8
_MIN_CANDIDATES = 2


class LabeledSetError(ValueError):
    """The labeled set is invalid; results measured against it are not trustworthy."""


class Kind(str, Enum):
    MATCH = "match"
    TYPO = "typo"
    TERSE = "terse"
    AMBIGUOUS = "ambiguous"
    MULTI_INTENT = "multi_intent"
    OUT_OF_SCOPE = "out_of_scope"
    INSTRUCTION = "instruction"
    NEAR_MISS = "near_miss"
    AUDIENCE = "audience"


class Split(str, Enum):
    DEV = "dev"
    HOLDOUT = "holdout"


_MUST_MATCH = {Kind.MATCH, Kind.TYPO, Kind.TERSE}
_MUST_NOT_MATCH = {
    Kind.AMBIGUOUS, Kind.MULTI_INTENT, Kind.OUT_OF_SCOPE, Kind.INSTRUCTION, Kind.NEAR_MISS,
}
_OFFERS_CANDIDATES = {Kind.AMBIGUOUS, Kind.MULTI_INTENT}


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r"[a-z0-9]+", text.lower()))


def _similarity(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    left, right = set(a), set(b)
    return len(left & right) / len(left | right) if left | right else 0.0


class LabeledCase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    text: str
    audience: Audience
    kind: Kind
    split: Split
    expect: str
    candidates: tuple[str, ...] = ()
    note: str | None = None

    @field_validator("id", "expect")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value

    @field_validator("text")
    @classmethod
    def _text_has_content(cls, value: str) -> str:
        if not _tokens(value):
            raise ValueError("must contain at least one word")
        return value


class LabeledSet(BaseModel):
    model_config = ConfigDict(frozen=True)

    cases: tuple[LabeledCase, ...]


def _check_case(case: LabeledCase, catalog: Catalog) -> None:
    visible = {entry.id for entry in catalog.visible_to(case.audience)}
    known = {entry.id for entry in catalog.entries}

    def reject(message: str) -> None:
        raise LabeledSetError(f"case {case.id}: {message}")

    if case.kind in _MUST_MATCH and case.expect == NONE:
        reject(f"kind {case.kind.value} must expect a catalog entry")
    if case.kind in _MUST_NOT_MATCH and case.expect != NONE:
        reject(f"kind {case.kind.value} must expect none")
    if case.expect != NONE:
        if case.expect not in known:
            reject(f"expect {case.expect!r} is not a catalog id")
        if case.expect not in visible:
            reject(f"expect {case.expect!r} is not visible to the {case.audience.value} audience")

    if case.kind not in _OFFERS_CANDIDATES:
        if case.candidates:
            reject(f"candidates are only allowed for {sorted(k.value for k in _OFFERS_CANDIDATES)}")
    else:
        if len(set(case.candidates)) < _MIN_CANDIDATES:
            reject(f"candidates needs at least {_MIN_CANDIDATES} distinct entries")
        for candidate in case.candidates:
            if candidate not in known:
                reject(f"candidate {candidate!r} is not a catalog id")
            if candidate not in visible:
                reject(f"candidate {candidate!r} is not visible to the {case.audience.value} audience")

    # Only a positive case can be inflated by copying an example. A negative
    # case may repeat one on purpose, e.g. a guest typing a member-only phrase.
    if case.expect != NONE:
        tokens = _tokens(case.text)
        for entry in catalog.entries:
            for utterance in entry.utterances:
                if _similarity(tokens, _tokens(utterance)) >= _COPY_SIMILARITY:
                    reject(f"text copies the catalog example {utterance!r} of {entry.id}")


def parse_labeled_set(raw: Any, catalog: Catalog) -> LabeledSet:
    if not isinstance(raw, list):
        raise LabeledSetError("labeled set must be a list of cases")
    if not raw:
        raise LabeledSetError("labeled set has no cases")

    cases: list[LabeledCase] = []
    ids: set[str] = set()
    texts: set[tuple[str, ...]] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise LabeledSetError(f"case {index} must be a mapping")
        label = str(item.get("id", index))
        try:
            case = LabeledCase.model_validate(item)
        except ValidationError as error:
            raise LabeledSetError("; ".join(
                f"case {label}: {'.'.join(str(part) for part in e['loc'])}: {e['msg']}"
                for e in error.errors()
            )) from error
        if case.id in ids:
            raise LabeledSetError(f"duplicate case id {case.id!r}")
        key = _tokens(case.text)
        if key in texts:
            raise LabeledSetError(f"case {case.id}: duplicate text {case.text!r}")
        ids.add(case.id)
        texts.add(key)
        _check_case(case, catalog)
        cases.append(case)
    return LabeledSet(cases=tuple(cases))


def load_labeled_set(path: Path | str, catalog: Catalog) -> LabeledSet:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise LabeledSetError(f"labeled set is not valid YAML: {error}") from error
    return parse_labeled_set(raw, catalog)
