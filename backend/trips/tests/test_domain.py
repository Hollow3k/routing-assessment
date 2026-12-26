from itertools import pairwise

from django.test import SimpleTestCase

from trips.domain import avoidance
from trips.domain.departures import best_option, first_acceptable, flexible_shifts
from trips.domain.geo import backtracks, build_route, similarity, simplify
from trips.domain.heatmap import corridor_cells
from trips.domain.problems import group_problems
from trips.domain.ranking import choose_display, rank, recommend
from trips.domain.risk import Level, assess
from trips.domain.sampling import checkpoints_for, choose_grid, snap
from trips.domain.scoring import RouteScore

from .helpers import scorer, series, straight_route


def score(route_id, severe=0, high=0, average=1.0, seconds=100, worst=Level.LOW, complete=True):
    return RouteScore(route_id, seconds, severe, high, average, worst, complete, {})


class SamplingTests(SimpleTestCase):
    def test_spacing_includes_both_ends_and_covers_every_mile(self):
        for spacing in (10, 25, 50):
            checkpoints = checkpoints_for(straight_route(miles=238), spacing)
            self.assertEqual(checkpoints[0].mile, 0)
            self.assertEqual(checkpoints[1].mile, spacing)
            self.assertEqual(checkpoints[-1].mile, 238)
            self.assertAlmostEqual(sum(c.miles_covered for c in checkpoints), 238)
            self.assertTrue(all(c.miles_covered > 0 for c in checkpoints))

    def test_trip_shorter_than_spacing(self):
        checkpoints = checkpoints_for(straight_route(miles=6), 50)
        self.assertEqual([c.mile for c in checkpoints], [0, 6])

    def test_eta_uses_the_routing_services_progress(self):
        # The first half of the road takes three quarters of the time.
        points = [(35, -100 + i / 100) for i in range(101)]
        route = build_route(points, 100, 8000, progress=[(50, 6000)])
        self.assertAlmostEqual(route.at(50)[2], 6000, delta=1)
        self.assertAlmostEqual(route.at(25)[2], 3000, delta=70)

    def test_grid_grows_to_fit_the_budget(self):
        points = [(35, -100 + i / 10) for i in range(200)]
        grid = choose_grid(points, 50)
        self.assertLessEqual(len({snap(*p, grid) for p in points}), 50)
        self.assertEqual(choose_grid(points[:10], 50), 0.05)


class TimingTests(SimpleTestCase):
    def test_wind_uses_nearest_hour_and_rain_the_hour_in_progress(self):
        weather = series(wind_at={2: 30, 3: 60}, rain_at={3: 0.3})
        at_220 = weather.at(2 * 3600 + 20 * 60)
        self.assertEqual((at_220.wind, at_220.rain), (30, 0.3))
        self.assertEqual(weather.at(2 * 3600 + 40 * 60).wind, 60)

    def test_scorer_agrees_with_checkpoint_details_at_every_shift(self):
        route = straight_route(miles=100, hours=2.5)
        checkpoints = checkpoints_for(route, 25)
        weather = [
            series(wind_at={i + 2: 50, i + 5: 36}, rain_at={i + 7: 0.6}) for i in range(5)
        ]
        subject = scorer(route, checkpoints, weather, offset=1234)
        for shift in range(12):
            worst = Level.LOW
            for checkpoint, one in zip(checkpoints, weather):
                found = assess(one.at(1234 + checkpoint.seconds + shift * 3600), 20_000)
                worst = max([worst, *(f.level for f in found)])
            self.assertEqual(subject.score(shift).worst, worst)

    def test_hours_outside_the_forecast_are_unknown(self):
        route = straight_route()
        checkpoints = checkpoints_for(route, 50)
        subject = scorer(route, checkpoints, [series(hours=5)] * 3)
        self.assertEqual(subject.score(0).status, "clear")
        self.assertEqual(subject.score(10).status, "incomplete")
        self.assertEqual(subject.score(-10).status, "incomplete")

    def test_known_no_travel_wins_over_missing_data(self):
        route = straight_route()
        checkpoints = checkpoints_for(route, 50)
        subject = scorer(route, checkpoints, [series(), None, series(wind=60)])
        self.assertEqual(subject.score().status, "blocked")


