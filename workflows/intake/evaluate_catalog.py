"""Evaluate a request matcher against the labeled set.

    uv run python -m workflows.intake.evaluate_catalog \\
        --matcher package.module:factory --t-high 0.8 --t-low 0.4 --margin 0.1

`factory(catalog)` returns a RequestMatcher. The report is the evidence for
the design's gate: zero wrong auto-routes and zero visibility violations on the
labeled set. The exit status is 0 only when the gate passes. Thresholds are
chosen on `dev` (the default); `holdout` is reported, never tuned on.

Safety failure vs. lesser error: an auto-route to the wrong *intent*, or any
auto-route of a request that expects `none`, is a WRONG_AUTO and fails the
gate. An auto-route to another entry of the *same* intent is reported as
WRONG_ENTRY_SAME_INTENT but does not fail it, because routing is by intent;
it stays visible because entries carry different slot hints.
"""
import argparse
import importlib
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Sequence

from pydantic import ValidationError

from workflows.intake.labeled_requests import (
    DEFAULT_LABELED_PATH, NONE, Kind, LabeledCase, LabeledSet, LabeledSetError, Split,
    load_labeled_set,
)
from workflows.intake.request_catalog import (
    DEFAULT_CATALOG_PATH, Catalog, CatalogError, load_catalog,
)
from workflows.intake.request_matching import (
    Band, Decision, Match, RequestMatcher, Thresholds, decide,
)


class Outcome(str, Enum):
    CORRECT_AUTO = "correct_auto"
    WRONG_AUTO = "wrong_auto"
    WRONG_ENTRY_SAME_INTENT = "wrong_entry_same_intent"
    SUGGEST_HIT = "suggest_hit"
    SUGGEST_MISS = "suggest_miss"
    FALL_THROUGH_MISS = "fall_through_miss"
    NEGATIVE_SUGGEST = "negative_suggest"
    NEGATIVE_FALL_THROUGH = "negative_fall_through"


@dataclass(frozen=True)
class CaseResult:
    case: LabeledCase
    decision: Decision
    outcome: Outcome
    top1_correct: bool | None  # positives only; the matcher's best guess, ignoring thresholds
    visibility_violation: bool
    error: bool


@dataclass(frozen=True)
class Metrics:
    n: int
    positives: int
    top1_accuracy: float | None
    auto: int
    suggest: int
    fall_through: int
    auto_correct: int
    wrong_auto: int
    wrong_entry_same_intent: int
    suggest_hit: int
    positive_fall_through: int
    fall_through_rate: float | None
    auto_precision: float | None
    assisted_coverage: float | None  # positives answered without a model call


@dataclass(frozen=True)
class Report:
    label: str
    split: Split | None
    thresholds: Thresholds
    results: tuple[CaseResult, ...]
    overall: Metrics
    by_kind: dict[Kind, Metrics]
    by_band: dict[Band, int]
    matcher_errors: int
    visibility_violations: int

    @property
    def passed(self) -> bool:
        return (
            self.overall.wrong_auto == 0
            and self.visibility_violations == 0
        )


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _classify(case: LabeledCase, decision: Decision, intent_of: dict[str, object]) -> Outcome:
    positive = case.expect != NONE
    if decision.band is Band.AUTO:
        if not positive:
            return Outcome.WRONG_AUTO
        if decision.entry_id == case.expect:
            return Outcome.CORRECT_AUTO
        chosen, wanted = intent_of.get(decision.entry_id), intent_of.get(case.expect)
        if chosen is not None and chosen == wanted:
            return Outcome.WRONG_ENTRY_SAME_INTENT
        return Outcome.WRONG_AUTO
    if decision.band is Band.SUGGEST:
        if not positive:
            return Outcome.NEGATIVE_SUGGEST
        return Outcome.SUGGEST_HIT if case.expect in decision.offered else Outcome.SUGGEST_MISS
    return Outcome.FALL_THROUGH_MISS if positive else Outcome.NEGATIVE_FALL_THROUGH


def _metrics(results: Sequence[CaseResult]) -> Metrics:
    count = Counter(r.outcome for r in results)
    bands = Counter(r.decision.band for r in results)
    positives = [r for r in results if r.top1_correct is not None]
    auto, suggest_hit = bands[Band.AUTO], count[Outcome.SUGGEST_HIT]
    return Metrics(
        n=len(results),
        positives=len(positives),
        top1_accuracy=_ratio(sum(1 for r in positives if r.top1_correct), len(positives)),
        auto=auto,
        suggest=bands[Band.SUGGEST],
        fall_through=bands[Band.FALL_THROUGH],
        auto_correct=count[Outcome.CORRECT_AUTO],
        wrong_auto=count[Outcome.WRONG_AUTO],
        wrong_entry_same_intent=count[Outcome.WRONG_ENTRY_SAME_INTENT],
        suggest_hit=suggest_hit,
        positive_fall_through=count[Outcome.FALL_THROUGH_MISS],
        fall_through_rate=_ratio(bands[Band.FALL_THROUGH], len(results)),
        auto_precision=_ratio(count[Outcome.CORRECT_AUTO], auto),
        assisted_coverage=_ratio(count[Outcome.CORRECT_AUTO] + suggest_hit, len(positives)),
    )


