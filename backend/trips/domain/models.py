"""Plain data shared by the rules. Nothing here knows about Django or the network."""

from array import array
from bisect import bisect_left, bisect_right
from dataclasses import dataclass


@dataclass
class Route:
    """A drivable path. The four arrays are parallel: position, miles so far, seconds so far."""

    id: str
    source: str  # "tomtom", "avoidance" or "detour"
    miles: float
    seconds: int
    lats: array
    lons: array
    mile_marks: array
    second_marks: array

    def at(self, mile):
        """Interpolated (lat, lon, seconds from departure) at a distance along the route."""
        marks = self.mile_marks
        i = min(max(bisect_right(marks, mile), 1), len(marks) - 1)
        span = marks[i] - marks[i - 1]
        t = min(max((mile - marks[i - 1]) / span, 0.0), 1.0) if span > 0 else 0.0

        def mix(values):
            return values[i - 1] + (values[i] - values[i - 1]) * t

        return mix(self.lats), mix(self.lons), mix(self.second_marks)

    def slice(self, start_mile, end_mile):
        """(lat, lon) points between two distances, including both interpolated ends."""
        lo = bisect_right(self.mile_marks, start_mile)
        hi = bisect_left(self.mile_marks, end_mile)
        middle = [(self.lats[i], self.lons[i]) for i in range(lo, hi)]
        return [self.at(start_mile)[:2], *middle, self.at(end_mile)[:2]]


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    lat: float
    lon: float
    seconds: float  # drive time from departure
    start_mile: float  # the stretch of road this checkpoint speaks for
    end_mile: float

    @property
    def miles_covered(self):
        return self.end_mile - self.start_mile


@dataclass(frozen=True)
class Weather:
    """Conditions at one place and time. None means the forecast is missing."""

    wind: float | None  # mph, sustained
    gust: float | None  # mph, display only
    rain: float | None  # in/hr
    snow: float | None  # in/hr

    @property
    def complete(self):
        return None not in (self.wind, self.rain, self.snow)


@dataclass(frozen=True)
class WeatherSeries:
    """Hourly forecast for one place. Index 0 is the start of the trip's weather window."""

    wind: tuple
    gust: tuple
    rain: tuple
    snow: tuple

    def at(self, seconds):
        hour, total = wind_hour(seconds), precipitation_hour(seconds)
        return Weather(
            wind=value_at(self.wind, hour),
            gust=value_at(self.gust, total),
            rain=value_at(self.rain, total),
            snow=value_at(self.snow, total),
        )


def wind_hour(seconds):
    """Wind is an instantaneous reading, so use the nearest hour."""
    return int((seconds + 1800) // 3600)


def precipitation_hour(seconds):
    """Rain, snow and gusts describe the hour that just ended.

    A truck arriving at 2:20 is in the 2:00-3:00 hour, which is reported at 3:00.
    """
    return int(seconds // 3600) + 1


def value_at(values, index):
    return values[index] if 0 <= index < len(values) else None
