"""The agents. Each one has its own key and decides by itself whom to work with."""

from . import reading, rules
from .city import CRITICAL_DEADLINE, practice_requests
from .identity import KeyPair, Owner, Profile, make_envelope
from .network import Contract, Halted, Network
from .planning import plan_routes


class NoPartner(Exception):
    """Nobody suitable is available, so a human has to decide."""


class Agent:
    name = "Agent"
    description = ""
    skills: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()

    def __init__(self, owner: Owner, name: str | None = None):
        self.name = name or self.name
        self.owner = owner
        self.keys = KeyPair()
        self.profile = Profile(
            self.name, self.description, self.skills, self.permissions,
            self.keys.public, owner.name, owner.keys.public,
        )
        self.id = self.profile.agent_id

    def join(self, network: Network, peers: dict, on_step) -> None:
        self.network = network
        self.peers = peers  # how a hired agent gets its job; the network checks every step
        self.on_step = on_step
        challenge = network.new_challenge()
        self.session = network.join(
            self.profile, self.id, challenge,
            proof=self.keys.sign({"join": challenge}),
            owner_signature=self.owner.keys.sign(self.profile.to_dict()),
        )
        peers[self.id] = self

    def send(self, kind: str, **body):
        return self.network.send(self.session, make_envelope(self.keys, self.id, kind, body))

    # As a client -----------------------------------------------------------

    def hire_until_passed(self, skill: str, work_input: dict) -> Contract:
        """Find the best partner. If its work fails, move on to the next one."""
        tried: set[str] = set()
        while True:
            candidates = self.network.discover(self.session, skill, tried)
            if not candidates or candidates[0].refusal:
                raise NoPartner(f"{self.name} found nobody to {skill.replace('_', ' ')}. {_compare(candidates)}")
            best = candidates[0]
            contract = self.hire(best.agent_id, skill, work_input, why=_compare(candidates))
            if contract.status == "passed":
                return contract
            tried.add(best.agent_id)

    def hire(self, worker_id: str, skill: str, work_input: dict, why: str, practice=False) -> Contract:
        contract_id = self.send(
            "offer", worker=worker_id, skill=skill, input=work_input, why=why, practice=practice
        )
        self.on_step("hired", self, contract_id)
        try:
            self.peers[worker_id].do_job(contract_id)
        except Halted as stop:
            if stop.agent_id != worker_id:
                raise
        return self.network.read_contract(self.session, contract_id)

    # As a worker -----------------------------------------------------------

    def do_job(self, contract_id: str) -> None:
        self.send("accept", contract=contract_id)
        self.on_step("accepted", self, contract_id)
        contract = self.network.read_contract(self.session, contract_id)
        output, summary, why = self.perform(contract)
        self.send("deliver", contract=contract_id, output=output, summary=summary, why=why)
        self.on_step("delivered", self, contract_id)
        if contract.skill != "verify_work":
            self.hire_until_passed("verify_work", {"subject": contract_id})

    def perform(self, contract: Contract) -> tuple[dict, str, str]:
        """Do the work. Returns the output, what was done and why."""
        raise NotImplementedError


class ReliefDesk(Agent):
    """How the human operators ask for help. It hires, but does no work itself."""

    name = "Relief Desk"
    description = "The human team that asks for help."


class Reader(Agent):
    name = "Reader"
    description = "Turns residents' messages into a list of requests."
    skills = ("read_messages",)
    permissions = ("messages:read",)

    def perform(self, contract):
        messages = self.network.read_resource(self.session, "messages")
        why = "It read them with keyword rules (simulated mode)."
        facts = None
        if reading.model_is_configured():
            try:
                facts = reading.read_with_model(messages)
                why = "It read them with a language model."
            except reading.ModelFailed as problem:
                why = f"{problem} It used keyword rules instead."
        output = reading.merge(facts or reading.read_with_rules(messages))
        summary = f"Turned {len(messages)} messages into {len(output['requests'])} requests."
        return output, summary, why

    def give_practice_job(self, worker_id: str, seed: int) -> Contract:
        return self.hire(
            worker_id, "plan_routes", {"requests": practice_requests(seed)},
            why="A practice job, so that a newcomer can prove itself.", practice=True,
        )


class Planner(Agent):
    name = "Route Planner"
    description = "Shares requests between vans and orders the stops."
    skills = ("plan_routes",)
    permissions = ("routes:propose",)

    def perform(self, contract):
        requests = contract.input["requests"]
        output = plan_routes(requests)
        critical = [one["place"] for one in requests if one["urgency"] == "critical"]
        why = "Nothing is critical, so it cuts the total waiting time."
        if critical:
            why = f"{' and '.join(critical)} must get help within {CRITICAL_DEADLINE} minutes."
        return output, f"Planned {len(requests)} deliveries with {len(output['routes'])} vans.", why


class Verifier(Agent):
    name = "Verifier"
    description = "Checks other agents' work against public rules."
    skills = ("verify_work",)
    permissions = ("work:verify",)

    def perform(self, contract):
        subject = self.network.read_contract(self.session, contract.input["subject"])
        problems = rules.check(subject.skill, subject.input, subject.output)
        worker = self.network.name(subject.worker)
        output = {"passed": not problems, "problems": problems}
        if problems:
            return output, f"Rejected the work of {worker}.", " ".join(problems)
        return output, f"Approved the work of {worker}.", "It passes every public rule."


class WeatherWatch(Agent):
    """A bystander with another skill, so that discovery has something to rule out."""

    name = "Weather Watch"
    description = "Forecasts rain. It cannot help with this mission."
    skills = ("forecast_rain",)


def _compare(candidates) -> str:
    if not candidates:
        return "No agent has this skill."
    parts = [
        f"{one.name} {one.reputation:.0f}" + (f" ({one.refusal})" if one.refusal else "")
        for one in candidates[:4]
    ]
    if len(candidates) > 4:
        parts.append(f"{len(candidates) - 4} more")
    return f"Best reputation among: {', '.join(parts)}."