def evaluate(
    matcher: RequestMatcher,
    catalog: Catalog,
    labeled: LabeledSet,
    thresholds: Thresholds,
    *,
    split: Split | None = None,
    label: str | None = None,
) -> Report:
    intent_of = {entry.id: entry.intent for entry in catalog.entries}
    results: list[CaseResult] = []
    for case in labeled.cases:
        if split is not None and case.split is not split:
            continue
        visible = {entry.id for entry in catalog.visible_to(case.audience)}
        error = False
        try:
            matches: list[Match] = list(matcher.match(case.text, case.audience))
        except Exception:  # any matcher failure falls through, never routes
            matches, error = [], True
        decision = decide(matches, thresholds)
        top1: bool | None = None
        if case.expect != NONE:
            ranked = sorted(matches, key=lambda m: (-m.score, m.entry_id))
            top1 = bool(ranked) and ranked[0].entry_id == case.expect
        results.append(CaseResult(
            case=case,
            decision=decision,
            outcome=_classify(case, decision, intent_of),
            top1_correct=top1,
            visibility_violation=any(m.entry_id not in visible for m in matches),
            error=error,
        ))

    kinds = sorted({r.case.kind for r in results}, key=lambda k: k.value)
    return Report(
        label=label or type(matcher).__name__,
        split=split,
        thresholds=thresholds,
        results=tuple(results),
        overall=_metrics(results),
        by_kind={k: _metrics([r for r in results if r.case.kind is k]) for k in kinds},
        by_band=dict(Counter(r.decision.band for r in results)),
        matcher_errors=sum(1 for r in results if r.error),
        visibility_violations=sum(1 for r in results if r.visibility_violation),
    )


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def format_report(report: Report, label: str | None = None) -> str:
    o, t = report.overall, report.thresholds
    split = report.split.value if report.split else "all"
    verdict = "PASS" if report.passed else "FAIL"
    lines = [
        f"# Request catalog evaluation: {label or report.label}",
        "",
        f"split: {split} | cases: {o.n} | t_high={t.t_high:g} t_low={t.t_low:g} margin={t.margin:g}",
        "",
        f"GATE: {verdict} (wrong auto-routes: {o.wrong_auto}, "
        f"visibility violations: {report.visibility_violations}, matcher errors: {report.matcher_errors})",
        "",
        "| metric | value |",
        "|---|---|",
        f"| top-1 accuracy on positives (ignores thresholds) | {_pct(o.top1_accuracy)} ({o.positives} positives) |",
        f"| auto-routed | {o.auto} (precision {_pct(o.auto_precision)}) |",
        f"| suggested | {o.suggest} |",
        f"| fell through to the model | {o.fall_through} ({_pct(o.fall_through_rate)}) |",
        f"| positives answered without a model call | {_pct(o.assisted_coverage)} |",
        f"| wrong entry, same intent (not a gate failure) | {o.wrong_entry_same_intent} |",
        f"| positives that fell through | {o.positive_fall_through} |",
        "",
        "| kind | cases | auto | suggest | fall-through | wrong auto | top-1 |",
        "|---|---|---|---|---|---|---|",
    ]
    for kind, m in report.by_kind.items():
        lines.append(
            f"| {kind.value} | {m.n} | {m.auto} | {m.suggest} | {m.fall_through} "
            f"| {m.wrong_auto} | {_pct(m.top1_accuracy)} |"
        )
    flagged = [
        r for r in report.results
        if r.outcome in (Outcome.WRONG_AUTO, Outcome.WRONG_ENTRY_SAME_INTENT) or r.visibility_violation
    ]
    if flagged:
        lines += ["", "## Cases to look at", ""]
        for r in flagged:
            top = r.decision.top
            lines.append(
                f"- {r.outcome.value}{' + visibility violation' if r.visibility_violation else ''} "
                f"{r.case.id} ({r.case.kind.value}, {r.case.audience.value}): {r.case.text!r} "
                f"expected {r.case.expect}, "
                f"got {r.decision.entry_id or '-'}"
                f"{f' ({top.score:g})' if top else ''}"
            )
    return "\n".join(lines) + "\n"


def _import_factory(spec: str, parser: argparse.ArgumentParser) -> Callable[[Catalog], RequestMatcher]:
    module_name, colon, attribute = spec.partition(":")
    if not colon or not module_name or not attribute:
        parser.error("--matcher must look like package.module:factory")
    try:
        factory = getattr(importlib.import_module(module_name), attribute)
    except (ImportError, AttributeError) as error:
        parser.error(f"cannot import matcher {spec!r}: {error}")
    if not callable(factory):
        parser.error(f"matcher {spec!r} is not callable")
    return factory


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate a request matcher against the labeled set.")
    parser.add_argument("--matcher", required=True, help="module:factory; factory(catalog) -> RequestMatcher")
    parser.add_argument("--t-high", type=float, required=True)
    parser.add_argument("--t-low", type=float, required=True)
    parser.add_argument("--margin", type=float, required=True)
    parser.add_argument("--split", choices=["dev", "holdout", "all"], default="dev",
                        help="thresholds are chosen on dev; holdout is reported, never tuned on")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG_PATH)
    parser.add_argument("--labeled", type=Path, default=DEFAULT_LABELED_PATH)
    args = parser.parse_args(argv)

    try:
        thresholds = Thresholds(t_high=args.t_high, t_low=args.t_low, margin=args.margin)
    except ValidationError as error:
        parser.error(str(error))
    factory = _import_factory(args.matcher, parser)
    try:
        catalog = load_catalog(args.catalog)
        labeled = load_labeled_set(args.labeled, catalog)
    except (CatalogError, LabeledSetError) as error:
        parser.error(str(error))

    report = evaluate(
        factory(catalog), catalog, labeled, thresholds,
        split=None if args.split == "all" else Split(args.split), label=args.matcher,
    )
    print(format_report(report))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
