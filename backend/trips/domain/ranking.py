"""Chooses the recommended route and which three to show."""

from .geo import similarity

TOO_SIMILAR = 0.8
VERY_SLOW = 1.5  # times the fastest; such routes only fill a spare place as a last resort


def rank_key(score):
    """The brief's order: Severe miles, High miles, average risk, then travel time.

    A route that is Low all the way always beats one that is not. Otherwise averages
    are compared to one decimal, so a trivial difference (1.02 against 1.03) counts as
    a tie and does not send the driver hours out of their way.
    """
    average = 9 if score.average_risk is None else round(score.average_risk, 1)
    return (
        score.severe_miles,
        score.high_miles,
        score.status != "clear",
        average,
        score.seconds,
    )


def rank(scores):
    """All routes, best first: fully checked, then partly checked, then blocked."""
    group = {"clear": 0, "caution": 0, "incomplete": 1, "blocked": 2}
    return sorted(scores, key=lambda s: (group[s.status], *rank_key(s)))


def recommend(scores):
    """Best route that is not blocked, or None when there is no safe route."""
    best = next(iter(rank(scores)), None)
    return None if best is None or best.status == "blocked" else best


def choose_display(routes, scores, must_show, count=3):
    """Route IDs to show: the important ones, then the next best that look different.

    Length never affects the recommendation, only which extra routes are worth showing.
    """
    by_id = {route.id: route for route in routes}
    limit = min(route.seconds for route in routes) * VERY_SLOW
    ranked = sorted((s.route_id for s in rank(scores)), key=lambda i: by_id[i].seconds > limit)
    chosen = list(dict.fromkeys(route_id for route_id in must_show if route_id))[:count]
    leftovers = []
    for route_id in ranked:
        if route_id in chosen:
            continue
        if len(chosen) >= count:
            break
        if any(similarity(by_id[route_id], by_id[c]) > TOO_SIMILAR for c in chosen):
            leftovers.append(route_id)
        else:
            chosen.append(route_id)
    return chosen + leftovers[: count - len(chosen)]
