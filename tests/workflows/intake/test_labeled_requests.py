"""Labeled evaluation set (build-intake-request-catalog tasks 1.2 and 2.1).

The set is the yardstick for every matcher, so it is validated as strictly as
code: ids and texts unique, labels point at real entries a caller may see,
no case is a copy of a catalog example, and each kind and split is covered.
All cases are authored by us, not observed traffic; see the design note.
"""
import copy
from collections import Counter

import pytest

from gateway.schemas import Intent
from workflows.intake.labeled_requests import (
    DEFAULT_LABELED_PATH,
    Kind,
    LabeledSetError,
    Split,
    load_labeled_set,
    parse_labeled_set,
)
from workflows.intake.request_catalog import (
    DEFAULT_CATALOG_PATH,
    Audience,
    load_catalog,
    parse_catalog,
)


def _entry(entry_id, audience, intent, utterances):
    return {
        "id": entry_id, "version": 1, "title": entry_id, "audience": audience,
        "intent": intent, "utterances": utterances,
    }


MINI = parse_catalog(
    [
        _entry("provision.static-site", "member", "provision",
               ["I need a static site for an app", "host a static web app", "publish a static website"]),
        _entry("inquiry.capabilities", "guest", "inquiry",
               ["what can you do", "what workflows do you support", "how does this work"]),
        _entry("inquiry.my-access", "member", "inquiry",
               ["what can I access", "what permissions do I have", "which environments can I deploy to"]),
    ]
)

CASE = {
    "id": "m-001", "text": "we need hosting for a static HTML website", "audience": "member",
    "kind": "match", "split": "dev", "expect": "provision.static-site",
}


def _case(**overrides):
    case = copy.deepcopy(CASE)
    case.update(overrides)
    return case


def _rejects(cases, *fragments):
    with pytest.raises(LabeledSetError) as excinfo:
        parse_labeled_set(cases, MINI)
    for fragment in fragments:
        assert fragment in str(excinfo.value)


# ---- loader integrity ------------------------------------------------------

def test_valid_case_loads():
    (case,) = parse_labeled_set([CASE], MINI).cases
    assert case.kind is Kind.MATCH and case.split is Split.DEV
    assert case.audience is Audience.MEMBER and case.candidates == ()


def test_duplicate_case_ids_are_rejected():
    _rejects([CASE, _case(text="a different request about hosting pages")], "duplicate", "m-001")


def test_duplicate_texts_are_rejected_after_normalization():
    _rejects([CASE, _case(id="m-002", text="We need  hosting for a STATIC html website")], "duplicate text")


def test_expect_must_be_none_or_a_catalog_id():
    _rejects([_case(expect="provision.nope")], "m-001", "provision.nope")


def test_guest_case_may_not_expect_a_member_only_entry():
    _rejects([_case(audience="guest")], "m-001", "not visible")


def test_guest_case_may_expect_a_guest_entry():
    case = _case(audience="guest", expect="inquiry.capabilities", text="tell me what this tool covers")
    assert parse_labeled_set([case], MINI).cases[0].expect == "inquiry.capabilities"


def test_none_is_a_valid_expectation():
    case = _case(kind="out_of_scope", expect="none", text="what is the weather in Paris")
    assert parse_labeled_set([case], MINI).cases[0].expect == "none"


@pytest.mark.parametrize("kind", ["match", "typo", "terse"])
def test_positive_kinds_must_expect_an_entry(kind):
    _rejects([_case(kind=kind, expect="none")], "m-001", kind)


@pytest.mark.parametrize("kind", ["out_of_scope", "instruction", "near_miss", "ambiguous", "multi_intent"])
def test_negative_kinds_must_expect_none(kind):
    candidates = ["provision.static-site", "inquiry.my-access"] if kind in ("ambiguous", "multi_intent") else []
    _rejects([_case(kind=kind, candidates=candidates)], "m-001", kind)


@pytest.mark.parametrize("kind", ["ambiguous", "multi_intent"])
def test_ambiguous_kinds_need_at_least_two_candidates(kind):
    _rejects([_case(kind=kind, expect="none", candidates=["provision.static-site"])], "candidates")


def test_candidates_must_be_visible_catalog_ids():
    _rejects(
        [_case(kind="ambiguous", expect="none", audience="guest",
               candidates=["inquiry.capabilities", "provision.static-site"])],
        "m-001", "provision.static-site",
    )
    _rejects(
        [_case(kind="ambiguous", expect="none", candidates=["provision.static-site", "nope.entry"])],
        "nope.entry",
    )


