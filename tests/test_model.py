"""The language model path, tested against a fake model so no API key is needed."""

import json

import httpx
import pytest

from atn import reading
from atn.city import MESSAGES
from atn.world import World


@pytest.fixture
def model(monkeypatch):
    """Lets a test decide what the model answers."""
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")

    def answers(content, status=200):
        body = {"choices": [{"message": {"content": content}}]}
        request = httpx.Request("POST", "http://test")
        monkeypatch.setattr(
            reading.httpx, "post", lambda *a, **k: httpx.Response(status, json=body, request=request)
        )

    return answers


def reader_reason(world):
    return next(
        entry["why"] for entry in world.network.log.entries
        if entry["actor"] == "Reader" and entry["action"] == "delivered"
    )


def test_good_answer_is_used(model):
    model("```json\n" + json.dumps({"messages": reading.read_with_rules(MESSAGES)}) + "\n```")
    world = World()
    assert world.run_mission()["status"] == "completed"
    assert "language model" in reader_reason(world)


@pytest.mark.parametrize("content", ["I cannot help", "{}", '{"messages": []}', '{"messages": 3}'])
def test_useless_answer_falls_back_to_rules(model, content):
    model(content)
    world = World()
    assert world.run_mission()["status"] == "completed"
    assert "keyword rules instead" in reader_reason(world)


def test_invented_place_is_not_accepted(model):
    facts = reading.read_with_rules(MESSAGES)
    facts[0]["place"] = "The Attacker's Warehouse"
    model(json.dumps({"messages": facts}))
    with pytest.raises(reading.ModelFailed):
        reading.read_with_model(MESSAGES)


def test_error_never_shows_the_key(model):
    model("", status=401)
    with pytest.raises(reading.ModelFailed) as error:
        reading.read_with_model(MESSAGES)
    assert "test-key" not in str(error.value)
