"""Which van takes what to whom, and in which order."""

from .city import CRITICAL_DEADLINE, PLACES, URGENCIES, VANS, arrival_times

LATE = 1000  # added per critical request that would arrive late


def plan_routes(requests: list[dict]) -> dict:
    """Add requests one by one, most urgent first, wherever they delay the least.

    This is a greedy method: quick and easy to explain, but not always the shortest plan.
    """
    routes: dict[str, list[dict]] = {van: [] for van in VANS}
    ordered = sorted(requests, key=lambda one: (URGENCIES.index(one["urgency"]), -one["people"]))
    for request in ordered:
        options = []
        for van, stops in routes.items():
            if sum(one["people"] for one in stops) + request["people"] > VANS[van]:
                continue
            for position in range(len(stops) + 1):
                longer = stops[:position] + [request] + stops[position:]
                options.append((_cost(longer) - _cost(stops), van, longer))
        if not options:
            raise ValueError(f"No van has room for {request['place']}.")
        _, van, longer = min(options, key=lambda option: option[:2])
        routes[van] = longer
    return {
        "routes": [
            {"van": van, "stops": [one["id"] for one in stops]} for van, stops in routes.items() if stops
        ]
    }


def _cost(stops: list[dict]) -> float:
    """Total waiting time of everyone on the route, weighted by urgency."""
    weights = {"critical": 6, "high": 3, "normal": 1}
    arrivals = arrival_times([one["place"] for one in stops])
    cost = 0.0
    for request, minutes in zip(stops, arrivals):
        assert request["place"] in PLACES
        cost += minutes * weights[request["urgency"]]
        if request["urgency"] == "critical" and minutes > CRITICAL_DEADLINE:
            cost += LATE
    return cost
