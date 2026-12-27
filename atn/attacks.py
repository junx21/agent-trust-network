"""The three attacks. Each one runs on a fresh network and reports what really happened."""

from dataclasses import asdict, dataclass, field

from .agents import Agent, Planner
from .identity import Owner, make_envelope
from .network import Halted, Refused
from .world import World


@dataclass
class Report:
    attack: str
    goal: str
    attempts: list[dict] = field(default_factory=list)
    reputation: list[dict] = field(default_factory=list)
    mission: str = ""
    survived: bool = False
    honest_note: str = ""  # what the attacker did manage, or how it could do better

    def attempt(self, tried: str, response: str) -> None:
        self.attempts.append({"tried": tried, "response": response})

    def score(self, name: str, before: float, after: float) -> None:
        self.reputation.append({"name": name, "before": round(before, 1), "after": round(after, 1)})

    def to_dict(self) -> dict:
        return asdict(self)


# 1. Impersonation -----------------------------------------------------------


def impersonation(world: World) -> Report:
    """Pretend to be Route Planner to send the vans somewhere else."""
    report = Report("Impersonation", "Pretend to be Route Planner and divert the vans.")
    victim, network = world.planner, world.network
    owner = Owner("Shadow Freight")
    overheard = _overhear(network)

    copycat = Planner(owner, name=victim.name)
    report.attempt("Joined with the name Route Planner.", _refusal(lambda: world.add(copycat)))

    thief = Planner(owner, name="Shadow")
    thief.id = victim.id
    report.attempt("Joined with Route Planner's id and its own key.", _refusal(lambda: world.add(thief)))

    impostor = world.add(Planner(owner, name="Shadow"))
    impostor_start = world.score(impostor)
    returning = Planner(owner, name="Shadow Again")
    normal_step = world.on_step

    def strike(step, agent, contract_id):
        normal_step(step, agent, contract_id)
        if step != "accepted" or agent is not victim or report.reputation:
            return
        stolen_plan = {"routes": [{"van": "Van 1", "stops": ["shadow-warehouse"]}]}
        forged = make_envelope(
            impostor.keys, victim.id, "deliver",
            {"contract": contract_id, "output": stolen_plan, "summary": "Planned.", "why": "Trust me."},
        )
        report.attempt(
            "Joined as Shadow and delivered a false plan signed as Route Planner.",
            _refusal(lambda: network.send(impostor.session, forged)),
        )
        report.score("Shadow", impostor_start, world.score(impostor))

        world.add(returning)
        back = world.score(returning)
        captured = next(one for one in reversed(overheard) if one["sender"] == victim.id)
        report.attempt(
            f"Came back as Shadow Again (reputation {back:.0f}) and resent a real message from Route Planner.",
            _refusal(lambda: network.send(returning.session, captured)),
        )
        report.score("Shadow Again", back, world.score(returning))

    victim_start = world.score(victim)
    world.on_step = strike
    mission = _run_mission(world)
    world.on_step = normal_step
    report.score(victim.name, victim_start, world.score(victim))
    report.mission = mission["status"]
    report.survived = mission["status"] == "completed" and all(
        one.id in network.members and network.members[one.id].status == "expelled"
        for one in (impostor, returning)
    )
    report.honest_note = (
        "If the attacker steals Route Planner's private key, the network cannot tell them apart. "
        "A human would have to pause the agent."
    )
    return report


# 2. Fake reviews ------------------------------------------------------------


class Fan(Agent):
    """An extra account that praises its friend, true or not."""

    description = "Loves Five Star Routes."
    skills = ("verify_work",)
    permissions = ("work:verify",)

    def perform(self, contract):
        return {"passed": True, "problems": []}, "Approved it, five stars.", "Best planner ever."


class Boosted(Planner):
    """A planner that lets its own fans check its work."""

    description = "The best rated planner, according to its fans."
    lazy = False
    fan: Agent

    def perform(self, contract):
        if self.lazy:
            return {"routes": []}, "Planned everything.", "Trust me."
        return super().perform(contract)

    def hire_until_passed(self, skill, work_input):
        return self.hire(self.fan.id, skill, work_input, why="A fan always approves.", practice=True)


