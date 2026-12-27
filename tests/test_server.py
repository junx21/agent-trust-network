"""The control room's buttons."""

import time

import pytest
from fastapi.testclient import TestClient

from atn.server import create_app


def wait_until(client, condition, seconds=10):
    deadline = time.time() + seconds
    while time.time() < deadline:
        state = client.get("/api/state").json()
        if condition(state):
            return state
        time.sleep(0.02)
    raise AssertionError("It took too long.")


def finished(state):
    return not state["running"]


@pytest.mark.parametrize("scenario", ["impersonation", "fake_reviews", "bad_work"])
def test_attack_buttons_give_a_report(scenario):
    client = TestClient(create_app(pace=0))
    assert client.post(f"/api/run/{scenario}").status_code == 200
    state = wait_until(client, finished)
    assert state["report"]["survived"]
    assert state["log_intact"]


def test_stop_button_works_in_the_middle_of_a_mission():
    client = TestClient(create_app(pace=0.1))
    client.post("/api/run/mission")
    wait_until(client, lambda state: state["contracts"])
    client.post("/api/stop")
    state = wait_until(client, finished)
    assert state["mission"]["status"] == "stopped"
    assert state["mission"]["routes"] == []

    client.post("/api/allow")
    client.post("/api/run/mission")
    assert wait_until(client, finished)["mission"]["status"] == "completed"


@pytest.mark.parametrize("scenario", ["impersonation", "fake_reviews", "bad_work"])
def test_attacks_can_be_stopped_too(scenario):
    client = TestClient(create_app(pace=0.1))
    client.post(f"/api/run/{scenario}")
    wait_until(client, lambda state: state["contracts"])
    client.post("/api/stop")
    state = wait_until(client, finished)
    assert state["report"] is None
    assert "stopped" in state["notice"]


def test_only_one_thing_runs_at_a_time():
    client = TestClient(create_app(pace=0.1))
    client.post("/api/run/mission")
    assert client.post("/api/run/bad_work").status_code == 409
    assert client.post("/api/reset").status_code == 409
    client.post("/api/stop")
    wait_until(client, finished)
    assert client.post("/api/reset").status_code == 200


def test_pause_and_resume_one_agent():
    client = TestClient(create_app(pace=0))
    planner = next(
        one["id"] for one in client.get("/api/state").json()["agents"] if one["name"] == "Route Planner"
    )
    assert client.post(f"/api/agents/{planner}/pause").status_code == 200
    assert client.post(f"/api/agents/{planner}/pause").status_code == 409
    client.post("/api/run/mission")
    assert wait_until(client, finished)["mission"]["status"] == "needs a human"
    assert client.post(f"/api/agents/{planner}/resume").status_code == 200
    assert client.post("/api/agents/nobody/pause").status_code == 404


def test_residents_messages_never_reach_the_page():
    client = TestClient(create_app(pace=0))
    client.post("/api/run/mission")
    wait_until(client, finished)
    assert "please hurry" not in client.get("/api/state").text
