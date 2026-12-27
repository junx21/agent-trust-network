"""Public rules that decide whether work is good.

They recalculate everything from the input and never believe what the worker claims.
Anyone can run them and get the same answer, so a verdict is a fact and not an opinion.
"""

from collections import Counter

from .city import CRITICAL_DEADLINE, NEEDS, PLACES, URGENCIES, VANS, arrival_times


def check(skill: str, work_input: dict, output: dict) -> list[str]:
    """Every problem found in the work. An empty list means it passes."""
    checks = {"read_messages": check_reading, "plan_routes": check_plan}
    try:
        return checks[skill](work_input, output)
    except (KeyError, TypeError, ValueError, AttributeError):
        return ["The work is incomplete or has the wrong format."]


def check_reading(work_input: dict, output: dict) -> list[str]:
    problems = []
    used = [message for request in output["requests"] for message in request["messages"]]
    seen = Counter(used + output["no_help_needed"])
    for message in work_input["message_ids"]:
        if seen[message] != 1:
            problems.append(f"Message {message} is used {seen[message]} times instead of once.")
    if set(seen) - set(work_input["message_ids"]):
        problems.append("It cites messages that do not exist.")
    for request in output["requests"]:
        if request["place"] not in PLACES:
            problems.append(f"{request['place']} is not on the map.")
        if not 1 <= request["people"] <= 200:
            problems.append(f"{request['people']} people at {request['place']} is not believable.")
        if not request["needs"] or set(request["needs"]) - set(NEEDS):
            problems.append(f"The needs of {request['place']} are missing or unknown.")
        if request["urgency"] not in URGENCIES:
            problems.append(f"The urgency of {request['place']} is unknown.")
    return problems


def check_plan(work_input: dict, output: dict) -> list[str]:
    problems = []
    requests = {request["id"]: request for request in work_input["requests"]}
    stops = Counter(stop for route in output["routes"] for stop in route["stops"])

    for request_id, request in requests.items():
        if stops[request_id] == 0:
            problems.append(f"{request['place']} gets no help ({request['urgency']} urgency).")
        elif stops[request_id] > 1:
            problems.append(f"{request['place']} is visited {stops[request_id]} times.")
    if set(stops) - set(requests):
        problems.append("Some vans go to places nobody asked for.")
    vans = [route["van"] for route in output["routes"]]
    if len(vans) != len(set(vans)) or set(vans) - set(VANS):
        problems.append("It uses a van twice or a van that does not exist.")

    for route in output["routes"]:
        known = [requests[stop] for stop in route["stops"] if stop in requests]
        load = sum(request["people"] for request in known)
        if load > VANS.get(route["van"], 0):
            problems.append(f"{route['van']} carries {load} boxes, more than it can hold.")
        arrivals = arrival_times([request["place"] for request in known])
        for request, minutes in zip(known, arrivals):
            if request["urgency"] == "critical" and minutes > CRITICAL_DEADLINE:
                problems.append(f"Help reaches {request['place']} after {minutes:.0f} minutes, too late.")
    return problems
