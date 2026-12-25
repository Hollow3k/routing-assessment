"""Place search from Photon (free, no key)."""

from django.core.cache import cache

from ..errors import ServiceError
from .http import request_json

URL = "https://photon.komoot.io/api/"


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


def _parse(feature):
    info = feature["properties"]
    lon, lat = feature["geometry"]["coordinates"]
    street = " ".join(filter(None, (info.get("housenumber"), info.get("street"))))
    parts = (info.get("name"), street, info.get("city"), info.get("state"), info.get("country"))
    return {"label": ", ".join(dict.fromkeys(filter(None, parts))), "lat": lat, "lon": lon}
