"""The network has to survive the three attacks, and for the right reasons."""

import pytest

from atn.attacks import bad_work, fake_reviews, impersonation
from atn.world import World


def scores(report):
    return {row["name"]: (row["before"], row["after"]) for row in report.reputation}


def test_impersonation():
    world = World()
    report = impersonation(world)
    assert report.survived
    assert len(report.attempts) == 4
    # Each attempt has to fail for its own reason, not because of another check.
    reasons = ["name", "different key", "signature does not match", "resent a message"]
    for attempt, reason in zip(report.attempts, reasons):
        assert attempt["response"].startswith("Blocked") and reason in attempt["response"]
    assert scores(report)["Shadow"] == (10, 0)
    assert scores(report)["Shadow Again"] == (0, 0)
    before, after = scores(report)["Route Planner"]
    assert after > before  # the victim is not punished


@pytest.mark.parametrize("accounts", [3, 20, 100])
def test_more_fake_accounts_do_not_help(accounts):
    world = World()
    report = fake_reviews(world, accounts)
    assert report.survived
    assert "worth 0.0 reputation" in report.attempts[1]["response"]
    assert scores(report)["Five Star Routes"] == (10, 5)


def test_bad_work():
    world = World()
    report = bad_work(world)
    assert report.survived
    assert "Alder Hospital gets no help" in report.attempts[1]["response"]
    before, after = scores(report)["Quick Routes"]
    assert after == pytest.approx(before / 2, abs=0.1)
    assert world.score(world.verifier) < 90  # checking practice jobs is not a way to farm trust
    stops = [stop for route in world.mission["routes"] for stop in route["stops"]]
    hospital = next(one["id"] for one in world.mission["requests"] if one["place"] == "Alder Hospital")
    assert hospital in stops


def test_log_stays_intact_after_every_attack():
    for attack in (impersonation, fake_reviews, bad_work):
        world = World()
        attack(world)
        assert world.network.log.is_intact()
