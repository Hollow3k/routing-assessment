import json
from datetime import timedelta
from unittest.mock import patch

import requests
from django.core.cache import caches
from django.test import TestCase, override_settings
from django.utils import timezone

from trips.errors import ServiceError, TripError

from .helpers import series, straight_route

LAT = 35.0
MILES = 200


@override_settings(TOMTOM_API_KEY="secret-key")
class TripApiTests(TestCase):
    """Full trips with fake routes and weather. `self.weather` maps a place to a forecast."""

    def setUp(self):
        caches["trips"].clear()
        caches["default"].clear()
        self.weather = lambda lat, lon: series()
        self.around = []  # what the routing service returns when asked to avoid an area
        self.calls = []
        self.departure = (timezone.now() + timedelta(days=3)).replace(
            minute=0, second=0, microsecond=0
        )
        for target, replacement in (
            ("trips.clients.tomtom.truck_routes", self.fake_routes),
            ("trips.clients.open_meteo.forecasts", self.fake_forecasts),
        ):
            patcher = patch(target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fake_routes(self, *args, avoid=(), via=None, extra=4):
        self.calls.append("avoid" if avoid else "via" if via else "plain")
        if avoid:
            result = self.around
            if callable(result):
                result = result()
            if isinstance(result, Exception):
                raise result
            return result
        return [
            straight_route(miles=MILES, hours=3),
            straight_route(miles=MILES + 20, hours=4, bend=0.8),
            straight_route(miles=MILES + 20, hours=5, bend=-0.8),
        ]

    def fake_forecasts(self, points, first_day, last_day):
        return {point: self.weather(*point) for point in points}

    def plan(self, expected=200, **changes):
        body = {
            "origin": {"label": "A", "lat": LAT, "lon": -100},
            "destination": {"label": "B", "lat": LAT, "lon": -96.47},
            "departure": self.departure.isoformat(),
            "load_weight_lb": 42_000,
            **changes,
        }
        response = self.client.post("/api/trips", body, content_type="application/json")
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def test_calm_weather_recommends_the_fastest(self):
        trip = self.plan()
        self.assertEqual(trip["outcome"], "recommended")
        self.assertEqual(trip["recommended_route_id"], trip["fastest_route_id"])
        self.assertEqual(len(trip["routes"]), 3)
        self.assertEqual({r["status"] for r in trip["routes"]}, {"clear"})
        self.assertEqual(self.calls, ["plain"])

    def test_storm_on_fastest_uses_a_route_around_it(self):
        self.weather = lambda lat, lon: series(
            wind=60 if abs(lat - LAT) < 0.15 and -98.8 < lon < -97.6 else 5
        )
        self.around = [straight_route(miles=205, hours=3.2, bend=0.4, source="avoidance")]
        trip = self.plan()
        shown = {route["id"]: route for route in trip["routes"]}
        self.assertEqual(shown[trip["recommended_route_id"]]["source"], "avoidance")
        self.assertEqual(shown[trip["fastest_route_id"]]["status"], "blocked")
        problem = shown[trip["fastest_route_id"]]["problems"][0]
        self.assertEqual((problem["level"], problem["condition"]), ("no_travel", "wind"))
        self.assertEqual(self.calls, ["plain", "avoid"])

    def test_everything_blocked_stops_after_two_rounds_and_suggests_a_time(self):
        clears = int((self.departure - self.departure.replace(hour=0)).total_seconds() // 3600) + 10
        bends = iter((0.4, -0.4, 0.6, -0.6))
        self.around = lambda: [straight_route(miles=205, hours=3.5, bend=next(bends))]
        self.weather = lambda lat, lon: series(
            wind_at={h: 60 for h in range(clears)} if -99 < lon < -97.4 else {}
        )
        trip = self.plan()
        self.assertEqual(trip["outcome"], "no_safe_route")
        self.assertIsNone(trip["recommended_route_id"])
        self.assertEqual(self.calls, ["plain", "avoid", "avoid"])
        self.assertTrue(0 < trip["next_safe_departure"]["shift_hours"] <= 10)
        self.assertEqual(trip["wait_for_fastest"]["route_id"], trip["fastest_route_id"])

    def test_failed_avoidance_still_answers(self):
        self.weather = lambda lat, lon: series(wind=60 if -98.8 < lon < -97.6 else 5)
        for failure, warned in ((TripError("no_route", "x"), 0), (ServiceError("down", "x"), 1)):
            caches["trips"].clear()
            self.around = failure
            trip = self.plan()
            self.assertEqual(trip["outcome"], "no_safe_route")
            self.assertEqual(len(trip["warnings"]), warned)

    def test_flexibility_keeps_the_chosen_time_visible(self):
        day_start = self.departure.replace(hour=0) - timedelta(days=1)
        start = int((self.departure - day_start).total_seconds() // 3600)
        self.weather = lambda lat, lon: series(
            wind_at={h: 60 for h in range(start - 6, start + 12)} if abs(lat - LAT) < 0.15 else {}
        )
        self.around = TripError("no_route", "x")
        trip = self.plan(flex_days=1)
        self.assertNotEqual(trip["recommended_route_id"], trip["fastest_route_id"])
        self.assertEqual(trip["best_option"]["route_id"], trip["fastest_route_id"])
        self.assertEqual(abs(trip["best_option"]["shift_hours"]), 24)

    def test_missing_weather_is_flagged_not_called_safe(self):
        self.weather = lambda lat, lon: None
        trip = self.plan()
        self.assertEqual({r["status"] for r in trip["routes"]}, {"incomplete"})
        self.assertEqual(trip["routes"][0]["checkpoints"][0]["level"], "unknown")
        self.assertIn("not fully checked", trip["warnings"][0])

    def test_new_spacing_and_heatmap_do_not_request_routes_again(self):
        trip = self.plan(spacing_miles=50)
        finer = self.client.get(f"/api/trips/{trip['id']}?spacing=10").json()
        count = lambda t: len(t["routes"][0]["checkpoints"])  # noqa: E731
        self.assertGreater(count(finer), count(trip))
        heat = self.client.get(f"/api/trips/{trip['id']}/heatmap").json()
        self.assertEqual(len(heat["times"]), 49)
        self.assertTrue(all(len(cell["intensity"]) == 49 for cell in heat["cells"]))
        hours = self.client.get(f"/api/trips/{trip['id']}/departures").json()["departures"]
        self.assertEqual(len(hours), 49)
        self.plan(spacing_miles=50)
        self.assertEqual(self.calls, ["plain"])

    def test_weather_that_arrives_late_completes_the_trip(self):
        self.weather = lambda lat, lon: None
        first = self.plan()
        self.assertEqual(first["routes"][0]["status"], "incomplete")
        self.assertGreater(first["retry_after_seconds"], 0)
        heat = self.client.get(f"/api/trips/{first['id']}/heatmap").json()
        self.assertGreater(heat["retry_after_seconds"], 0)

        # The late forecast shows a storm, so the search for a way around it runs now.
        self.weather = lambda lat, lon: series(
            wind=60 if abs(lat - LAT) < 0.15 and -98.8 < lon < -97.6 else 5
        )
        later = self.client.get(f"/api/trips/{first['id']}").json()
        self.assertIsNone(later["retry_after_seconds"])
        self.assertIn("avoid", self.calls)
        self.assertNotEqual(later["recommended_route_id"], later["fastest_route_id"])

    def test_widest_flexibility_finds_a_calm_time_days_later(self):
        self.weather = lambda lat, lon: series(wind_at={hour: 60 for hour in range(24 * 6)})
        trip = self.plan(flex_days=7, flex_hours=12)
        self.assertEqual(trip["outcome"], "no_safe_route")
        self.assertEqual(trip["flexibility"], {"days": 7, "hours": 12})
        self.assertEqual(trip["best_option"]["status"], "clear")
        self.assertGreater(trip["best_option"]["shift_hours"], 48)

    def test_local_departure_time_is_read_at_the_origin(self):
        local = (timezone.now() + timedelta(days=3)).strftime("%Y-%m-%dT08:00")
        trip = self.plan(departure=local)
        self.assertRegex(trip["departure"], r"T1[34]:00:00Z$")  # 8:00 in Chicago

    def test_rejects_bad_input(self):
        soon = timezone.now()
        same = {"label": "A", "lat": LAT, "lon": -100}
        cases = [
            ({"load_weight_lb": 0}, "invalid_input"),
            ({"load_weight_lb": 45_001}, "invalid_input"),
            ({"spacing_miles": 15}, "invalid_input"),
            ({"flex_days": 8}, "invalid_input"),
            ({"flex_hours": 13}, "invalid_input"),
            ({"departure": "tomorrow"}, "invalid_input"),
            ({"departure": (soon - timedelta(hours=1)).isoformat()}, "departure_past"),
            ({"departure": (soon + timedelta(days=20)).isoformat()}, "beyond_forecast"),
            ({"destination": same}, "same_place"),
        ]
        for change, code in cases:
            with self.subTest(change=change):
                self.assertEqual(self.plan(expected=400, **change)["error"]["code"], code)
        self.assertEqual(self.client.get("/api/trips/unknown").status_code, 404)


@override_settings(TOMTOM_API_KEY="secret-key")
class ClientTests(TestCase):
    def test_api_key_never_reaches_an_error(self):
        from trips.clients import tomtom

        failure = requests.ConnectionError("https://api.tomtom.com/?key=secret-key")
        with patch("trips.clients.http._session.request", side_effect=failure):
            with self.assertRaises(ServiceError) as caught:
                tomtom.truck_routes((35, -100), (35, -96), 1000, timezone.now())
        self.assertNotIn("secret-key", caught.exception.message)
        self.assertIsNone(caught.exception.__cause__)

    def test_rate_limit_pauses_weather_requests(self):
        from datetime import date

        from trips.clients import open_meteo

        caches["default"].clear()
        self.addCleanup(caches["default"].clear)
        limited = requests.Response()
        limited.status_code = 429
        limited.headers["Retry-After"] = "40"
        day = date(2027, 1, 5)
        with patch("trips.clients.http._session.request", return_value=limited) as request:
            self.assertEqual(open_meteo.forecasts([(35, -100)], day, day), {(35, -100): None})
            open_meteo.forecasts([(35, -100)], day, day)
        self.assertEqual(request.call_count, 1)
        self.assertAlmostEqual(open_meteo.retry_after(), 41, delta=2)

        limited.headers["Retry-After"] = "1800"
        caches["default"].clear()
        with patch("trips.clients.http._session.request", return_value=limited):
            open_meteo.forecasts([(35, -100)], day, day)
        self.assertIsNone(open_meteo.retry_after())

    def test_place_search_includes_the_time_zone(self):
        caches["default"].clear()
        found = requests.Response()
        found.status_code = 200
        found._content = (
            b'{"features": [{"properties": {"name": "Denver"},'
            b' "geometry": {"coordinates": [-104.99, 39.74]}}]}'
        )
        with patch("trips.clients.http._session.request", return_value=found):
            places = self.client.get("/api/geocode?q=denver").json()["places"]
        self.assertEqual(places[0]["label"], "Denver")
        self.assertEqual(places[0]["time_zone"], "America/Denver")

    def test_map_click_always_gives_a_place(self):
        def answer(*names):
            response = requests.Response()
            response.status_code = 200
            features = [
                {"properties": {"name": n}, "geometry": {"coordinates": [0, 0]}} for n in names
            ]
            response._content = json.dumps({"features": features}).encode()
            return response

        cases = [
            ([answer("Depot")], "Depot"),
            ([answer(), answer("Grand Island")], "Near Grand Island"),
            ([answer(), answer()], "40.900°N 98.600°W"),
            (requests.ConnectionError(), "40.900°N 98.600°W"),
        ]
        for replies, label in cases:
            caches["default"].clear()
            with (
                self.subTest(label=label),
                patch("trips.clients.http._session.request", side_effect=replies),
            ):
                place = self.client.get("/api/geocode/reverse?lat=40.9&lon=-98.6").json()
                self.assertEqual(place["label"], label)
                self.assertEqual((place["lat"], place["lon"]), (40.9, -98.6))
                self.assertEqual(place["time_zone"], "America/Chicago")
        self.assertEqual(self.client.get("/api/geocode/reverse?lat=99&lon=0").status_code, 400)
