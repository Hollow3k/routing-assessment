"""Formats results as JSON for the frontend."""

from datetime import timedelta

from .domain import ranking
from .domain.geo import MILES_PER_DEGREE, miles_per_degree_lon, simplify
from .domain.problems import group_problems
from .domain.risk import UNITS, intensity


def trip(trip, evaluation, decision, retry_after):
    recommended, fastest = decision["recommended"], decision["fastest"]
    warnings = list(trip.warnings)
    if recommended and recommended.status == "incomplete":
        warnings.append("Some weather is missing, so the recommended route is not fully checked.")
    elif any(score.status == "incomplete" for score in decision["scores"].values()):
        warnings.append("Some weather is missing on other routes.")
    if evaluation.weather_missing and retry_after is None:
        warnings.append("The weather service may be over its free limit. Try again later.")
    if evaluation.grid * MILES_PER_DEGREE > evaluation.spacing * 1.5:
        warnings.append(
            f"On a trip this long, checkpoints within about "
            f"{evaluation.grid * MILES_PER_DEGREE:.0f} miles share a forecast."
        )

    return {
        "id": trip.id,
        "origin": {**trip.origin, "time_zone": trip.origin_zone},
        "destination": {**trip.destination, "time_zone": trip.destination_zone},
        "departure": _iso(trip.departure),
        "load_weight_lb": trip.load_lb,
        "spacing_miles": evaluation.spacing,
        "flexibility": {"days": trip.flex_days, "hours": trip.flex_hours},
        "outcome": "recommended" if recommended else "no_safe_route",
        "recommended_route_id": recommended.route_id if recommended else None,
        "fastest_route_id": fastest.route_id,
        "explanation": _explain(recommended, fastest),
        "routes_checked": len(trip.routes),
        "routes": [_route(trip, evaluation, decision, i) for i in decision["shown"]],
        "best_option": _option(trip, decision["best"], recommended),
        "wait_for_fastest": _option(trip, decision["fastest_later"], recommended),
        "next_safe_departure": _option(trip, decision["any_later"], recommended),
        "warnings": warnings,
        "retry_after_seconds": retry_after,
    }


def departure_hour(trip, shift, scores):
    best = ranking.recommend(scores)
    return {
        "shift_hours": shift,
        "departure": _iso(trip.departure + timedelta(hours=shift)),
        "status": best.status if best else "blocked",
        "worst_level": _key(best.worst) if best else "no_travel",
        "route_id": best.route_id if best else None,
        "duration_seconds": best.seconds if best else None,
    }


def heatmap(trip, cells, size, series_by_cell, last_hour, retry_after):
    """Every hour for every cell, so the slider never waits on the network."""
    middle = sum(lat for lat, _ in cells) / len(cells)
    output = []
    for lat, lon in cells:
        series = series_by_cell[(lat, lon)]
        hours = [
            series.at(trip.weather_offset + hour * 3600) if series else None
            for hour in range(last_hour + 1)
        ]
        output.append(
            {
                "lat": lat,
                "lon": lon,
                "intensity": [h and intensity(h, trip.load_lb) for h in hours],
                "wind": [h and h.wind for h in hours],
                "rain": [h and h.rain for h in hours],
                "snow": [h and h.snow for h in hours],
            }
        )
    return {
        "trip_id": trip.id,
        "times": [_iso(trip.departure + timedelta(hours=h)) for h in range(last_hour + 1)],
        "cell_size": {
            "miles": size,
            "lat": round(size / MILES_PER_DEGREE, 5),
            "lon": round(size / miles_per_degree_lon(middle), 5),
        },
        "cells": output,
        "retry_after_seconds": retry_after,
    }


