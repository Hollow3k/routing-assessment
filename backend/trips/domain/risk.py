"""The brief's risk table and load rules."""

from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    LOW = 1
    MODERATE = 2
    HIGH = 3
    SEVERE = 4
    NO_TRAVEL = 5

    @property
    def key(self):
        return self.name.lower()

    @property
    def label(self):
        return self.name.replace("_", " ").title()


# Lowest value of Moderate, High and Severe, then the No Travel limit.
# A value shared by two ranges belongs to the higher one.
WIND_LIMITS = (25, 35, 45, 55)
RAIN_LIMITS = (0.10, 0.25, 0.50, 1.00)
SNOW_LIMITS = (0.5, 1.0, 2.0, 3.0)

HEAVY_LOAD_LB = 30_000
VERY_HEAVY_LOAD_LB = 40_000
UNITS = {"wind": "mph", "rain": "in/hr", "snow": "in/hr"}


@dataclass(frozen=True)
class Finding:
    """One condition that is worse than Low."""

    condition: str
    value: float
    level: Level
    base_level: Level
    load_limit: int | None = None  # set when the load raised the level

    @property
    def reason(self):
        amount = f"{self.value:g} {UNITS[self.condition]} {self.condition}"
        if self.load_limit:
            return (
                f"{amount} is {self.base_level.label}, raised to {self.level.label} "
                f"because the load is over {self.load_limit:,} lb"
            )
        return f"{amount} is {self.level.label}"


def wind_level(mph):
    return Level(1 + sum(mph >= limit for limit in WIND_LIMITS))


def _precipitation_level(amount, limits):
    # No Travel starts strictly above the last limit ("> 1.00", "> 3.0" in the brief).
    *lower, no_travel = limits
    if amount > no_travel:
        return Level.NO_TRAVEL
    return Level(1 + sum(amount >= limit for limit in lower))


def rain_level(amount):
    return _precipitation_level(amount, RAIN_LIMITS)


def snow_level(amount):
    return _precipitation_level(amount, SNOW_LIMITS)


def wind_level_for_load(mph, load_lb):
    """Returns (level, load limit that raised it or None)."""
    level = wind_level(mph)
    if level is Level.SEVERE and load_lb > HEAVY_LOAD_LB:
        return Level.NO_TRAVEL, HEAVY_LOAD_LB
    if level is Level.HIGH and load_lb > VERY_HEAVY_LOAD_LB:
        return Level.SEVERE, VERY_HEAVY_LOAD_LB
    return level, None


def assess(weather, load_lb):
    """Every problem at a checkpoint, worst first. Missing values are skipped."""
    findings = []
    if weather.wind is not None:
        level, limit = wind_level_for_load(weather.wind, load_lb)
        findings.append(Finding("wind", weather.wind, level, wind_level(weather.wind), limit))
    if weather.rain is not None:
        level = rain_level(weather.rain)
        findings.append(Finding("rain", weather.rain, level, level))
    if weather.snow is not None:
        level = snow_level(weather.snow)
        findings.append(Finding("snow", weather.snow, level, level))
    return sorted((f for f in findings if f.level > Level.LOW), key=lambda f: -f.level)


def overall_level(weather, findings):
    """Worst level at a checkpoint, or None (unknown) if a gap could hide something.

    Missing data never counts as Low, but a known problem is still reported.
    """
    if findings:
        return findings[0].level
    return Level.LOW if weather.complete else None


def intensity(weather, load_lb):
    """Continuous 0-1 version of the risk level, for smooth heatmap colours."""
    scores = []
    for value, limits in (
        (weather.wind, WIND_LIMITS),
        (weather.rain, RAIN_LIMITS),
        (weather.snow, SNOW_LIMITS),
    ):
        if value is not None:
            scores.append(_position(value, limits))
    if not scores:
        return None
    if weather.wind is not None:
        level, limit = wind_level_for_load(weather.wind, load_lb)
        if limit:
            scores.append(float(level - 1))
    return round(min(max(scores) / 4, 1.0), 3)


def _position(value, limits):
    previous = 0.0
    for i, limit in enumerate(limits):
        if value < limit:
            return i + (value - previous) / (limit - previous)
        previous = limit
    return float(len(limits))
