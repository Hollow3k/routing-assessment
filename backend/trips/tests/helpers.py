from trips.domain.geo import build_route
from trips.domain.models import WeatherSeries
from trips.domain.scoring import RiskTable, RouteScorer


def straight_route(route_id="r1", miles=100, hours=2.0, lat=35.0, source="tomtom", bend=0.0):
    """West to east along a latitude, optionally bowed north by `bend` degrees."""
    degrees = miles / 56.6
    points = [
        (lat + bend * 4 * (i / 100) * (1 - i / 100), -100 + degrees * i / 100) for i in range(101)
    ]
    route = build_route(points, miles, int(hours * 3600), source=source)
    route.id = route_id
    return route


def series(hours=400, wind=5.0, rain=0.0, snow=0.0, **changes):
    """Constant weather, with overrides such as wind_at={3: 60}."""
    data = {"wind": [wind] * hours, "rain": [rain] * hours, "snow": [snow] * hours}
    for name in data:
        for hour, value in changes.get(f"{name}_at", {}).items():
            data[name][hour] = value
    return WeatherSeries(
        wind=tuple(data["wind"]),
        gust=tuple(data["wind"]),
        rain=tuple(data["rain"]),
        snow=tuple(data["snow"]),
    )


def scorer(route, checkpoints, weather, load=20_000, offset=0):
    """One forecast per checkpoint, in order."""
    table = RiskTable(load)
    points = list(range(len(checkpoints)))
    for point, one in zip(points, weather):
        table.add(point, one)
    return RouteScorer(route, checkpoints, points, table, offset)