class RankingTests(SimpleTestCase):
    def test_priority_order(self):
        better_to_worse = [
            score("fast clear", seconds=100),
            score("slow clear", seconds=900),
            score("higher average", average=1.2, seconds=50, worst=Level.MODERATE),
            score("some high", high=5, average=1.1, seconds=40, worst=Level.HIGH),
            score("some severe", severe=1, average=1.0, seconds=30, worst=Level.SEVERE),
            score("unchecked", seconds=20, worst=None, complete=False),
            score("blocked", seconds=10, worst=Level.NO_TRAVEL),
        ]
        ranked = rank(reversed(better_to_worse))
        self.assertEqual([s.route_id for s in ranked], [s.route_id for s in better_to_worse])

    def test_trivial_risk_difference_does_not_cost_hours(self):
        slow = score("slow", average=1.019, seconds=900, worst=Level.MODERATE)
        fast = score("fast", average=1.022, seconds=500, worst=Level.MODERATE)
        clear = score("clear", average=1.0, seconds=950)
        self.assertEqual(recommend([slow, fast]).route_id, "fast")
        self.assertEqual(recommend([slow, fast, clear]).route_id, "clear")

    def test_very_slow_routes_are_shown_only_as_a_last_resort(self):
        routes = [
            straight_route("fast", hours=2),
            straight_route("very slow", hours=5, bend=0.5),
            straight_route("riskier", hours=2.5, bend=-0.5),
        ]
        scores = [
            score(r.id, seconds=r.seconds, average=1.5 if r.id == "riskier" else 1.0,
                  worst=Level.MODERATE if r.id == "riskier" else Level.LOW)
            for r in routes
        ]  # fmt: skip
        self.assertEqual(choose_display(routes, scores, ["fast"], 2), ["fast", "riskier"])
        self.assertEqual(len(choose_display(routes, scores, ["fast"])), 3)

    def test_no_recommendation_when_all_blocked(self):
        blocked = [score("a", worst=Level.NO_TRAVEL), score("b", worst=Level.NO_TRAVEL)]
        self.assertIsNone(recommend(blocked))

    def test_display_prefers_different_routes_but_keeps_required_ones(self):
        routes = [
            straight_route("fast"),
            straight_route("copy", hours=2.1),
            straight_route("north", hours=2.5, bend=0.5),
            straight_route("south", hours=2.6, bend=-0.5),
        ]
        scores = [score(r.id, seconds=r.seconds) for r in routes]
        self.assertEqual(choose_display(routes, scores, ["fast"]), ["fast", "north", "south"])
        self.assertEqual(choose_display(routes, scores, ["fast", "copy"]), ["fast", "copy", "north"])
        self.assertEqual(choose_display(routes[:2], scores[:2], ["fast"]), ["fast", "copy"])


class DepartureTests(SimpleTestCase):
    def setUp(self):
        self.fast = straight_route("fast", hours=1)
        self.slow = straight_route("slow", hours=3, bend=0.5)

    def scorers(self, fast_weather, slow_weather):
        return [
            scorer(route, checkpoints_for(route, 50), [weather] * 3, offset=48 * 3600)
            for route, weather in ((self.fast, fast_weather), (self.slow, slow_weather))
        ]

    def test_flexible_shifts(self):
        self.assertEqual(flexible_shifts(0, 0, -100), [0])
        self.assertEqual(len(flexible_shifts(1, 2, -100)), 15)
        self.assertEqual(len(flexible_shifts(2, 4, -100)), 45)
        self.assertEqual(flexible_shifts(1, 0, -5), [0, 24])

    def test_window_finds_the_fast_route_when_it_clears(self):
        storm = series(wind_at={h: 60 for h in range(40, 60)})
        scorers = self.scorers(storm, series())
        self.assertEqual(best_option(scorers, [0]).score.route_id, "slow")
        best = best_option(scorers, [0, 22, 23, 24])
        self.assertEqual((best.score.route_id, best.shift_hours), ("fast", 22))

    def test_ties_go_to_the_chosen_time(self):
        best = best_option(self.scorers(series(), series()), [-24, -1, 0, 1, 24])
        self.assertEqual((best.score.route_id, best.shift_hours), ("fast", 0))

    def test_first_acceptable_is_the_soonest(self):
        storm = series(wind_at={h: 60 for h in range(40, 55)})
        self.assertEqual(first_acceptable(self.scorers(storm, storm)).shift_hours, 7)
        always = series(wind=60)
        self.assertIsNone(first_acceptable(self.scorers(always, always)))