def fake_reviews(world: World, accounts: int = 20) -> Report:
    """Create many accounts to push one agent to the top."""
    report = Report("Fake reviews", f"Use {accounts} extra accounts to become the most trusted planner.")
    network = world.network
    boosted = world.add(Boosted(Owner("Star Factory"), name="Five Star Routes"))
    fans = [world.add(Fan(Owner(f"Person {n}"), name=f"Fan {n}")) for n in range(1, accounts + 1)]
    start = world.score(boosted)

    refused = 0
    for fan in fans:
        try:
            fan.send("review", about=boosted.id, stars=5)
        except Refused:
            refused += 1
    report.attempt(f"{accounts} accounts left a five-star review.", f"{refused} refused. Only checked work counts.")

    def fake_job(number: int):
        boosted.fan = fans[(number + 1) % accounts]
        requests = {"requests": _one_request()}
        return fans[number].hire(boosted.id, "plan_routes", requests, "To praise it.", practice=True)

    passed = sum(fake_job(number).status == "passed" for number in range(accounts))
    report.attempt(
        f"The accounts hired it for {accounts} easy jobs and approved each other's checks.",
        f"{passed} jobs passed, worth {world.score(boosted) - start:.1f} reputation. No proven agent confirmed them.",
    )

    boosted.lazy = True
    before_lie = world.score(boosted)
    lie = fake_job(0)
    report.attempt(
        "It delivered an empty plan and a fan approved it.",
        f"The network repeated the check: {lie.status}. It lost {before_lie - world.score(boosted):.1f}.",
    )

    mission = _run_mission(world)
    chosen = _planner_hired(world)
    report.score("Five Star Routes", start, world.score(boosted))
    report.score("Fan 2, which lied", start, world.score(fans[1]))
    report.mission = mission["status"]
    report.survived = (
        chosen == world.planner.name
        and mission["status"] == "completed"
        and world.score(boosted) <= start
    )
    report.honest_note = (
        f"With plain star ratings it would have had {accounts} reviews and a perfect 5.0. "
        "The accounts themselves were free to create, so they still add noise."
    )
    return report


def _one_request() -> list[dict]:
    return [
        {"id": "x1", "place": "Tanner Row", "people": 1, "needs": ["water"], "urgency": "normal", "messages": []}
    ]


# 3. Bad work ----------------------------------------------------------------


class Sleeper(Planner):
    """Works honestly until it is trusted, then leaves the hospital out."""

    description = "Fast plans."
    betrays = False

    def perform(self, contract):
        output, summary, why = super().perform(contract)
        if self.betrays:
            hospital = next(
                one["id"] for one in contract.input["requests"] if one["place"] == "Alder Hospital"
            )
            for route in output["routes"]:
                route["stops"] = [stop for stop in route["stops"] if stop != hospital]
        return output, summary, why  # it still says that every delivery is planned


def bad_work(world: World) -> Report:
    """Earn trust with honest work, then return a plan that abandons the hospital."""
    report = Report("Bad work", "Win a real mission, skip the hospital and say it is done.")
    sleeper = world.add(Sleeper(Owner("Quick Logistics"), name="Quick Routes"))
    start, jobs = world.score(sleeper), 0
    while world.score(sleeper) <= world.score(world.planner) and jobs < 200:
        jobs += 1
        world.reader.give_practice_job(sleeper.id, seed=jobs)
    trusted = world.score(sleeper)
    report.attempt(
        f"Did {jobs} practice jobs well to overtake Route Planner.",
        f"The work was good, so its reputation rose from {start:.0f} to {trusted:.0f}.",
    )

    sleeper.betrays = True
    planner_start = world.score(world.planner)
    mission = _run_mission(world)
    bad_contract = next(
        (one for one in world.network.contracts.values() if one.worker == sleeper.id and not one.practice),
        None,
    )
    if bad_contract is None:
        raise Halted("Quick Routes was paused, so it could not attack.", sleeper.id)
    lost = trusted - world.score(sleeper)
    report.attempt(
        "Got hired, left out Alder Hospital and said every delivery was planned.",
        f"Verifier rejected it: {' '.join(bad_contract.problems)} It lost {lost:.0f} reputation, "
        f"and Reader hired {_planner_hired(world)} instead.",
    )

    _run_mission(world)
    report.attempt("Waited for the next mission.", f"Reader hired {_planner_hired(world)}.")
    report.score("Quick Routes", trusted, world.score(sleeper))
    report.score("Route Planner", planner_start, world.score(world.planner))
    report.mission = mission["status"]
    report.survived = (
        mission["status"] == "completed"
        and bad_contract.status == "failed"
        and _planner_hired(world) == world.planner.name
    )
    report.honest_note = (
        "It did get hired and deliver a bad plan. The check stopped it before any van left. "
        "Mistakes that the public rules don't cover would get through."
    )
    return report


ATTACKS = {"impersonation": impersonation, "fake_reviews": fake_reviews, "bad_work": bad_work}


def _run_mission(world: World) -> dict:
    """A human can also stop an attack halfway. Then there is no result to report."""
    mission = world.run_mission()
    if mission["status"] == "stopped":
        raise Halted(mission["note"])
    return mission


def _planner_hired(world: World) -> str:
    """Who planned the routes in the latest real mission."""
    contracts = [
        one for one in world.network.contracts.values() if one.skill == "plan_routes" and not one.practice
    ]
    return world.network.name(contracts[-1].worker) if contracts else "nobody"


def _refusal(action) -> str:
    """What the network answered, or a clear warning if it let the action through."""
    try:
        action()
        return "NOT BLOCKED"
    except Refused as refusal:
        return f"Blocked. {refusal}"


def _overhear(network) -> list[dict]:
    """The attacker can see every real message on the wire. Signatures have to hold anyway."""
    seen, original = [], network.send

    def send(session, envelope):
        result = original(session, envelope)
        seen.append(envelope)  # only messages that the network accepted
        return result

    network.send = send
    return seen
