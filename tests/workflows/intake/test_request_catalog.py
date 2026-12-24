"""Catalog contract (build-intake-request-catalog task 1.1). Every rejection
case here must fail loading, because an invalid catalog refuses to start.
No model, network or credentials are involved.
"""
import copy

import pytest

from gateway.schemas import Intent
from workflows.intake.request_catalog import (
    Audience,
    CatalogError,
    load_catalog,
    parse_catalog,
)

VALID = {
    "id": "provision.static-site",
    "version": 1,
    "title": "Request a static website",
    "audience": "member",
    "intent": "provision",
    "utterances": [
        "I need a static site for an app",
        "set up S3 and CloudFront for our frontend",
        "host a static web app",
    ],
}


def _entry(**overrides):
    entry = copy.deepcopy(VALID)
    entry.update(overrides)
    return entry


def _rejects(raw, *fragments):
    with pytest.raises(CatalogError) as excinfo:
        parse_catalog(raw)
    for fragment in fragments:
        assert fragment in str(excinfo.value)


def test_valid_entry_loads_with_typed_fields():
    catalog = parse_catalog([VALID])

    (entry,) = catalog.entries
    assert entry.id == "provision.static-site"
    assert entry.version == 1
    assert entry.audience is Audience.MEMBER
    assert entry.intent is Intent.PROVISION
    assert len(entry.utterances) == 3
    assert entry.slots == {}


@pytest.mark.parametrize("intent", list(Intent))
def test_every_current_intent_is_accepted(intent):
    catalog = parse_catalog([_entry(intent=intent.value)])

    assert catalog.entries[0].intent is intent


def test_guest_audience_is_accepted():
    assert parse_catalog([_entry(audience="guest")]).entries[0].audience is Audience.GUEST


def test_allow_listed_slot_hint_is_accepted():
    catalog = parse_catalog([_entry(slots={"stack_hint": "aws-static-web"})])

    assert catalog.entries[0].slots == {"stack_hint": "aws-static-web"}


def test_load_catalog_reads_a_yaml_file(tmp_path):
    path = tmp_path / "catalog.yaml"
    path.write_text(
        "- id: provision.static-site\n"
        "  version: 1\n"
        "  title: Request a static website\n"
        "  audience: member\n"
        "  intent: provision\n"
        "  utterances:\n"
        "    - I need a static site for an app\n"
        "    - set up S3 and CloudFront for our frontend\n"
        "    - host a static web app\n"
    )

    assert load_catalog(path).entries[0].id == "provision.static-site"


def test_load_catalog_rejects_invalid_yaml(tmp_path):
    path = tmp_path / "catalog.yaml"
    path.write_text("- id: [unclosed\n")

    with pytest.raises(CatalogError):
        load_catalog(path)


def test_unknown_intent_is_rejected():
    _rejects([_entry(intent="audit")], "provision.static-site", "intent")


def test_unknown_audience_is_rejected():
    _rejects([_entry(audience="admin")], "provision.static-site", "audience")


@pytest.mark.parametrize("version", [0, -1, "1", None])
def test_invalid_version_is_rejected(version):
    _rejects([_entry(version=version)], "version")


def test_missing_required_field_is_rejected():
    entry = _entry()
    del entry["title"]

    _rejects([entry], "title")


def test_blank_title_is_rejected():
    _rejects([_entry(title="   ")], "title")


def test_fewer_than_three_utterances_is_rejected():
    _rejects([_entry(utterances=["one", "two"])], "utterances")


def test_near_duplicate_utterances_do_not_count_as_three():
    _rejects(
        [_entry(utterances=["Host a static app", "host a  STATIC app", "second one"])],
        "utterances",
    )


def test_blank_utterance_is_rejected():
    _rejects([_entry(utterances=["one", "two", "   "])], "utterances")


def test_non_string_utterance_is_rejected():
    _rejects([_entry(utterances=["one", "two", 3])], "utterances")


@pytest.mark.parametrize("bad_id", ["", "Provision.Static", "has space", "9starts-with-digit", "x"])
def test_malformed_id_is_rejected(bad_id):
    _rejects([_entry(id=bad_id)], "id")


def test_duplicate_ids_are_rejected_and_named():
    _rejects([_entry(), _entry(title="Another")], "duplicate", "provision.static-site")


def test_empty_catalog_is_rejected():
    _rejects([], "no entries")


@pytest.mark.parametrize("raw", [{"id": "x"}, "text", 3, None])
def test_top_level_must_be_a_list(raw):
    _rejects(raw, "list")


def test_entry_must_be_a_mapping():
    _rejects(["not-a-mapping"], "mapping")


@pytest.mark.parametrize(
    "key,value",
    [
        ("scope", {"org": "aiq"}),
        ("scope_id", "scope-123"),
        ("route", "provision"),
        ("grant", "apply_limited"),
        ("approval_required", True),
        ("organization", "aiq"),
        ("principal", "user-1"),
        ("provider", "aws"),
    ],
)
def test_authority_bearing_entry_field_is_rejected_and_named(key, value):
    _rejects([_entry(**{key: value})], "provision.static-site", key)


def test_unknown_entry_field_is_rejected_even_if_harmless():
    # Allow-list, not denylist: anything not declared is refused.
    _rejects([_entry(notes="remember to review")], "notes")


@pytest.mark.parametrize("slot", ["scope", "grant", "provider", "environment"])
def test_slot_key_outside_the_allow_list_is_rejected_and_named(slot):
    _rejects([_entry(slots={slot: "x"})], "provision.static-site", slot)


def test_blank_slot_value_is_rejected():
    _rejects([_entry(slots={"stack_hint": "  "})], "stack_hint")


def test_guest_sees_only_guest_entries_and_member_sees_all():
    catalog = parse_catalog(
        [
            _entry(id="inquiry.capabilities", audience="guest", intent="inquiry"),
            _entry(id="provision.static-site", audience="member"),
        ]
    )

    assert [e.id for e in catalog.visible_to(Audience.GUEST)] == ["inquiry.capabilities"]
    assert {e.id for e in catalog.visible_to(Audience.MEMBER)} == {
        "inquiry.capabilities",
        "provision.static-site",
    }