def _route(trip, evaluation, decision, route_id):
    route, score = evaluation.routes[route_id], decision["scores"][route_id]
    fastest = evaluation.routes[decision["fastest"].route_id]
    rows = evaluation.details(route_id)
    problems = group_problems([row[0] for row in rows], [row[2] for row in rows])

    def eta(checkpoint):
        return _iso(trip.departure + timedelta(seconds=checkpoint.seconds))

    return {
        "id": route.id,
        "source": route.source,
        "distance_miles": round(route.miles, 1),
        "duration_seconds": route.seconds,
        "arrival": _iso(trip.departure + timedelta(seconds=route.seconds)),
        "extra_miles": round(route.miles - fastest.miles, 1),
        "extra_seconds": route.seconds - fastest.seconds,
        "status": score.status,
        "worst_level": _key(score.worst),
        "average_risk": score.average_risk and round(score.average_risk, 2),
        "miles_by_level": score.miles_by_level,
        "problems": [
            {
                "level": problem.worst.level.key,
                "condition": problem.worst.condition,
                "peak": problem.worst.value,
                "unit": UNITS[problem.worst.condition],
                "miles": [round(problem.start.start_mile, 1), round(problem.end.end_mile, 1)],
                "eta": [eta(problem.start), eta(problem.end)],
                "reason": problem.worst.reason,
            }
            for problem in problems
        ],
        "segments": _segments(route, rows),
        "checkpoints": [
            {
                "mile": round(checkpoint.mile, 1),
                "lat": round(checkpoint.lat, 5),
                "lon": round(checkpoint.lon, 5),
                "eta": eta(checkpoint),
                "level": _key(level),
                "wind": weather and weather.wind,
                "gust": weather and weather.gust,
                "rain": weather and weather.rain,
                "snow": weather and weather.snow,
                "reasons": [finding.reason for finding in findings],
            }
            for checkpoint, weather, findings, level in rows
        ],
    }


def _segments(route, rows):
    """The route line cut where the risk level changes, as [lon, lat] for GeoJSON."""
    pieces = []
    for checkpoint, _, _, level in rows:
        if pieces and pieces[-1][0] == level:
            pieces[-1][2] = checkpoint.end_mile
        else:
            pieces.append([level, checkpoint.start_mile, checkpoint.end_mile])
    tolerance = min(max(route.miles / 20000, 0.01), 0.1)
    return [
        {
            "level": _key(level),
            "coordinates": [
                [round(lon, 5), round(lat, 5)]
                for lat, lon in simplify(route.slice(start, end), tolerance)
            ],
        }
        for level, start, end in pieces
    ]


def _option(trip, option, recommended):
    """A route and departure pair, compared with leaving at the chosen time."""
    if option is None:
        return None
    score = option.score
    arrives = option.shift_hours * 3600 + score.seconds
    return {
        "route_id": score.route_id,
        "shift_hours": option.shift_hours,
        "departure": _iso(trip.departure + timedelta(hours=option.shift_hours)),
        "arrival": _iso(trip.departure + timedelta(seconds=arrives)),
        "duration_seconds": score.seconds,
        "status": score.status,
        "worst_level": _key(score.worst),
        "miles_by_level": score.miles_by_level,
        "arrives_before_recommended": bool(recommended and arrives < recommended.seconds),
    }


def _explain(recommended, fastest):
    if recommended is None:
        return "No safe route at this departure time. Every route has a No Travel stretch."
    if recommended.status == "incomplete":
        return "No route could be fully checked. This is the best one on the weather we have."
    if recommended.route_id == fastest.route_id:
        if recommended.status == "clear":
            return "This is the fastest route, with Low weather risk all the way."
        return "This is the fastest route, and no other route has lower weather risk."

    extra = _duration(recommended.seconds - fastest.seconds)
    if fastest.status == "blocked":
        why = "the fastest route has a No Travel stretch"
    elif fastest.status == "incomplete":
        why = "the fastest route's weather could not be fully checked"
    elif recommended.severe_miles < fastest.severe_miles:
        why = f"it avoids {fastest.severe_miles - recommended.severe_miles:.0f} Severe miles"
    elif recommended.high_miles < fastest.high_miles:
        why = f"it avoids {fastest.high_miles - recommended.high_miles:.0f} High-risk miles"
    else:
        why = "its average weather risk is lower"
    return f"This route takes {extra} longer than the fastest, but {why}."


def _duration(seconds):
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def _key(level):
    return "unknown" if level is None else level.key


def _iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
