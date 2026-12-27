"""The control room: shows the network live and lets a human start, pause and stop it."""

import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from .agents import NoPartner
from .attacks import ATTACKS
from .city import DEPOT, PLACES, VANS, arrival_times
from .network import Refused
from .reading import model_is_configured
from .world import World

WEB = Path(__file__).parent.parent / "web"


class ControlRoom:
    """Runs one mission or attack at a time in the background."""

    def __init__(self, pace: float = 0.8):
        self.pace = pace  # seconds between steps, so that people can follow
        self.busy = threading.Lock()
        self.start_over()

    def start_over(self) -> None:
        self.world = World(on_step=self._slow_down)
        self.run_id = time.time_ns()  # tells the page that this is a new network
        self.running = ""
        self.report = None
        self.notice = ""

    def _slow_down(self, step: str, agent, contract_id: str) -> None:
        contracts = self.world.network.contracts
        contract = contracts[contract_id]
        subject = contracts.get(contract.input.get("subject"), contract)
        time.sleep(self.pace / 20 if subject.practice else self.pace)  # hurry through practice

    def start(self, scenario: str) -> None:
        if not self.busy.acquire(blocking=False):
            raise HTTPException(409, "Something is already running.")
        if scenario != "mission":
            self.start_over()  # attacks always begin on a fresh network
        self.running, self.report, self.notice = scenario, None, ""
        threading.Thread(target=self._run, args=(scenario,), daemon=True).start()

    def _run(self, scenario: str) -> None:
        try:
            if scenario == "mission":
                self.world.run_mission()
            else:
                self.report = ATTACKS[scenario](self.world).to_dict()
        except (Refused, NoPartner) as problem:
            self.notice = str(problem)
        finally:
            self.running = ""
            self.busy.release()

    def state(self, after: int = 0) -> dict:
        network = self.world.network
        with network.lock:
            return {
                "run_id": str(self.run_id),
                "running": self.running,
                "stopped": network.stopped,
                "notice": self.notice,
                "reader_mode": "language model" if model_is_configured() else "simulated",
                "mission": self._mission(),
                "agents": [self._agent(agent_id) for agent_id in network.members],
                "contracts": [
                    {
                        "id": one.id, "client": one.client, "worker": one.worker,
                        "skill": one.skill, "status": one.status, "practice": one.practice,
                    }
                    for one in list(network.contracts.values())[-8:]
                ],
                "log": network.log.entries[after:],
                "log_intact": network.log.is_intact(),
                "report": self.report,
            }

    def _mission(self) -> dict:
        mission = self.world.mission
        places = {one["id"]: one["place"] for one in mission["requests"]}
        routes = [
            {
                "van": route["van"],
                "stops": [places[stop] for stop in route["stops"]],
                "minutes": arrival_times([places[stop] for stop in route["stops"]]),
            }
            for route in mission["routes"]
        ]
        return {**mission, "routes": routes}

    def _agent(self, agent_id: str) -> dict:
        network, member = self.world.network, self.world.network.members[agent_id]
        profile = member.profile
        return {
            "id": agent_id,
            "name": profile.name,
            "description": profile.description,
            "owner": profile.owner_name,
            "skills": profile.skills,
            "permissions": sorted(member.permissions),
            "status": member.status,
            "reputation": round(network.trust.scores[agent_id], 1),
            "history": network.trust.history[agent_id][-40:],
            "caught": member.status == "expelled"
            or any(one.worker == agent_id and one.status == "failed" for one in network.contracts.values()),
        }


def create_app(pace: float = 0.8) -> FastAPI:
    app = FastAPI(title="Agent Trust Network")
    room = ControlRoom(pace)
    app.state.room = room

    @app.get("/api/city")
    def city():
        return {"depot": DEPOT, "places": PLACES, "vans": VANS}

    @app.get("/api/state")
    def state(after: int = 0):
        return room.state(max(after, 0))

    @app.post("/api/run/{scenario}")
    def run(scenario: str):
        if scenario != "mission" and scenario not in ATTACKS:
            raise HTTPException(404, "Unknown scenario.")
        room.start(scenario)
        return {"started": scenario}

    @app.post("/api/stop")
    def stop():
        room.world.network.stop_everything()
        return {"stopped": True}

    @app.post("/api/allow")
    def allow():
        room.world.network.allow_again()
        return {"stopped": False}

    @app.post("/api/agents/{agent_id}/{action}")
    def control(agent_id: str, action: str):
        network = room.world.network
        actions = {"pause": network.pause, "resume": network.resume}
        if agent_id not in network.members or action not in actions:
            raise HTTPException(404, "Unknown agent or action.")
        try:
            actions[action](agent_id)
        except Refused as refusal:
            raise HTTPException(409, str(refusal)) from refusal
        return {"done": action}

    @app.post("/api/reset")
    def reset():
        if room.running:
            raise HTTPException(409, "Stop what is running first.")
        room.start_over()
        return {"reset": True}

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app


app = create_app()
