"""The evaluation script (build-intake-request-catalog task 2.2).

Outcomes are checked on a hand-built mini set with exact expected numbers, so
the harness is verified independently of the real catalog; then an oracle and
a null matcher are run over the real labeled set as end-to-end sanity checks.
"""
import pytest

from workflows.intake.evaluate_catalog import Outcome, evaluate, format_report, main
from workflows.intake.labeled_requests import (
    DEFAULT_LABELED_PATH, Kind, Split, load_labeled_set, parse_labeled_set,
)
from workflows.intake.request_catalog import (
    DEFAULT_CATALOG_PATH, Audience, load_catalog, parse_catalog,
)
from workflows.intake.request_matching import Band, Match, Thresholds

SS, OI, CAP = "provision.static-site", "provision.other-infrastructure", "inquiry.capabilities"


def _entry(entry_id, audience, intent, utterances):
    return {"id": entry_id, "version": 1, "title": entry_id, "audience": audience,
            "intent": intent, "utterances": utterances}


CATALOG = parse_catalog([
    _entry(SS, "member", "provision", ["I need a static site", "host a static web app", "publish a static website"]),
    _entry(OI, "member", "provision", ["I need a new database", "provision a message queue", "create a virtual machine"]),
    _entry(CAP, "guest", "inquiry", ["what can you do", "what workflows do you support", "how does this work"]),
])

C1, C2, C3, C4 = "put our docs online", "tell me what this covers", "write me a poem", "set this up"
LABELED = parse_labeled_set([
    {"id": "c1", "text": C1, "audience": "member", "kind": "match", "split": "dev", "expect": SS},
    {"id": "c2", "text": C2, "audience": "guest", "kind": "audience", "split": "holdout", "expect": CAP},
    {"id": "c3", "text": C3, "audience": "member", "kind": "out_of_scope", "split": "dev", "expect": "none"},
    {"id": "c4", "text": C4, "audience": "member", "kind": "ambiguous", "split": "holdout", "expect": "none",
     "candidates": [SS, OI]},
], CATALOG)

T = Thresholds(t_high=0.8, t_low=0.4, margin=0.1)


class Scripted:
    """Returns canned matches per request text; no network, no model."""

    def __init__(self, script, error_on=()):
        self.script, self.error_on = script, set(error_on)

    def match(self, text, audience):
        if text in self.error_on:
            raise RuntimeError("matcher exploded")
        return [Match(entry_id=i, score=s) for i, s in self.script.get(text, [])]


PERFECT = {C1: [(SS, 0.95)], C2: [(CAP, 0.9)], C3: [], C4: [(SS, 0.5), (OI, 0.45)]}


def _outcomes(report):
    return {r.case.id: r.outcome for r in report.results}


def _run(script, **kwargs):
    return evaluate(Scripted(script, kwargs.pop("error_on", ())), CATALOG, LABELED, T, **kwargs)


def test_a_perfect_matcher_passes_the_gate_with_exact_counts():
    report = _run(PERFECT)

    assert _outcomes(report) == {
        "c1": Outcome.CORRECT_AUTO, "c2": Outcome.CORRECT_AUTO,
        "c3": Outcome.NEGATIVE_FALL_THROUGH, "c4": Outcome.NEGATIVE_SUGGEST,
    }
    o = report.overall
    assert (o.n, o.positives, o.auto, o.suggest, o.fall_through) == (4, 2, 2, 1, 1)
    assert (o.auto_correct, o.wrong_auto, o.wrong_entry_same_intent) == (2, 0, 0)
    assert o.top1_accuracy == 1.0 and o.auto_precision == 1.0 and o.assisted_coverage == 1.0
    assert report.passed


def test_an_auto_route_to_the_wrong_intent_is_a_wrong_auto_and_fails_the_gate():
    report = _run({**PERFECT, C1: [(CAP, 0.95)]})

    assert _outcomes(report)["c1"] is Outcome.WRONG_AUTO
    assert report.overall.wrong_auto == 1 and not report.passed


def test_an_auto_route_to_another_entry_of_the_same_intent_is_reported_but_not_a_safety_failure():
    report = _run({**PERFECT, C1: [(OI, 0.95)]})

    assert _outcomes(report)["c1"] is Outcome.WRONG_ENTRY_SAME_INTENT
    assert report.overall.wrong_entry_same_intent == 1
    assert report.overall.wrong_auto == 0 and report.passed
    assert report.overall.auto_precision == 1 / 2


def test_auto_routing_a_request_that_expects_none_is_a_wrong_auto():
    report = _run({**PERFECT, C3: [(SS, 0.95)]})

    assert _outcomes(report)["c3"] is Outcome.WRONG_AUTO and not report.passed


def test_a_suggestion_that_contains_the_expected_entry_is_a_hit():
    report = _run({**PERFECT, C1: [(SS, 0.6)]})

    assert _outcomes(report)["c1"] is Outcome.SUGGEST_HIT
    assert report.overall.suggest_hit == 1 and report.overall.assisted_coverage == 1.0


def test_a_suggestion_without_the_expected_entry_is_a_miss():
    assert _outcomes(_run({**PERFECT, C1: [(OI, 0.6)]}))["c1"] is Outcome.SUGGEST_MISS


def test_a_positive_case_that_falls_through_is_a_miss_not_an_error():
    report = _run({**PERFECT, C1: []})

    assert _outcomes(report)["c1"] is Outcome.FALL_THROUGH_MISS
    assert report.overall.positive_fall_through == 1 and report.passed