class ProblemTests(SimpleTestCase):
    def test_neighbours_are_joined_and_gaps_split(self):
        checkpoints = checkpoints_for(straight_route(miles=100), 25)
        winds = [36, 42, 5, 38, 5]
        findings = [assess(series(wind=w).at(0), 1) for w in winds]
        problems = group_problems(checkpoints, findings)
        self.assertEqual([(p.start.mile, p.end.mile) for p in problems], [(0, 25), (75, 75)])
        self.assertEqual(problems[0].worst.value, 42)


class GeometryTests(SimpleTestCase):
    def test_similarity(self):
        a, b = straight_route(), straight_route(bend=0.5)
        self.assertEqual(similarity(a, a), 1)
        self.assertLess(similarity(a, b), 0.5)

    def test_backtracking_is_detected(self):
        out = [(35, -100 + i / 100) for i in range(101)]
        spur = [(35 + i / 100, -99.5) for i in range(41)]
        path = out[:51] + spur + spur[::-1] + out[51:]
        self.assertTrue(backtracks(build_route(path, 110, 7200)))
        self.assertFalse(backtracks(build_route(out, 57, 3600)))

    def test_simplify_keeps_shape(self):
        line = [(35, -100 + i / 100) for i in range(50)]
        self.assertEqual(len(simplify(line, 0.05)), 2)
        self.assertIn((36, -99.8), simplify([(35, -100), (36, -99.8), (35, -99.6)], 0.05))

    def test_boxes_cover_the_storm_but_not_the_ends(self):
        route = straight_route(miles=300)
        checkpoints = checkpoints_for(route, 25)
        levels = [Level.SEVERE if 100 <= c.mile <= 200 else Level.LOW for c in checkpoints]
        boxes = avoidance.boxes_for(route, checkpoints, levels)
        self.assertGreater(len(boxes), 1)  # long storms are split
        for mile in range(90, 211, 5):
            self.assertTrue(any(box.contains(*route.at(mile)[:2]) for box in boxes))
        everywhere = avoidance.boxes_for(route, checkpoints[:1], [Level.NO_TRAVEL])
        self.assertEqual(everywhere, [])

    def test_detour_points_sit_on_opposite_sides(self):
        left, right = avoidance.detour_points(straight_route(), 0.12)
        self.assertGreater(left[0], 35)
        self.assertLess(right[0], 35)

    def test_heatmap_stays_within_budget(self):
        for miles in (20, 240, 2800):
            cells, _ = corridor_cells([straight_route(miles=miles)], 160)
            self.assertTrue(0 < len(cells) <= 160)

    def test_heatmap_has_the_four_nearest_cells_all_along_a_long_route(self):
        route = straight_route(miles=2800)
        cells, size = corridor_cells([route], 100)
        self.assertGreater(size, 30)
        lon_step = min(b - a for a, b in pairwise(sorted({lon for _, lon in cells})))
        for mile in range(0, 2800, 50):
            lat, lon, _ = route.at(mile)
            near = [
                c for c in cells if abs(c[0] - lat) < size / 69 and abs(c[1] - lon) < lon_step
            ]
            self.assertGreaterEqual(len(near), 4, mile)