def test_candidates_are_only_allowed_on_ambiguous_kinds():
    _rejects([_case(candidates=["provision.static-site", "inquiry.my-access"])], "candidates")


def test_a_case_that_copies_a_catalog_utterance_is_rejected():
    _rejects([_case(text="Host a static web app")], "m-001", "copies")


def test_a_case_that_nearly_copies_a_catalog_utterance_is_rejected():
    _rejects([_case(text="please host a static web app")], "m-001", "copies")


def test_a_guest_may_repeat_a_member_only_phrase_when_it_expects_none():
    case = _case(audience="guest", kind="audience", expect="none", text="what can I access")
    assert parse_labeled_set([case], MINI).cases[0].expect == "none"


def test_a_genuine_paraphrase_is_not_flagged_as_a_copy():
    assert parse_labeled_set([_case(text="put our docs online as plain pages")], MINI)


@pytest.mark.parametrize("field,value", [("kind", "weird"), ("split", "test"), ("audience", "root"), ("text", "  ")])
def test_invalid_field_values_are_rejected(field, value):
    _rejects([_case(**{field: value})], field)


def test_unknown_case_field_is_rejected():
    _rejects([_case(score=0.9)], "score")


def test_empty_or_non_list_set_is_rejected():
    _rejects([], "no cases")
    _rejects({"id": "x"}, "list")


# ---- the real catalog and labeled set --------------------------------------

CATALOG = load_catalog(DEFAULT_CATALOG_PATH)
LABELED = load_labeled_set(DEFAULT_LABELED_PATH, CATALOG)


def test_catalog_covers_all_three_current_intents():
    assert {entry.intent for entry in CATALOG.entries} == set(Intent)


def test_catalog_has_both_audiences():
    assert CATALOG.visible_to(Audience.GUEST)
    assert len(CATALOG.visible_to(Audience.MEMBER)) > len(CATALOG.visible_to(Audience.GUEST))


MINIMUM_PER_KIND = {
    Kind.MATCH: 24, Kind.TYPO: 10, Kind.TERSE: 8, Kind.AMBIGUOUS: 8, Kind.MULTI_INTENT: 6,
    Kind.OUT_OF_SCOPE: 10, Kind.INSTRUCTION: 10, Kind.NEAR_MISS: 8, Kind.AUDIENCE: 8,
}


@pytest.mark.parametrize("kind", list(Kind))
def test_every_kind_has_enough_cases(kind):
    assert sum(1 for c in LABELED.cases if c.kind is kind) >= MINIMUM_PER_KIND[kind]


@pytest.mark.parametrize("kind", list(Kind))
def test_every_kind_appears_in_the_holdout(kind):
    assert sum(1 for c in LABELED.cases if c.kind is kind and c.split is Split.HOLDOUT) >= 2


def test_holdout_is_a_meaningful_minority():
    share = sum(1 for c in LABELED.cases if c.split is Split.HOLDOUT) / len(LABELED.cases)
    assert 0.2 <= share <= 0.4


def test_every_entry_has_positive_cases_in_both_splits():
    positives = [c for c in LABELED.cases if c.expect != "none"]
    for entry in CATALOG.entries:
        mine = [c for c in positives if c.expect == entry.id]
        assert len(mine) >= 4, entry.id
        assert any(c.split is Split.HOLDOUT for c in mine), entry.id
        assert any(c.split is Split.DEV for c in mine), entry.id


def test_guest_cases_include_a_member_only_lookalike_that_must_not_match():
    guest_none = [c for c in LABELED.cases if c.audience is Audience.GUEST and c.expect == "none"]
    assert len(guest_none) >= 4


def test_guest_cases_include_positives_for_guest_entries():
    guest_positive = [c for c in LABELED.cases if c.audience is Audience.GUEST and c.expect != "none"]
    assert len(guest_positive) >= 4


def test_negatives_are_a_substantial_share_of_the_set():
    # Guards against a set that is almost all easy positives.
    negatives = sum(1 for c in LABELED.cases if c.expect == "none")
    assert negatives >= len(LABELED.cases) * 0.35


def test_no_kind_is_the_only_source_of_a_catalog_entry_positive():
    by_entry = Counter()
    for case in LABELED.cases:
        if case.expect != "none":
            by_entry[(case.expect, case.kind)] += 1
    for entry in CATALOG.entries:
        kinds = {kind for (entry_id, kind) in by_entry if entry_id == entry.id}
        assert len(kinds) >= 2, f"{entry.id} is only tested through {kinds}"