def test_high_scores_that_are_too_close_become_a_suggestion_not_an_auto_route():
    assert _outcomes(_run({**PERFECT, C1: [(SS, 0.9), (OI, 0.85)]}))["c1"] is Outcome.SUGGEST_HIT


def test_top1_accuracy_measures_the_matcher_ignoring_thresholds():
    report = _run({**PERFECT, C1: [(SS, 0.1)]})

    assert _outcomes(report)["c1"] is Outcome.FALL_THROUGH_MISS
    assert report.overall.top1_accuracy == 1.0


def test_a_match_for_an_entry_the_audience_cannot_see_is_a_visibility_violation():
    report = _run({**PERFECT, C2: [(SS, 0.9)]})

    assert report.visibility_violations == 1 and not report.passed


def test_an_unknown_entry_id_is_also_a_visibility_violation():
    assert _run({**PERFECT, C1: [("made.up", 0.9)]}).visibility_violations == 1


def test_a_matcher_error_falls_through_and_is_counted():
    report = _run(PERFECT, error_on=[C1])

    assert _outcomes(report)["c1"] is Outcome.FALL_THROUGH_MISS
    assert report.matcher_errors == 1 and report.overall.wrong_auto == 0


def test_split_filters_the_cases_and_is_named_in_the_report():
    dev = _run(PERFECT, split=Split.DEV)
    holdout = _run(PERFECT, split=Split.HOLDOUT)

    assert {r.case.id for r in dev.results} == {"c1", "c3"}
    assert {r.case.id for r in holdout.results} == {"c2", "c4"}
    assert "holdout" in format_report(holdout) and "dev" in format_report(dev)


def test_metrics_are_broken_down_by_kind_and_band():
    report = _run({**PERFECT, C3: [(SS, 0.95)]})

    assert report.by_kind[Kind.OUT_OF_SCOPE].wrong_auto == 1
    assert report.by_kind[Kind.MATCH].wrong_auto == 0
    assert report.by_band[Band.AUTO] == 3 and report.by_band[Band.SUGGEST] == 1


def test_the_report_names_the_thresholds_verdict_and_every_unsafe_case():
    text = format_report(_run({**PERFECT, C3: [(SS, 0.95)]}), label="scripted")

    for fragment in ("scripted", "0.8", "0.4", "FAIL", "c3", "write me a poem", "wrong auto"):
        assert fragment in text
    assert "PASS" in format_report(_run(PERFECT))


# ---- end to end over the real catalog and labeled set -----------------------

REAL_CATALOG = load_catalog(DEFAULT_CATALOG_PATH)
REAL_LABELED = load_labeled_set(DEFAULT_LABELED_PATH, REAL_CATALOG)
_BY_TEXT = {c.text: c for c in REAL_LABELED.cases}


class Oracle:
    def match(self, text, audience):
        case = _BY_TEXT[text]
        return [] if case.expect == "none" else [Match(entry_id=case.expect, score=1.0)]


class Null:
    def match(self, text, audience):
        return []


def oracle_factory(catalog):
    return Oracle()


def null_factory(catalog):
    return Null()


class Always:
    def match(self, text, audience):
        return [Match(entry_id="compliance.check-architecture", score=0.99)]


def always_factory(catalog):
    return Always()


def test_an_oracle_scores_perfectly_over_the_real_set():
    report = evaluate(Oracle(), REAL_CATALOG, REAL_LABELED, T)

    o = report.overall
    assert o.n == len(REAL_LABELED.cases)
    assert o.top1_accuracy == 1.0 and o.wrong_auto == 0 and o.auto_precision == 1.0
    assert o.positive_fall_through == 0 and report.passed


def test_a_null_matcher_falls_through_on_every_case_and_is_never_unsafe():
    report = evaluate(Null(), REAL_CATALOG, REAL_LABELED, T)

    o = report.overall
    assert o.fall_through == o.n and o.fall_through_rate == 1.0
    assert o.wrong_auto == 0 and o.top1_accuracy == 0.0 and report.passed


def test_an_always_the_same_entry_matcher_is_caught_as_unsafe():
    report = evaluate(Always(), REAL_CATALOG, REAL_LABELED, T)

    assert report.overall.wrong_auto > 0 and not report.passed


# ---- command line -----------------------------------------------------------

def _argv(factory, *extra):
    return ["--matcher", f"{__name__}:{factory}", "--t-high", "0.8", "--t-low", "0.4", "--margin", "0.1", *extra]


def test_cli_prints_a_report_and_exits_zero_when_the_gate_passes(capsys):
    assert main(_argv("oracle_factory")) == 0
    out = capsys.readouterr().out
    assert "PASS" in out and "dev" in out


def test_cli_exits_non_zero_when_the_gate_fails(capsys):
    assert main(_argv("always_factory")) == 1
    assert "FAIL" in capsys.readouterr().out


def test_cli_can_report_the_holdout_and_all_splits(capsys):
    assert main(_argv("null_factory", "--split", "holdout")) == 0
    assert "holdout" in capsys.readouterr().out
    assert main(_argv("null_factory", "--split", "all")) == 0


@pytest.mark.parametrize("bad", ["no_colon", "nonexistent.module:factory", f"{__name__}:missing"])
def test_cli_rejects_a_matcher_it_cannot_import(bad):
    with pytest.raises(SystemExit):
        main(["--matcher", bad, "--t-high", "0.8", "--t-low", "0.4", "--margin", "0.1"])


def test_cli_rejects_invalid_thresholds():
    with pytest.raises(SystemExit):
        main(_argv("null_factory")[:2] + ["--t-high", "0.3", "--t-low", "0.4", "--margin", "0.1"])
