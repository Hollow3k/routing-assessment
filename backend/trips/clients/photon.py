"""Place search from Photon (free, no key)."""

from django.core.cache import cache
from tzfpy import get_tz

from ..errors import ServiceError
from .http import request_json

URL = "https://photon.komoot.io/api/"
REVERSE_URL = "https://photon.komoot.io/reverse"
NEARBY_KM = 60


def search(text, limit=6):
    key = "geo:" + text.casefold().encode().hex()[:200]
    places = cache.get(key)
    if places is None:
        status, data = request_json(
            "Place search", "GET", URL, timeout=10, params={"q": text, "limit": limit, "lang": "en"}
        )
        if status != 200:
            raise ServiceError("geocoding_failed", "Place search is unavailable right now.")
        places = [_parse(feature) for feature in data.get("features", [])]
        places = list({place["label"]: place for place in places}.values())
        cache.set(key, places, 24 * 3600)
    return places


def describe(lat, lon):
    """The place at a point chosen on the map: its address, the nearest town, or coordinates.

    The point itself is always kept, and a failed lookup only costs the nicer name.
    """
    lat, lon = round(lat, 5), round(lon, 5)
    key = f"rev:{lat}:{lon}"
    label = cache.get(key)
    if label is None:
        label, complete = _nearest_name(lat, lon)
        if complete:
            cache.set(key, label, 24 * 3600)
    return {"label": label, "lat": lat, "lon": lon, "time_zone": get_tz(lon, lat) or "UTC"}


def _nearest_name(lat, lon):
    """(label, whether the lookup worked)"""
    params = {"lat": lat, "lon": lon, "limit": 1, "lang": "en"}
    town = {**params, "layer": "city", "radius": NEARBY_KM}
    complete = True
    try:
        for prefix, query in (("", params), ("Near ", town)):
            status, data = request_json("Place search", "GET", REVERSE_URL, timeout=8, params=query)
            complete = complete and status == 200
            for feature in data.get("features", []):
                name = _parse(feature)["label"]
                if name:
                    return prefix + name, True
    except ServiceError:
        complete = False
    north, east = "N" if lat >= 0 else "S", "E" if lon >= 0 else "W"
    return f"{abs(lat):.3f}°{north} {abs(lon):.3f}°{east}", complete


def _parse(feature):
    info = feature["properties"]
    lon, lat = feature["geometry"]["coordinates"]
    street = " ".join(filter(None, (info.get("housenumber"), info.get("street"))))
    parts = (info.get("name"), street, info.get("city"), info.get("state"), info.get("country"))
    return {
        "label": ", ".join(dict.fromkeys(filter(None, parts))),
        "lat": lat,
        "lon": lon,
        "time_zone": get_tz(lon, lat) or "UTC",
    }
