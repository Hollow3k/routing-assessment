"""Plans a trip: routes, weather, storm avoidance, then the answer."""

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import caches
from django.utils import timezone
from tzfpy import get_tz

from . import presenter
from .clients import open_meteo, tomtom
from .domain import avoidance, departures, ranking
from .domain.geo import backtracks, distance_miles, similarity
from .domain.heatmap import corridor_cells
from .errors import ServiceError, TripError, TripNotFound
from .evaluation import Evaluation

ROUTES_WANTED = 3
IDENTICAL = 0.98
AVOIDANCE_ROUNDS = 2
DETOUR_FRACTIONS = (0.12, 0.20)
SEARCH_HOURS = 48
TRIP_CACHE_SECONDS = 60 * 60

logger = logging.getLogger(__name__)


@dataclass
class Trip:
    id: str
    origin: dict
    destination: dict
    load_lb: int
    spacing: int
    departure: datetime  # UTC
    flex_days: int
    flex_hours: int
    earliest_shift: int  # hours before departure that are still in the future (0 or less)
    origin_zone: str
    destination_zone: str
    routes: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    first_day: date | None = None
    last_day: date | None = None
    storms_checked: bool = False  # False while some weather is missing

    @property
    def weather_offset(self):
        """Seconds from the first forecast hour to departure."""
        start = datetime.combine(self.first_day, time(), UTC)
        return (self.departure - start).total_seconds()

    @property
    def shifts(self):
        return departures.flexible_shifts(self.flex_days, self.flex_hours, self.earliest_shift)


def plan_trip(request):
    trip = _create_trip(request)
    cached = caches["trips"].get(_key(trip.id))
    if cached:
        return _answer(cached, cached.spacing)

    trip.routes = _find_routes(trip)
    _set_weather_window(trip)
    return _answer(trip, trip.spacing)


def get_trip(trip_id, spacing=None):
    trip = _load(trip_id)
    return _answer(trip, spacing or trip.spacing)


def get_departures(trip_id):
    """Best result for each departure hour over the next 48, for a timeline."""
    trip = _load(trip_id)
    evaluation = Evaluation(trip, trip.spacing, settings.MAX_WEATHER_POINTS)
    hours = [
        presenter.departure_hour(trip, shift, evaluation.scores(shift))
        for shift in range(SEARCH_HOURS + 1)
    ]
    return {"trip_id": trip.id, "departures": hours}


def get_heatmap(trip_id):
    trip = _load(trip_id)
    evaluation = Evaluation(trip, trip.spacing, settings.MAX_WEATHER_POINTS)
    shown = [evaluation.routes[route_id] for route_id in _decide(trip, evaluation)["shown"]]
    cells, size = corridor_cells(shown, settings.MAX_HEATMAP_POINTS)
    series = open_meteo.forecasts(cells, trip.first_day, trip.last_day)
    retry = open_meteo.retry_after() if None in series.values() else None
    return presenter.heatmap(trip, cells, size, series, SEARCH_HOURS, retry)


# --- Setting up -------------------------------------------------------------


