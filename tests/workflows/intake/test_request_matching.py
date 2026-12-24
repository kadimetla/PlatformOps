"""Confidence bands (design.md "Confidence bands"). `decide` is the one place
a score becomes auto-route / suggest / fall-through, shared by the evaluation
script and (later) classify_workflow, so it is tested on its edges.
"""
import pytest
from pydantic import ValidationError

from workflows.intake.request_matching import Band, Match, Thresholds, decide

T = Thresholds(t_high=0.8, t_low=0.4, margin=0.1)


def _m(**scores):
    return [Match(entry_id=entry_id, score=score) for entry_id, score in scores.items()]


def test_no_matches_falls_through():
    decision = decide([], T)

    assert decision.band is Band.FALL_THROUGH
    assert decision.entry_id is None and decision.offered == ()


def test_top_below_the_low_threshold_falls_through():
    assert decide(_m(a=0.39), T).band is Band.FALL_THROUGH


def test_high_score_with_a_clear_margin_auto_routes():
    decision = decide(_m(a=0.95, b=0.5), T)

    assert decision.band is Band.AUTO
    assert decision.entry_id == "a" and decision.offered == ()
    assert decision.top == Match(entry_id="a", score=0.95)


def test_a_single_high_match_needs_no_margin():
    assert decide(_m(a=0.9), T).band is Band.AUTO


def test_high_score_without_the_margin_is_suggested_not_routed():
    decision = decide(_m(a=0.9, b=0.85), T)

    assert decision.band is Band.SUGGEST
    assert decision.entry_id is None
    assert decision.offered == ("a", "b")


def test_margin_that_is_met_exactly_still_auto_routes_despite_float_error():
    # 0.9 - 0.8 is 0.09999999999999998 in floating point.
    assert decide(_m(a=0.9, b=0.8), Thresholds(t_high=0.85, t_low=0.4, margin=0.1)).band is Band.AUTO


def test_a_tie_never_auto_routes_even_with_a_zero_margin():
    decision = decide(_m(a=0.9, b=0.9), Thresholds(t_high=0.8, t_low=0.4, margin=0.0))

    assert decision.band is Band.SUGGEST
    assert decision.offered == ("a", "b")


def test_between_thresholds_suggests_up_to_three_choices_best_first():
    decision = decide(_m(a=0.45, b=0.7, c=0.5, d=0.6, e=0.41), T)

    assert decision.band is Band.SUGGEST
    assert decision.offered == ("b", "d", "c")


def test_only_scores_at_or_above_the_low_threshold_are_offered():
    decision = decide(_m(a=0.7, b=0.4, c=0.39), T)

    assert decision.offered == ("a", "b")


def test_ties_are_ordered_by_entry_id_so_results_are_deterministic():
    first = decide(_m(b=0.6, a=0.6, c=0.6), T)
    second = decide(_m(c=0.6, a=0.6, b=0.6), T)

    assert first.offered == second.offered == ("a", "b", "c")


def test_input_order_does_not_change_the_decision():
    matches = _m(a=0.95, b=0.5, c=0.3)

    assert decide(matches, T) == decide(list(reversed(matches)), T)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"t_high": 0.4, "t_low": 0.8, "margin": 0.1},
        {"t_high": 1.2, "t_low": 0.4, "margin": 0.1},
        {"t_high": 0.8, "t_low": -0.1, "margin": 0.1},
        {"t_high": 0.8, "t_low": 0.4, "margin": -0.1},
    ],
)
def test_invalid_thresholds_are_rejected(kwargs):
    with pytest.raises(ValidationError):
        Thresholds(**kwargs)


@pytest.mark.parametrize("score", [-0.01, 1.01])
def test_scores_must_be_between_zero_and_one(score):
    with pytest.raises(ValidationError):
        Match(entry_id="a", score=score)
