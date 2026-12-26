"""The grid of points around the routes that the heatmap colours."""

import math

from .geo import MILES_PER_DEGREE, miles_per_degree_lon

CELL_MILES = (4, 5, 6, 8, 10, 12, 14, 17, 20, 24, 28, 32, 38, 45, 55, 62, 70, 80, 90)


def corridor_cells(routes, max_cells):
    """(cell centres, cell size in miles) covering a band around the routes.

    The band is wider on longer trips, and cells grow until they fit the budget.
    """
    longest = max(route.miles for route in routes)
    band = min(max(longest * 0.09, 10), 30)
    for size in CELL_MILES:
        cells = _cells(routes, size, band)
        if len(cells) <= max_cells:
            break
    return cells, size


def _cells(routes, size, band):
    lat_step = size / MILES_PER_DEGREE
    middle = sum(route.lats[0] + route.lats[-1] for route in routes) / (2 * len(routes))
    lon_step = size / miles_per_degree_lon(middle)
    on_route, beside_route = set(), set()
    for route in routes:
        steps = max(int(route.miles / (size / 2)), 1)
        for i in range(steps + 1):
            lat, lon, _ = route.at(route.miles * i / steps)
            on_route.add((math.floor(lat / lat_step), math.floor(lon / lon_step)))
            # Colours are blended between the four nearest centres. Without all four, the map
            # would fade out wherever the road runs near the edge of a cell.
            y, x = math.floor(lat / lat_step - 0.5), math.floor(lon / lon_step - 0.5)
            beside_route.update(((y, x), (y + 1, x), (y, x + 1), (y + 1, x + 1)))

    reach = math.ceil(band / size)
    around = [
        (dy, dx)
        for dy in range(-reach, reach + 1)
        for dx in range(-reach, reach + 1)
        if math.hypot(dy, dx) * size <= band + size / 2
    ]
    cells = beside_route | {(y + dy, x + dx) for y, x in on_route for dy, dx in around}
    return [
        (round((y + 0.5) * lat_step, 4), round((x + 0.5) * lon_step, 4))
        for y, x in sorted(cells)
    ]
