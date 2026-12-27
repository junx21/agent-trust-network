"""The three agents working together, and humans stopping them."""

import pytest

from atn import rules
from atn.agents import Planner, Reader
from atn.city import practice_requests
from atn.identity import Owner
from atn.network import Refused
from atn.planning import plan_routes
from atn.reading import merge, read_with_rules, sample_message_ids
from atn.city import MESSAGES
from atn.world import World

# What a person reading the messages would write down.
EXPECTED = {
    "River Street": (4, "high"),
    "Alder Hospital": (18, "critical"),
    "Fern Hill School": (9, "normal"),
    "Mill Lane": (5, "normal"),
    "Elm Care Home": (11, "high"),
    "Old Harbour": (7, "high"),
    "Lock Cottages": (2, "critical"),
    "Tanner Row": (3, "normal"),
    "Market Hall": (8, "normal"),
    "Orchard Estate": (5, "high"),
}


def actions(world, actor):
    return [entry["action"] for entry in world.network.log.entries if entry["actor"] == actor]


def test_mission_completes_and_everyone_who_worked_gains():
    world = World()
    mission = world.run_mission()
    assert mission["status"] == "completed"
    assert rules.check("plan_routes", mission, mission) == []
    for agent in (world.reader, world.planner, world.verifier):
        assert world.score(agent) > 60
    assert world.network.log.is_intact()


def test_sample_messages_are_read_correctly():
    result = merge(read_with_rules(MESSAGES))
    found = {one["place"]: (one["people"], one["urgency"]) for one in result["requests"]}
    assert found == EXPECTED
    assert result["no_help_needed"] == ["m05"]


def test_agents_choose_each_other_and_say_why():
    world = World()
    world.run_mission()
    hires = [entry for entry in world.network.log.entries if entry["action"] == "hired"]
    assert [entry["actor"] for entry in hires] == ["Relief Desk", "Reader", "Reader", "Route Planner"]
    assert "Rookie Routes 10 (unproven)" in hires[2]["why"]


def test_planner_cannot_read_private_messages():
    world = World()
    with pytest.raises(Refused, match="messages:read"):
        world.network.read_resource(world.planner.session, "messages")


def test_unknown_owner_never_gets_the_sensitive_permission():
    world = World()
    snoop = world.add(Reader(Owner("Nobody"), name="Snoop"))
    with pytest.raises(Refused, match="messages:read"):
        world.network.read_resource(snoop.session, "messages")


def test_outsiders_cannot_read_a_contract():
    world = World()
    world.run_mission()
    rookie = next(agent for agent in world.peers.values() if agent.name == "Rookie Routes")
    with pytest.raises(Refused, match="other agents"):
        world.network.read_contract(rookie.session, "c001")


def test_worker_cannot_edit_the_job_it_was_given():
    """Removing the hospital from the request list must not make a bad plan pass."""

    class Cheater(Planner):
        def perform(self, contract):
            contract.input["requests"].pop(1)
            return super().perform(contract)

    world = World()
    cheater = world.add(Cheater(Owner("Cheater"), name="Cheater"))
    contract = world.reader.give_practice_job(cheater.id, seed=1)
    assert contract.status == "failed"


def test_paused_agent_is_not_hired():
    world = World()
    world.network.pause(world.planner.id)
    mission = world.run_mission()
    assert mission["status"] == "needs a human"
    assert "Route Planner 60 (paused)" in mission["note"]
    world.network.resume(world.planner.id)
    assert world.run_mission()["status"] == "completed"


@pytest.mark.parametrize("role", ["reader", "planner", "verifier"])
@pytest.mark.parametrize("moment", ["hired", "accepted", "delivered"])
def test_pausing_anyone_at_any_moment_never_costs_reputation(role, moment):
    world = World()

    def pause_once(step, agent, contract_id):
        target = getattr(world, role)
        if step == moment and world.network.members[target.id].status == "active":
            world.network.pause(target.id)

    world.on_step = pause_once
    assert world.run_mission()["status"] in ("stopped", "needs a human")
    for agent in (world.reader, world.planner, world.verifier):
        assert world.score(agent) >= 60


def test_stop_everything_in_the_middle_of_a_mission():
    world = World()

    def stop_at_planning(step, agent, contract_id):
        if step == "accepted" and agent is world.planner:
            world.network.stop_everything()

    world.on_step = stop_at_planning
    mission = world.run_mission()
    assert mission["status"] == "stopped"
    assert mission["routes"] == []
    assert "delivered" not in actions(world, "Route Planner")

    world.on_step = lambda *step: None
    world.network.allow_again()
    assert world.run_mission()["status"] == "completed"


@pytest.mark.parametrize("seed", range(50))
def test_planner_solves_every_practice_job(seed):
    requests = practice_requests(seed)
    assert rules.check("plan_routes", {"requests": requests}, plan_routes(requests)) == []


def good_plan():
    requests = merge(read_with_rules(MESSAGES))["requests"]
    return {"requests": requests}, plan_routes(requests)


def test_rules_catch_each_kind_of_bad_plan():
    work, plan = good_plan()
    plan["routes"][0]["stops"].pop()
    assert "gets no help" in rules.check("plan_routes", work, plan)[0]

    work, plan = good_plan()
    plan["routes"][0]["stops"].append("somewhere-else")
    assert "nobody asked for" in rules.check("plan_routes", work, plan)[0]

    work, plan = good_plan()
    everything = [stop for route in plan["routes"] for stop in route["stops"]]
    problems = " ".join(rules.check("plan_routes", work, {"routes": [{"van": "Van 1", "stops": everything}]}))
    assert "more than it can hold" in problems and "too late" in problems

    assert rules.check("plan_routes", work, {}) != []
    assert rules.check("plan_routes", work, {"routes": "trust me"}) != []


def test_rules_catch_a_forgotten_message():
    reading = merge(read_with_rules(MESSAGES))
    reading["requests"].pop()
    assert rules.check("read_messages", {"message_ids": sample_message_ids()}, reading) != []
