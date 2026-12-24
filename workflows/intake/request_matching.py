"""Matcher boundary and confidence bands for the request catalog.

See openspec/changes/build-intake-request-catalog/design.md. A matcher
returns scored catalog entries for a request, already restricted to the
caller's audience. `decide` turns those scores into one of three bands and is
the only place that does, so the evaluation script and intake wiring cannot
disagree. A match suggests an intent; it never decides a route.
"""
from enum import Enum
from typing import Protocol, Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator

from workflows.intake.request_catalog import Audience

MAX_OFFERS = 3
# Scores are compared to thresholds with a tiny tolerance so a margin that is
# met exactly is not lost to floating-point error (0.9 - 0.8 < 0.1).
_EPSILON = 1e-9


class Match(BaseModel):
    """A catalog entry and a similarity score in [0, 1]."""

    model_config = ConfigDict(frozen=True)

    entry_id: str
    score: float = Field(ge=0.0, le=1.0)


class RequestMatcher(Protocol):
    def match(self, text: str, audience: Audience) -> list[Match]:
        """Scored entries visible to `audience`, in any order. Never entries
        the audience may not see: restriction happens before scoring."""
        ...


class Band(str, Enum):
    AUTO = "auto"
    SUGGEST = "suggest"
    FALL_THROUGH = "fall_through"


class Thresholds(BaseModel):
    model_config = ConfigDict(frozen=True)

    t_high: float = Field(ge=0.0, le=1.0)
    t_low: float = Field(ge=0.0, le=1.0)
    margin: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _low_is_not_above_high(self) -> "Thresholds":
        if self.t_low > self.t_high:
            raise ValueError("t_low must not exceed t_high")
        return self


class Decision(BaseModel):
    model_config = ConfigDict(frozen=True)

    band: Band
    entry_id: str | None = None
    offered: tuple[str, ...] = ()
    top: Match | None = None


def decide(matches: Sequence[Match], thresholds: Thresholds) -> Decision:
    ranked = sorted(matches, key=lambda m: (-m.score, m.entry_id))
    if not ranked or ranked[0].score < thresholds.t_low:
        return Decision(band=Band.FALL_THROUGH)

    top = ranked[0]
    if top.score >= thresholds.t_high:
        runner_up = ranked[1].score if len(ranked) > 1 else None
        # A tie is never clear, even with a zero margin.
        clear = runner_up is None or (
            top.score > runner_up and top.score - runner_up >= thresholds.margin - _EPSILON
        )
        if clear:
            return Decision(band=Band.AUTO, entry_id=top.entry_id, top=top)

    offered = tuple(m.entry_id for m in ranked if m.score >= thresholds.t_low)[:MAX_OFFERS]
    return Decision(band=Band.SUGGEST, offered=offered, top=top)
