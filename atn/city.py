"""Port Alder, a made-up town after a made-up flood. Every person and message is invented."""

import math
import random

# Position of each place on the map, in tenths of a kilometre.
DEPOT = (12, 14)
PLACES = {
    "Alder Hospital": (70, 20),
    "River Street": (55, 38),
    "Mill Lane": (41, 50),
    "Old Harbour": (74, 50),
    "Fern Hill School": (31, 25),
    "Tanner Row": (48, 16),
    "Station Square": (25, 42),
    "Lock Cottages": (84, 34),
    "Market Hall": (40, 34),
    "Orchard Estate": (12, 36),
    "Elm Care Home": (58, 55),
    "Chapel Green": (58, 7),
}
VANS = {"Van 1": 30, "Van 2": 30, "Van 3": 30}  # how many relief boxes each one carries

NEEDS = ("water", "food", "medicine", "blankets")
URGENCIES = ("critical", "high", "normal")

MINUTES_PER_UNIT = 0.5
UNLOADING_MINUTES = 4
CRITICAL_DEADLINE = 45  # minutes from leaving the depot

MESSAGES = [
    {"id": "m01", "text": "there are 4 of us at river street, no clean water since last night and one is a baby. please hurry"},
    {"id": "m02", "text": "Alder Hospital here. 18 patients, generator failing. We need insulin and drinking water within the hour."},
    {"id": "m03", "text": "Hi, Fern Hill School. We took in 9 people overnight. Kids are cold, any blankets?? some food too"},
    {"id": "m04", "text": "2 adults and 3 kids, mill lane, kitchen under water, nothing to eat"},
    {"id": "m05", "text": "All fine at Chapel Green, we are dry and have supplies. Help the others first!"},
    {"id": "m06", "text": "elm care home - 11 residents, most elderly, heating is off, need blankets + their medicine"},
    {"id": "m07", "text": "its me again from River Street, still 4 of us, water is really urgent now"},
    {"id": "m08", "text": "Old harbour. Seven people on the first floor, no food no water, stairs flooded"},
    {"id": "m09", "text": "My neighbour at Lock Cottages is on oxygen and the power is out, 2 people in the house. He needs a new bottle, medicine is running out"},
    {"id": "m10", "text": "Tanner Row, 3 people, could use some drinking water when you can"},
    {"id": "m11", "text": "Market hall shelter, 8 people here now, running low on food and water"},
    {"id": "m12", "text": "Orchard estate: 5 neighbours, one pregnant. No water in the taps."},
]


def minutes_between(start: tuple, end: tuple) -> float:
    return math.dist(start, end) * MINUTES_PER_UNIT


def arrival_times(places: list[str]) -> list[float]:
    """Minutes from leaving the depot until reaching each place, in order."""
    clock, position, arrivals = 0.0, DEPOT, []
    for place in places:
        clock += minutes_between(position, PLACES[place])
        arrivals.append(round(clock, 1))
        clock += UNLOADING_MINUTES
        position = PLACES[place]
    return arrivals


def practice_requests(seed: int) -> list[dict]:
    """A small random exercise for agents that have to prove themselves."""
    dice = random.Random(seed)
    return [
        {
            "id": f"p{number}",
            "place": place,
            "people": dice.randint(1, 10),
            "needs": [dice.choice(NEEDS)],
            "urgency": dice.choice(("high", "normal")),
            "messages": [],
        }
        for number, place in enumerate(dice.sample(list(PLACES), 4), start=1)
    ]
