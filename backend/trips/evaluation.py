"""Joins routes to their weather and scores them."""

from .clients import open_meteo
from .domain.risk import assess, overall_level
from .domain.sampling import checkpoints_for, choose_grid, snap
from .domain.scoring import RiskTable, RouteScorer


class Evaluation:
    """All routes of one trip at one checkpoint spacing."""

    def __init__(self, trip, spacing, max_points):
        self.trip = trip
        self.spacing = spacing
        self.max_points = max_points
        self.offset = trip.weather_offset
        self.grid = None
        self.routes = {}
        self.scorers = {}
        self._checkpoints = {}
        self._points = {}
        self._series = {}
        self._table = RiskTable(trip.load_lb)
        self.add(trip.routes)

    def add(self, routes):
        for route in routes:
            self.routes[route.id] = route
            self._checkpoints[route.id] = checkpoints_for(route, self.spacing)
        if self.grid is None:
            places = [(c.lat, c.lon) for r in routes for c in self._checkpoints[r.id]]
            self.grid = choose_grid(places, self.max_points)
        for route in routes:
            self._points[route.id] = [
                snap(c.lat, c.lon, self.grid) for c in self._checkpoints[route.id]
            ]

        needed = {p for r in routes for p in self._points[r.id] if p not in self._series}
        fetched = open_meteo.forecasts(sorted(needed), self.trip.first_day, self.trip.last_day)
        for point, series in fetched.items():
            self._series[point] = series
            self._table.add(point, series)
        for route in routes:
            self.scorers[route.id] = RouteScorer(
                route,
                self._checkpoints[route.id],
                self._points[route.id],
                self._table,
                self.offset,
            )

    @property
    def weather_missing(self):
        """Some forecasts could not be fetched."""
        return any(series is None for series in self._series.values())

    def scores(self, shift_hours=0):
        return [scorer.score(shift_hours) for scorer in self.scorers.values()]

    def details(self, route_id, shift_hours=0):
        """[(checkpoint, weather or None, findings, level or None)] along a route."""
        rows = []
        for checkpoint, point in zip(self._checkpoints[route_id], self._points[route_id]):
            series = self._series[point]
            if series is None:
                rows.append((checkpoint, None, [], None))
                continue
            weather = series.at(self.offset + checkpoint.seconds + shift_hours * 3600)
            findings = assess(weather, self.trip.load_lb)
            rows.append((checkpoint, weather, findings, overall_level(weather, findings)))
        return rows

    def fastest(self, route_ids=None):
        routes = [self.routes[i] for i in route_ids] if route_ids else self.routes.values()
        return min(routes, key=lambda route: route.seconds)
