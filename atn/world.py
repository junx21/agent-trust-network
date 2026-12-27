"""Sets up Port Alder's network and runs the relief mission on it."""

from .agents import Agent, NoPartner, Planner, Reader, ReliefDesk, Verifier, WeatherWatch
from .city import MESSAGES
from .identity import Owner
from .network import Halted, Network
from .reading import sample_message_ids


class World:
    """A network with its honest agents. Attacks bring their own bad ones."""

    def __init__(self, on_step=lambda step, agent, contract_id: None):
        self.on_step = on_step
        vouched = {
            name: Owner(name)
            for name in ("Port Alder Council", "Red Kite Volunteers", "Alder Transit", "Civic Audit Lab", "Harbour Met")
        }
        self.network = Network({owner.keys.public for owner in vouched.values()})
        self.network.add_resource("messages", "messages:read", MESSAGES)
        self.peers: dict[str, Agent] = {}

        self.desk = self.add(ReliefDesk(vouched["Port Alder Council"]))
        self.reader = self.add(Reader(vouched["Red Kite Volunteers"]))
        self.planner = self.add(Planner(vouched["Alder Transit"]))
        self.verifier = self.add(Verifier(vouched["Civic Audit Lab"]))
        self.add(WeatherWatch(vouched["Harbour Met"]))
        # Honest and capable, but nobody knows it yet.
        self.add(Planner(Owner("Nadia's Garage"), name="Rookie Routes"))

        self.mission = {"status": "waiting", "note": "", "requests": [], "routes": []}

    def add(self, agent: Agent) -> Agent:
        agent.join(self.network, self.peers, lambda *step: self.on_step(*step))
        return agent

    def score(self, agent: Agent) -> float:
        return self.network.trust.scores[agent.id]

    def run_mission(self) -> dict:
        """The desk hires a reader, the reader finds a planner, and all work gets checked."""
        self.mission = {"status": "running", "note": "", "requests": [], "routes": []}
        try:
            read = self.desk.hire_until_passed("read_messages", {"message_ids": sample_message_ids()})
            self.mission["requests"] = read.output["requests"]
            reader = self.peers[read.worker]
            plan = reader.hire_until_passed("plan_routes", {"requests": read.output["requests"]})
            self.mission["routes"] = plan.output["routes"]
            self._finish("completed", "The checked plan is ready for the vans.", "good")
        except Halted as stop:
            self._finish("stopped", str(stop), "warning")
        except NoPartner as problem:
            self._finish("needs a human", str(problem), "warning")
        return self.mission

    def _finish(self, status: str, note: str, level: str) -> None:
        self.network.cancel_unfinished()
        self.mission.update(status=status, note=note)
        self.network.log.add("Network", "mission", f"Mission {status}.", note, level)
