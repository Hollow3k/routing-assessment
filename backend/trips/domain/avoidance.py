"""Boxes around dangerous weather, and detour points for when routes are too few."""

import math
from dataclasses import dataclass

from .geo import MILES_PER_DEGREE, distance_miles, miles_per_degree_lon
from .risk import Level

MAX_BOXES = 10  # TomTom rejects more
MAX_STRETCH_MILES = 60  # TomTom rejects very large boxes, so long storms are split
PADDING_MILES = 5


@dataclass(frozen=True)
class Box:
    south: float
    west: float
    north: float
    east: float

    def contains(self, lat, lon):
        return self.south <= lat <= self.north and self.west <= lon <= self.east


def boxes_for(route, checkpoints, levels):
    """Boxes over Severe and No Travel stretches, worst first.

    A box over the origin or destination is dropped: the truck cannot avoid those.
    """
    stretches = []
    for checkpoint, level in zip(checkpoints, levels):
        if level is None or level < Level.SEVERE:
            continue
        last = stretches[-1] if stretches else None
        if (
            last
            and last["end"] == checkpoint.start_mile
            and checkpoint.end_mile - last["start"] <= MAX_STRETCH_MILES
        ):
            last["end"] = checkpoint.end_mile
            last["level"] = max(last["level"], level)
        else:
            stretches.append(
                {"start": checkpoint.start_mile, "end": checkpoint.end_mile, "level": level}
            )

    ends = [route.at(0)[:2], route.at(route.miles)[:2]]
    boxes = []
    for stretch in sorted(stretches, key=lambda s: -s["level"]):
        box = _box_around(route.slice(stretch["start"], stretch["end"]))
        if not any(box.contains(lat, lon) for lat, lon in ends):
            boxes.append(box)
    return boxes


def _box_around(points):
    lats, lons = [p[0] for p in points], [p[1] for p in points]
    dy = PADDING_MILES / MILES_PER_DEGREE
    dx = PADDING_MILES / miles_per_degree_lon(sum(lats) / len(lats))
    return Box(min(lats) - dy, min(lons) - dx, max(lats) + dy, max(lons) + dx)


def detour_points(route, fraction):
    """One point on each side of the route's middle, square to the direction of travel."""
    lat1, lon1, _ = route.at(0)
    lat2, lon2, _ = route.at(route.miles)
    lat, lon, _ = route.at(route.miles / 2)
    kx = miles_per_degree_lon(lat)
    dx, dy = (lon2 - lon1) * kx, (lat2 - lat1) * MILES_PER_DEGREE
    length = math.hypot(dx, dy)
    if not length:
        return []
    offset = distance_miles(lat1, lon1, lat2, lon2) * fraction
    return [
        (lat + side * dx / length * offset / MILES_PER_DEGREE, lon - side * dy / length * offset / kx)
        for side in (1, -1)
    ]
