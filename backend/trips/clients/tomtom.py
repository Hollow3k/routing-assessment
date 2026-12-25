"""Truck routes from TomTom's Routing API."""

import hashlib
import json
from datetime import timedelta

from django.conf import settings
from django.core.cache import caches
from django.utils import timezone

from ..domain.geo import build_route
from ..errors import ServiceError, TripError
from .http import request_json

URL = "https://api.tomtom.com/routing/1/calculateRoute/{locations}/json"
METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237
EMPTY_TRUCK_LB = 35_000
MAX_SPEED_KMH = 105  # about 65 mph
CACHE_SECONDS = 30 * 60
TIMEOUT = 60
EXTRA_TIMEOUT = 20  # avoidance and detours improve an answer we already have


def truck_routes(origin, destination, load_lb, departure, *, extra=4, avoid=(), via=None):
    """Up to `extra` + 1 routes.

    `avoid` is a list of Boxes. `via` is (lat, lon, radius in miles) to pass near.
    """
    if not settings.TOMTOM_API_KEY:
        raise ServiceError("not_configured", "The routing service has no API key set.")

    stops = [f"{origin[0]:.5f},{origin[1]:.5f}", f"{destination[0]:.5f},{destination[1]:.5f}"]
    if via:
        lat, lon, radius = via
        stops.insert(1, f"circle({lat:.5f},{lon:.5f},{int(radius * METERS_PER_MILE)})")
    params = {
        "travelMode": "truck",
        "vehicleCommercial": "true",
        "vehicleWeight": round((EMPTY_TRUCK_LB + load_lb) * KG_PER_LB),
        "vehicleMaxSpeed": MAX_SPEED_KMH,
        "maxAlternatives": extra,
        "traffic": "true",
        "extendedRouteRepresentation": ["distance", "travelTime"],
    }
    if departure > timezone.now() + timedelta(minutes=1):
        params["departAt"] = departure.strftime("%Y-%m-%dT%H:%M:%SZ")
    body = None
    if avoid:
        body = {
            "avoidAreas": {
                "rectangles": [
                    {
                        "southWestCorner": {"latitude": box.south, "longitude": box.west},
                        "northEastCorner": {"latitude": box.north, "longitude": box.east},
                    }
                    for box in avoid
                ]
            }
        }

    cache = caches["trips"]
    digest = hashlib.sha256(json.dumps([stops, params, body], sort_keys=True).encode())
    key = f"tomtom:{digest.hexdigest()}"
    routes = cache.get(key)
    if routes is None:
        status, data = request_json(
            "The routing service",
            "POST" if body else "GET",
            URL.format(locations=":".join(stops)),
            timeout=EXTRA_TIMEOUT if avoid or via else TIMEOUT,
            params={**params, "key": settings.TOMTOM_API_KEY},
            json=body,
        )
        _check(status, data)
        source = "avoidance" if avoid else "detour" if via else "tomtom"
        routes = [_parse(route, source) for route in data["routes"]]
        cache.set(key, routes, CACHE_SECONDS)
    return routes


def _check(status, data):
    if status == 200 and data.get("routes"):
        return
    code = (data.get("detailedError") or {}).get("code")
    if code in ("NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"):
        raise TripError("no_route", "No truck route was found between these places.")
    if status in (401, 403):
        raise ServiceError("not_configured", "The routing service rejected the API key.")
    if status == 429:
        raise ServiceError("rate_limited", "The routing service is busy. Try again shortly.")
    raise ServiceError("routing_failed", "The routing service could not plan this trip.")


def _parse(data, source):
    summary = data["summary"]
    points = [
        (point["latitude"], point["longitude"]) for leg in data["legs"] for point in leg["points"]
    ]
    return build_route(
        points,
        miles=summary["lengthInMeters"] / METERS_PER_MILE,
        seconds=summary["travelTimeInSeconds"],
        progress=[
            (p["pointIndex"], p["travelTimeInSeconds"])
            for p in data.get("progress", ())
            if "travelTimeInSeconds" in p
        ],
        source=source,
    )
