"""Searches other departure times using forecasts already in hand."""

from dataclasses import dataclass

from .ranking import rank_key
from .scoring import RouteScore


@dataclass(frozen=True)
class Option:
    shift_hours: int
    score: RouteScore


def flexible_shifts(flex_days, flex_hours, earliest_shift):
    """Hour offsets inside the driver's window. The chosen time (0) is always included."""
    shifts = {
        day * 24 + hour
        for day in range(-flex_days, flex_days + 1)
        for hour in range(-flex_hours, flex_hours + 1)
    }
    return sorted(s for s in shifts if s == 0 or s >= earliest_shift)


def best_option(scorers, shifts):
    """Best route and departure together. Ties go to the time closest to the chosen one."""
    options = [
        Option(shift, score)
        for shift in shifts
        for score in (scorer.score(shift) for scorer in scorers)
        if score.status in ("clear", "caution")
    ]
    return min(
        options,
        key=lambda o: (*rank_key(o.score), abs(o.shift_hours), o.shift_hours),
        default=None,
    )


def first_acceptable(scorers, max_wait_hours=48):
    """Soonest later departure with no Severe or No Travel weather on one of these routes."""
    for shift in range(1, max_wait_hours + 1):
        options = [s for s in (scorer.score(shift) for scorer in scorers) if s.acceptable]
        if options:
            return Option(shift, min(options, key=rank_key))
    return None
