"""Scores a whole route for any departure hour.

Risk levels are worked out once per forecast point and hour. Scoring another
departure is then only a table lookup, so checking dozens of times is cheap.
"""

from dataclasses import dataclass

from .models import precipitation_hour, wind_hour
from .risk import Level, rain_level, snow_level, wind_level_for_load

UNKNOWN = 0


@dataclass(frozen=True)
class RouteScore:
    route_id: str
    seconds: int
    severe_miles: float
    high_miles: float
    average_risk: float | None
    worst: Level | None
    complete: bool
    miles_by_level: dict

    @property
    def status(self):
        if self.worst is Level.NO_TRAVEL:
            return "blocked"
        if not self.complete:
            return "incomplete"
        return "clear" if self.worst is Level.LOW else "caution"

    @property
    def acceptable(self):
        """Fully checked, with no Severe or No Travel weather."""
        return self.complete and self.worst <= Level.HIGH


class RiskTable:
    def __init__(self, load_lb):
        self.load_lb = load_lb
        self._levels = {}

    def add(self, point, series):
        if series is None:
            self._levels[point] = ((), ())
            return
        wind = tuple(
            UNKNOWN if v is None else int(wind_level_for_load(v, self.load_lb)[0])
            for v in series.wind
        )
        precipitation = tuple(
            _combine(rain, snow) for rain, snow in zip(series.rain, series.snow)
        )
        self._levels[point] = (wind, precipitation)

    def levels(self, point):
        return self._levels[point]


def _combine(rain, snow):
    known = [int(rain_level(rain))] if rain is not None else []
    if snow is not None:
        known.append(int(snow_level(snow)))
    worst = max(known, default=UNKNOWN)
    if len(known) == 2 or worst == Level.NO_TRAVEL:
        return worst
    return UNKNOWN


class RouteScorer:
    """`offset` is the seconds between the weather window's start and the chosen departure."""

    def __init__(self, route, checkpoints, points, table, offset):
        self.route = route
        self._rows = []
        for checkpoint, point in zip(checkpoints, points):
            wind, precipitation = table.levels(point)
            seconds = offset + checkpoint.seconds
            self._rows.append(
                (
                    wind,
                    wind_hour(seconds),
                    precipitation,
                    precipitation_hour(seconds),
                    checkpoint.miles_covered,
                )
            )

    def score(self, shift_hours=0):
        miles = [0.0] * 6
        blocked, complete = False, True
        for wind, wi, precipitation, pi, covered in self._rows:
            wi += shift_hours
            pi += shift_hours
            w = wind[wi] if 0 <= wi < len(wind) else UNKNOWN
            p = precipitation[pi] if 0 <= pi < len(precipitation) else UNKNOWN
            level = w if w > p else p
            if level == Level.NO_TRAVEL:
                blocked = True
            if not (w and p):
                complete = False
                if level <= Level.LOW:
                    level = UNKNOWN
            miles[level] += covered

        known = sum(miles[1:])
        present = [level for level in Level if miles[level] > 0]
        worst = Level.NO_TRAVEL if blocked else (max(present) if present else None)
        average = sum(level * miles[level] for level in Level) / known if known else None
        return RouteScore(
            route_id=self.route.id,
            seconds=self.route.seconds,
            severe_miles=round(miles[Level.SEVERE], 3),
            high_miles=round(miles[Level.HIGH], 3),
            average_risk=None if average is None else round(average, 6),
            worst=worst,
            complete=complete,
            miles_by_level={
                "unknown": round(miles[UNKNOWN], 1),
                **{level.key: round(miles[level], 1) for level in Level},
            },
        )
