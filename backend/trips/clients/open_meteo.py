"""Hourly forecasts from Open-Meteo (free, no key)."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor

from django.core.cache import cache

from ..domain.models import WeatherSeries
from ..errors import RateLimited, ServiceError
from .http import request_json

URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS = 15  # last forecast day, counted from today (UTC)
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
BATCH_SIZE = 60
CACHE_SECONDS = 30 * 60
PAUSE_KEY = "wx:paused-until"
RETRY_SECONDS = 15  # after a failure that was not about limits
LONGEST_WAIT = 90  # the per-minute limit is worth waiting for, the hourly one is not

logger = logging.getLogger(__name__)


def forecasts(points, first_day, last_day):
    """{(lat, lon): WeatherSeries or None}, hourly from 00:00 UTC on `first_day`.

    None means the forecast could not be fetched. One failed batch does not fail the trip.
    """
    points = list(dict.fromkeys(points))
    keys = {point: f"wx:{point[0]}:{point[1]}:{first_day}:{last_day}" for point in points}
    cached = cache.get_many(keys.values())
    found = {point: cached[key] for point, key in keys.items() if key in cached}

    missing = [point for point in points if point not in found]
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda b: _fetch(b, first_day, last_day), batches))
        fresh = {}
        for batch, series in zip(batches, results):
            for point, one in zip(batch, series):
                found[point] = one
                if one is not None:
                    fresh[keys[point]] = one
        cache.set_many(fresh, CACHE_SECONDS)
    return found


def retry_after():
    """Seconds until missing forecasts are worth asking for again, or None if that is far off."""
    paused = cache.get(PAUSE_KEY)
    wait = max(1, round(paused - time.time()) + 1) if paused else RETRY_SECONDS
    return wait if wait <= LONGEST_WAIT else None


def _fetch(points, first_day, last_day):
    if cache.get(PAUSE_KEY):
        return [None] * len(points)
    try:
        status, data = request_json(
            "The weather service",
            "GET",
            URL,
            params={
                **_coordinates(points),
                "hourly": ",".join(FIELDS),
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timezone": "UTC",
                "start_date": first_day.isoformat(),
                "end_date": last_day.isoformat(),
            },
        )
        places = _as_list(data)
        if status == 200 and len(places) == len(points):
            return [_parse(place["hourly"]) for place in places]
        logger.warning("Open-Meteo returned status %s for %s points", status, len(points))
    except RateLimited as limit:
        logger.warning("Open-Meteo's free limit was reached; pausing for %s s", limit.seconds)
        cache.set(PAUSE_KEY, time.time() + limit.seconds, limit.seconds)
    except ServiceError:
        logger.warning("Open-Meteo did not respond for %s points", len(points))
    return [None] * len(points)


def _coordinates(points):
    return {
        "latitude": ",".join(str(lat) for lat, _ in points),
        "longitude": ",".join(str(lon) for _, lon in points),
    }


def _as_list(data):
    return data if isinstance(data, list) else [data]


def _parse(hourly):
    # Rain and showers are separate fields: steady rain and storm bursts.
    rain = tuple(
        None if steady is None or bursts is None else round(steady + bursts, 3)
        for steady, bursts in zip(hourly["rain"], hourly["showers"])
    )
    return WeatherSeries(
        wind=tuple(hourly["wind_speed_10m"]),
        gust=tuple(hourly["wind_gusts_10m"]),
        rain=rain,
        snow=tuple(hourly["snowfall"]),
    )
