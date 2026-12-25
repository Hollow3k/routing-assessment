from django.test import SimpleTestCase

from trips.domain.models import Weather
from trips.domain.risk import (
    Level,
    assess,
    intensity,
    overall_level,
    rain_level,
    snow_level,
    wind_level,
    wind_level_for_load,
)

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = Level


class ThresholdTests(SimpleTestCase):
    def check(self, function, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(function(value), expected)

    def test_wind(self):
        self.check(
            wind_level,
            [(0, LOW), (24.9, LOW), (25, MODERATE), (34.9, MODERATE), (35, HIGH), (44.9, HIGH),
             (45, SEVERE), (54.9, SEVERE), (55, NO_TRAVEL), (90, NO_TRAVEL)],
        )  # fmt: skip

    def test_rain(self):
        self.check(
            rain_level,
            [(0, LOW), (0.099, LOW), (0.10, MODERATE), (0.249, MODERATE), (0.25, HIGH),
             (0.50, SEVERE), (1.00, SEVERE), (1.001, NO_TRAVEL)],
        )  # fmt: skip

    def test_snow(self):
        self.check(
            snow_level,
            [(0, LOW), (0.49, LOW), (0.5, MODERATE), (1.0, HIGH), (2.0, SEVERE), (3.0, SEVERE),
             (3.01, NO_TRAVEL)],
        )  # fmt: skip


class LoadRuleTests(SimpleTestCase):
    def test_load_limits_are_exclusive(self):
        cases = [
            (45, 30_000, SEVERE),
            (45, 30_001, NO_TRAVEL),
            (54.9, 45_000, NO_TRAVEL),
            (35, 40_000, HIGH),
            (35, 40_001, SEVERE),
            (44.9, 40_001, SEVERE),
            (34.9, 45_000, MODERATE),
            (55, 1, NO_TRAVEL),
        ]
        for wind, load, expected in cases:
            with self.subTest(wind=wind, load=load):
                self.assertEqual(wind_level_for_load(wind, load)[0], expected)


class AssessTests(SimpleTestCase):
    def test_lists_every_problem_and_uses_the_worst(self):
        weather = Weather(wind=38, gust=50, rain=0.12, snow=0)
        findings = assess(weather, 42_000)
        self.assertEqual([f.condition for f in findings], ["wind", "rain"])
        self.assertEqual(overall_level(weather, findings), SEVERE)
        self.assertIn("raised to Severe because the load is over 40,000 lb", findings[0].reason)

    def test_missing_weather_is_unknown_not_low(self):
        weather = Weather(wind=5, gust=5, rain=None, snow=0)
        self.assertIsNone(overall_level(weather, assess(weather, 1)))

    def test_intensity_rises_with_risk_and_respects_load(self):
        winds = [0, 20, 30, 40, 50, 60]
        values = [intensity(Weather(w, w, 0, 0), 1) for w in winds]
        self.assertEqual(values, sorted(values))
        self.assertEqual((values[0], values[-1]), (0, 1))
        self.assertEqual(intensity(Weather(46, 46, 0, 0), 31_000), 1)
