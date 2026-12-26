"""Distance, line simplification and route comparison."""

import math
from array import array

from .models import Route

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE = 69.09
MAX_ROUTE_POINTS = 8000


def distance_miles(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def miles_per_degree_lon(lat):
    return MILES_PER_DEGREE * max(math.cos(math.radians(lat)), 0.01)


def build_route(points, miles, seconds, progress=(), source="tomtom"):
    """Create a Route from (lat, lon) points.

    `progress` holds (point index, seconds) pairs from the routing API. Time between
    those pairs is spread by distance, which keeps ETAs right in slow stretches.
    Points are thinned so long routes stay quick to store and draw.
    """
    marks = [0.0]
    for (lat1, lon1), (lat2, lon2) in zip(points, points[1:]):
        marks.append(marks[-1] + distance_miles(lat1, lon1, lat2, lon2))
    scale = miles / marks[-1] if marks[-1] else 0.0
    marks = [mark * scale for mark in marks]

    last = len(points) - 1
    anchors = {0: 0.0, last: float(seconds)}
    anchors.update({i: float(s) for i, s in progress if 0 < i < last})
    anchors = sorted(anchors.items())
    times = [0.0] * len(points)
    for (i1, s1), (i2, s2) in zip(anchors, anchors[1:]):
        span = marks[i2] - marks[i1]
        for i in range(i1, i2 + 1):
            times[i] = s1 + (s2 - s1) * ((marks[i] - marks[i1]) / span if span else 1.0)

    gap = miles / MAX_ROUTE_POINTS
    keep, previous = [0], 0.0
    for i in range(1, last):
        if marks[i] - previous >= gap:
            keep.append(i)
            previous = marks[i]
    keep.append(last)

    return Route(
        id="",
        source=source,
        miles=miles,
        seconds=int(seconds),
        lats=array("d", (points[i][0] for i in keep)),
        lons=array("d", (points[i][1] for i in keep)),
        mile_marks=array("d", (marks[i] for i in keep)),
        second_marks=array("d", (times[i] for i in keep)),
    )


def simplify(points, tolerance_miles):
    """Douglas-Peucker: drop points that sit within the tolerance of a straight line."""
    if len(points) < 3:
        return list(points)
    kx = miles_per_degree_lon(points[len(points) // 2][0])
    xy = [(lon * kx, lat * MILES_PER_DEGREE) for lat, lon in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    limit = tolerance_miles**2
    while stack:
        start, end = stack.pop()
        (x1, y1), (x2, y2) = xy[start], xy[end]
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        worst, index = limit, None
        for i in range(start + 1, end):
            px, py = xy[i][0] - x1, xy[i][1] - y1
            t = min(max((px * dx + py * dy) / length, 0.0), 1.0) if length else 0.0
            offset = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if offset > worst:
                worst, index = offset, i
        if index is not None:
            keep.add(index)
            stack += [(start, index), (index, end)]
    return [points[i] for i in sorted(keep)]


def _trace(route):
    """The route as map squares sized to the trip's length: (squares, lat step, lon step)."""
    size = min(max(route.miles / 200, 0.1), 1.5)
    steps = max(int(route.miles / (size / 2)), 1)
    lat_step = size / MILES_PER_DEGREE
    lon_step = size / miles_per_degree_lon(route.lats[0])
    return [
        (math.floor(lat / lat_step), math.floor(lon / lon_step))
        for lat, lon, _ in (route.at(route.miles * i / steps) for i in range(steps + 1))
    ], lat_step, lon_step


def shared_fraction(route, other):
    """How much of `route` runs along `other`, from 0 to 1."""
    cells, lat_step, lon_step = _trace(route)
    steps = max(int(other.miles / (lat_step * MILES_PER_DEGREE / 2)), 1)
    near = set()
    for i in range(steps + 1):
        lat, lon, _ = other.at(other.miles * i / steps)
        y, x = math.floor(lat / lat_step), math.floor(lon / lon_step)
        near.update((y + dy, x + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    return sum(cell in near for cell in cells) / len(cells)


def similarity(a, b):
    return max(shared_fraction(a, b), shared_fraction(b, a))


def backtracks(route, limit=0.08):
    """True if the truck drives out to a point and returns along the same road."""
    cells, _, _ = _trace(route)
    first_seen, repeated = {}, 0
    for i, cell in enumerate(cells):
        if i - first_seen.setdefault(cell, i) > 8:
            repeated += 1
    return repeated / len(cells) > limit