def _create_trip(request):
    origin, destination = request["origin"], request["destination"]
    if distance_miles(origin["lat"], origin["lon"], destination["lat"], destination["lon"]) < 1:
        raise TripError("same_place", "Origin and destination are the same place.")

    zones = [get_tz(place["lon"], place["lat"]) or "UTC" for place in (origin, destination)]
    departure = request["departure"]
    if departure.tzinfo is None:  # no offset given: the driver means local time at the origin
        departure = departure.replace(tzinfo=ZoneInfo(zones[0]))
    departure = departure.astimezone(UTC).replace(second=0, microsecond=0)

    now = timezone.now()
    if departure < now - timedelta(minutes=10):
        raise TripError("departure_past", "Departure time is in the past.")
    if departure.date() > now.date() + timedelta(days=open_meteo.FORECAST_DAYS - 1):
        raise _too_far()

    identity = [
        _position(origin),
        _position(destination),
        departure.isoformat(),
        *(request[k] for k in ("load_weight_lb", "spacing_miles", "flex_days", "flex_hours")),
    ]
    return Trip(
        id=hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:20],
        origin=dict(origin),
        destination=dict(destination),
        load_lb=request["load_weight_lb"],
        spacing=request["spacing_miles"],
        departure=departure,
        flex_days=request["flex_days"],
        flex_hours=request["flex_hours"],
        earliest_shift=min(0, -int((departure - now).total_seconds() // 3600)),
        origin_zone=zones[0],
        destination_zone=zones[1],
    )


def _set_weather_window(trip):
    """One forecast window covers the trip, the driver's flexibility and the later search."""
    fastest = min(route.seconds for route in trip.routes)
    longest = max(route.seconds for route in trip.routes)
    limit = timezone.now().date() + timedelta(days=open_meteo.FORECAST_DAYS)
    if (trip.departure + timedelta(seconds=fastest + 3600)).date() > limit:
        raise _too_far()

    first = trip.departure + timedelta(hours=min(trip.shifts))
    latest_departure = trip.departure + timedelta(hours=max(SEARCH_HOURS, *trip.shifts))
    # Storm-avoiding routes found later may be longer than the ones we have now.
    last = latest_departure + timedelta(seconds=max(longest, fastest * 1.5) + 2 * 3600)
    trip.first_day = first.date()
    trip.last_day = min(last.date(), limit)


def _too_far():
    return TripError(
        "beyond_forecast", "Forecasts reach about 15 days ahead. Choose an earlier departure."
    )


# --- Finding routes ---------------------------------------------------------


def _find_routes(trip):
    routes = _add_new([], _request_routes(trip))
    for fraction in DETOUR_FRACTIONS:
        if _count_distinct(routes) >= ROUTES_WANTED:
            break
        routes = _add_new(routes, _request_detours(trip, routes[0], fraction))
    if _count_distinct(routes) < ROUTES_WANTED:
        trip.warnings.append("Fewer than three clearly different truck routes exist for this trip.")
    return routes


def _request_routes(trip, **options):
    return tomtom.truck_routes(
        _position(trip.origin), _position(trip.destination), trip.load_lb, trip.departure, **options
    )


def _request_detours(trip, fastest, fraction):
    radius = min(max(fastest.miles * 0.02, 0.5), 5)

    def request(point):
        try:
            return _request_routes(trip, extra=0, via=(*point, radius))
        except TripError:
            return []  # nowhere to drive near that point

    found = [request(point) for point in avoidance.detour_points(fastest, fraction)]
    return [route for routes in found for route in routes if not backtracks(route)]


def _add_new(existing, candidates):
    """Adds routes that are not copies of one we have, and numbers them."""
    routes = list(existing)
    for route in sorted(candidates, key=lambda r: r.seconds):
        copy = any(
            abs(route.miles - other.miles) < 0.01 * other.miles
            and similarity(route, other) > IDENTICAL
            for other in routes
        )
        if not copy:
            route.id = f"r{len(routes) + 1}"
            routes.append(route)
    return routes


def _count_distinct(routes):
    distinct = []
    for route in routes:
        if all(similarity(route, other) <= ranking.TOO_SIMILAR for other in distinct):
            distinct.append(route)
    return len(distinct)


def _route_around_storms(trip, evaluation):
    """If the fastest route meets serious weather, ask for roads that avoid it.

    Boxes add up between rounds and rounds are capped, so this always ends.
    """
    target, boxes = evaluation.fastest(), []
    for round_number in range(AVOIDANCE_ROUNDS):
        scores = {score.route_id: score for score in evaluation.scores()}
        done = scores[target.id] if round_number == 0 else ranking.recommend(scores.values())
        if done and done.acceptable:
            return
        rows = evaluation.details(target.id)
        new = avoidance.boxes_for(target, [r[0] for r in rows], [r[3] for r in rows])
        new = [box for box in new if box not in boxes]
        boxes = (boxes + new)[: avoidance.MAX_BOXES]
        if not new:
            return
        try:
            candidates = _request_routes(trip, extra=2, avoid=boxes)
        except TripError as error:
            logger.warning("Storm avoidance stopped: %s", error.code)
            if isinstance(error, ServiceError):
                trip.warnings.append("Could not search for routes around the bad weather.")
            return
        known = len(trip.routes)
        trip.routes = _add_new(trip.routes, candidates)
        added = trip.routes[known:]
        if not added:
            return
        evaluation.add(added)
        target = evaluation.fastest([route.id for route in added])


# --- Answering --------------------------------------------------------------


def _decide(trip, evaluation):
    """Everything the driver needs to choose, before formatting."""
    scores = evaluation.scores()
    by_id = {score.route_id: score for score in scores}
    fastest = by_id[evaluation.fastest().id]
    recommended = ranking.recommend(scores)
    scorers = list(evaluation.scorers.values())

    best = departures.best_option(scorers, trip.shifts)
    fastest_later = any_later = None
    if not fastest.acceptable:
        fastest_later = departures.first_acceptable(
            [evaluation.scorers[fastest.route_id]], SEARCH_HOURS
        )
    if recommended is None:
        any_later = departures.first_acceptable(scorers, SEARCH_HOURS)

    must_show = [
        recommended.route_id if recommended else None,
        fastest.route_id,
        best.score.route_id if best else None,
    ]
    return {
        "scores": by_id,
        "fastest": fastest,
        "recommended": recommended,
        "best": best,
        "fastest_later": fastest_later,
        "any_later": any_later,
        "shown": ranking.choose_display(trip.routes, scores, must_show, ROUTES_WANTED),
    }


def _answer(trip, spacing):
    evaluation = Evaluation(trip, spacing, settings.MAX_WEATHER_POINTS)
    if not trip.storms_checked:
        # Runs again once missing weather arrives, because it may reveal a storm.
        _route_around_storms(trip, evaluation)
        trip.storms_checked = not evaluation.weather_missing
        caches["trips"].set(_key(trip.id), trip, TRIP_CACHE_SECONDS)
    retry = open_meteo.retry_after() if evaluation.weather_missing else None
    return presenter.trip(trip, evaluation, _decide(trip, evaluation), retry)


def _load(trip_id):
    trip = caches["trips"].get(_key(trip_id))
    if trip is None:
        raise TripNotFound()
    return trip


def _key(trip_id):
    return f"trip:{trip_id}"


def _position(place):
    return (place["lat"], place["lon"])
