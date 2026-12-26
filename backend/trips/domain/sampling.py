"""Where along a route the weather is checked, and which forecast point each check uses."""

import math

from .models import Checkpoint

GRID_SIZES = (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.7, 0.85, 1.0, 1.5)


def checkpoints_for(route, spacing):
    """Checkpoints every `spacing` miles, plus the origin and destination.

    Each one speaks for the road halfway to its neighbours, so the origin and
    destination count too and the covered miles always add up to the route length.
    """
    marks = [0.0]
    while marks[-1] + spacing < route.miles:
        marks.append(marks[-1] + spacing)
    if len(marks) > 1 and route.miles - marks[-1] < spacing * 0.1:
        marks.pop()  # avoid two checkpoints almost on top of each other at the end
    marks.append(route.miles)

    edges = [0.0, *((a + b) / 2 for a, b in zip(marks, marks[1:])), route.miles]
    checkpoints = []
    for i, mile in enumerate(marks):
        lat, lon, seconds = route.at(mile)
        checkpoints.append(Checkpoint(mile, lat, lon, seconds, edges[i], edges[i + 1]))
    return checkpoints


def snap(lat, lon, grid):
    """Centre of the grid square, so nearby checkpoints share one forecast."""
    return (
        round((math.floor(lat / grid) + 0.5) * grid, 4),
        round((math.floor(lon / grid) + 0.5) * grid, 4),
    )


def choose_grid(points, max_points):
    """Finest grid that keeps the number of forecast points within budget."""
    for grid in GRID_SIZES:
        if len({snap(lat, lon, grid) for lat, lon in points}) <= max_points:
            return grid
    return GRID_SIZES[-1]
