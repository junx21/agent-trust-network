"""The network: every agent action goes through here and is checked first.

Agents never talk to each other directly. They send signed envelopes, and the network
checks who sent them, whether they are allowed to, and whether a human said stop.
"""

import copy
import secrets
import threading
from dataclasses import dataclass, field

from . import rules
from .audit import AuditLog
from .identity import Profile, envelope_is_authentic, verify
from .trust import UNKNOWN_START, VOUCHED_START, TrustLedger

# The permission an agent needs for each kind of work.
PERMISSION_FOR = {
    "read_messages": "messages:read",
    "plan_routes": "routes:propose",
    "verify_work": "work:verify",
}
# Only granted to agents whose owner a human operator vouched for.
SENSITIVE = {"messages:read"}


class Refused(Exception):
    """The network did not allow this action."""


class Halted(Refused):
    """A human stopped this agent, or the whole network."""

    def __init__(self, text: str, agent_id: str | None = None):
        super().__init__(text)
        self.agent_id = agent_id  # None means everything is stopped


@dataclass
class Session:
    """Proof that an agent completed the join challenge."""

    agent_id: str
    token: str


@dataclass
class Member:
    profile: Profile
    permissions: set[str]
    status: str = "active"  # active, paused by a human, or expelled for fraud


@dataclass
class Contract:
    id: str
    client: str
    worker: str
    skill: str
    input: dict
    practice: bool = False
    status: str = "offered"  # accepted, delivered, passed, failed or cancelled
    stake: float = 0.0
    output: dict = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    @property
    def is_open(self) -> bool:
        return self.status in ("offered", "accepted", "delivered")


@dataclass
class Candidate:
    agent_id: str
    name: str
    reputation: float
    refusal: str = ""  # why this agent cannot take the job; empty if it can


class Network:
    def __init__(self, vouched_owner_keys: set[str]):
        self.log = AuditLog()
        self.trust = TrustLedger()
        self.members: dict[str, Member] = {}
        self.contracts: dict[str, Contract] = {}
        self.stopped = False
        self.lock = threading.RLock()
        self._vouched = set(vouched_owner_keys)
        self._flagged_owners: set[str] = set()
        self._challenges: set[str] = set()
        self._sessions: dict[str, str] = {}
        self._used_nonces: set[str] = set()
        self._resources: dict[str, tuple[str, object]] = {}

    # Joining ---------------------------------------------------------------

    def new_challenge(self) -> str:
        challenge = secrets.token_hex(16)
        self._challenges.add(challenge)
        return challenge

    def join(
        self, profile: Profile, claimed_id: str, challenge: str, proof: str, owner_signature: str
    ) -> Session:
        """Let an agent in if it proves it holds its key and its owner vouches for it."""
        with self.lock:
            if self.stopped:
                raise Halted("A human stopped every agent.")
            problem = self._join_problem(profile, claimed_id, challenge, proof, owner_signature)
            self._challenges.discard(challenge)
            if problem:
                self.log.add("Network", "join refused", f"Refused {profile.name}.", problem, "attack")
                raise Refused(problem)

            agent_id = profile.agent_id
            granted = set(profile.permissions)
            if profile.owner_key in self._vouched:
                start, reason = VOUCHED_START, "a human vouched for its owner"
            elif profile.owner_key in self._flagged_owners:
                start, reason = 0.0, "its owner already had an agent expelled"
            else:
                start, reason = UNKNOWN_START, "new and unknown"
            if profile.owner_key not in self._vouched:
                granted -= SENSITIVE

            self.members[agent_id] = Member(profile, granted)
            self.trust.open_account(agent_id, start, f"Joined: {reason}")
            session = Session(agent_id, secrets.token_hex(16))
            self._sessions[session.token] = agent_id
            self.log.add(
                profile.name, "joined", f"Joined with reputation {start:.0f}.", f"It is {reason}."
                if start == UNKNOWN_START else f"{reason[0].upper()}{reason[1:]}.",
            )
            return session

    def _join_problem(self, profile, claimed_id, challenge, proof, owner_signature) -> str:
        if challenge not in self._challenges:
            return "The join challenge is unknown or already used."
        if claimed_id != profile.agent_id:
            return "The claimed id belongs to a different key."
        if not verify(profile.public_key, {"join": challenge}, proof):
            return "It could not prove that it holds its key."
        if not verify(profile.owner_key, profile.to_dict(), owner_signature):
            return "The owner did not sign this profile."
        if profile.agent_id in self.members:
            return "This agent has already joined."
        if any(member.profile.name == profile.name for member in self.members.values()):
            return f"The name {profile.name} already belongs to another agent."
        return ""

    # Finding partners ------------------------------------------------------

    def discover(self, session: Session, skill: str, exclude: set[str] = frozenset()) -> list[Candidate]:
        """Everyone with the skill, best reputation first, with the reason if they can't work."""
        with self.lock:
            requester = self._active_member(session)
            found = []
            for agent_id, member in self.members.items():
                if skill not in member.profile.skills or agent_id == session.agent_id:
                    continue
                refusal = "already tried" if agent_id in exclude else ""
                refusal = refusal or self._cannot_take(requester, agent_id, skill, practice=False)
                found.append(
                    Candidate(agent_id, member.profile.name, self.trust.scores[agent_id], refusal)
                )
            return sorted(found, key=lambda one: (bool(one.refusal), -one.reputation, one.agent_id))

    def _cannot_take(self, client: Member, worker_id: str, skill: str, practice: bool) -> str:
        worker = self.members[worker_id]
        if worker.status != "active":
            return worker.status
        if PERMISSION_FOR[skill] not in worker.permissions:
            return f"lacks permission {PERMISSION_FOR[skill]}"
        if worker.profile.owner_key == client.profile.owner_key:
            return "same owner"
        if not practice and not self.trust.is_proven(worker_id):
            return "unproven"
        return ""

    # Working ---------------------------------------------------------------

    def send(self, session: Session, envelope: dict):
        """The only way for an agent to act. Checks the signature before anything else."""
        with self.lock:
            member = self._active_member(session)
            forgery = self._forgery(session, envelope)
            if forgery:
                self._expel(member, envelope["sender"], forgery)
                raise Refused(forgery)
            if envelope["nonce"] in self._used_nonces:
                raise Refused("This message was already used.")
            self._used_nonces.add(envelope["nonce"])
            body = copy.deepcopy(envelope["body"])  # later changes by the sender don't count

            handlers = {"offer": self._offer, "accept": self._accept, "deliver": self._deliver}
            if envelope["type"] not in handlers:
                reason = f"There is no '{envelope['type']}' message. Only checked work counts."
                self.log.add(member.profile.name, "refused", "Sent an unknown message.", reason, "warning")
                raise Refused(reason)
            return handlers[envelope["type"]](session.agent_id, body)

    def _forgery(self, session: Session, envelope: dict) -> str:
        """Why this message is not really from its sender. Empty if it is."""
        claimed = self.members.get(envelope["sender"])
        if claimed is None:
            return "The sender does not exist."
        if not envelope_is_authentic(envelope, claimed.profile.public_key):
            return f"The signature does not match {claimed.profile.name}'s key."
        if envelope["sender"] != session.agent_id:
            return f"It resent a message that {claimed.profile.name} had signed."
        return ""

    def _offer(self, client_id: str, body: dict) -> str:
        worker_id, skill, practice = body["worker"], body["skill"], body.get("practice", False)
        if worker_id not in self.members or skill not in PERMISSION_FOR:
            raise Refused("Unknown worker or skill.")
        client, worker = self.members[client_id], self.members[worker_id]
        refusal = self._cannot_take(client, worker_id, skill, practice)
        if refusal:
            raise Refused(f"{worker.profile.name} cannot take this job: {refusal}.")
        if skill == "verify_work":
            subject = self.contracts.get(body["input"]["subject"])
            if subject is None or subject.worker != client_id or subject.status != "delivered":
                raise Refused("Only delivered work can be verified, at its worker's request.")
            if practice and not subject.practice:
                raise Refused("A newcomer cannot verify a real mission.")
        contract = Contract(
            f"c{len(self.contracts) + 1:03d}", client_id, worker_id, skill, body["input"], practice
        )
        self.contracts[contract.id] = contract
        self.log.add(
            client.profile.name, "hired", f"Hired {worker.profile.name} to {_words(skill)}.", body["why"]
        )
        return contract.id

    def _accept(self, worker_id: str, body: dict) -> None:
        contract = self._own_contract(worker_id, body["contract"], "offered")
        contract.status = "accepted"
        contract.stake = self.trust.stake_for(worker_id)
        self.log.add(
            self.name(worker_id),
            "accepted",
            f"Accepted {contract.id} and staked {contract.stake:.0f} reputation.",
            "It loses the stake if the work fails the check.",
        )

    def _deliver(self, worker_id: str, body: dict) -> None:
        contract = self._own_contract(worker_id, body["contract"], "accepted")
        contract.output = body["output"]
        contract.status = "delivered"
        self.log.add(self.name(worker_id), "delivered", body["summary"], body["why"])
        if contract.skill == "verify_work":
            self._settle(contract)

    def _settle(self, check: Contract) -> None:
        """Close a verification and the work it was about.

        The rules are public, so the network repeats the check. A verifier that lies in
        either direction loses its own stake.
        """
        subject = self.contracts[check.input["subject"]]
        subject.problems = rules.check(subject.skill, subject.input, subject.output)
        verifier_was_right = check.output["passed"] == (not subject.problems)
        if not verifier_was_right:
            check.problems = ["The verdict does not match the public rules."]
        # Checking practice jobs is easy to farm, so it earns nothing. Lying still costs.
        self._close(check, reviewers=[check.client], earns=not subject.practice)
        self._close(subject, reviewers=[subject.client, check.worker])

    def _close(self, contract: Contract, reviewers: list[str], earns: bool = True) -> None:
        worker = self.name(contract.worker)
        if contract.problems:
            contract.status = "failed"
            change = self.trust.take_stake(contract.worker, contract.stake, f"Failed {contract.id}")
            self.log.add(
                "Network", "stake lost", f"{worker} loses {-change:.0f} reputation.",
                " ".join(contract.problems), "attack",
            )
            return
        contract.status = "passed"
        if not earns:
            return
        owners = {
            self.members[one].profile.owner_key for one in [contract.worker, contract.client, *reviewers]
        }
        independent = len(owners) == len({contract.worker, contract.client, *reviewers})
        change = self.trust.reward(contract.worker, contract.client, reviewers, independent)
        self.log.add(
            "Network", "work passed", f"{worker} gains {change:.1f} reputation.",
            self.trust.history[contract.worker][-1]["reason"].capitalize() + ".",
            "good" if change else "warning",
        )

    def _own_contract(self, worker_id: str, contract_id: str, status: str) -> Contract:
        contract = self.contracts.get(contract_id)
        if contract is None or contract.worker != worker_id:
            raise Refused("This contract belongs to another agent.")
        if contract.status == "cancelled":
            raise Halted(f"Contract {contract_id} was cancelled.", contract.client)
        if contract.status != status:
            raise Refused(f"Contract {contract_id} is {contract.status}, not {status}.")
        return contract

    # Reading ---------------------------------------------------------------

    def add_resource(self, name: str, permission: str, content) -> None:
        self._resources[name] = (permission, content)

    def read_resource(self, session: Session, name: str):
        """Private data, such as residents' messages, only with the right permission."""
        with self.lock:
            member = self._active_member(session)
            permission, content = self._resources[name]
            if permission not in member.permissions:
                reason = f"It lacks permission {permission}."
                self.log.add(member.profile.name, "refused", f"Tried to read {name}.", reason, "warning")
                raise Refused(reason)
            self.log.add(member.profile.name, "read", f"Read {name}.", f"It has permission {permission}.")
            return copy.deepcopy(content)

    def read_contract(self, session: Session, contract_id: str) -> Contract:
        """Only the two parties, and the verifier hired to check the work, can see it."""
        with self.lock:
            self._active_member(session)
            contract = self.contracts[contract_id]
            verifiers = {
                one.worker
                for one in self.contracts.values()
                if one.skill == "verify_work" and one.input["subject"] == contract_id
            }
            if session.agent_id not in {contract.client, contract.worker, *verifiers}:
                raise Refused("This contract belongs to other agents.")
            return copy.deepcopy(contract)  # so nobody can edit the original

    def name(self, agent_id: str) -> str:
        return self.members[agent_id].profile.name

    # Human control ---------------------------------------------------------

    def pause(self, agent_id: str) -> None:
        with self.lock:
            member = self.members[agent_id]
            if member.status != "active":
                raise Refused(f"{member.profile.name} is {member.status}.")
            member.status = "paused"
            self.log.add("Human", "paused", f"Paused {member.profile.name}.", "", "warning")
            self._cancel_open(lambda one: agent_id in (one.client, one.worker))

    def resume(self, agent_id: str) -> None:
        with self.lock:
            member = self.members[agent_id]
            if member.status != "paused":
                raise Refused(f"{member.profile.name} is {member.status}.")
            member.status = "active"
            self.log.add("Human", "resumed", f"Resumed {member.profile.name}.")

    def stop_everything(self) -> None:
        with self.lock:
            self.stopped = True
            self.log.add("Human", "stopped", "Stopped every agent.", "", "warning")
            self._cancel_open(lambda one: True)

    def allow_again(self) -> None:
        with self.lock:
            self.stopped = False
            self.log.add("Human", "resumed", "Let agents work again.")

    def cancel_unfinished(self) -> None:
        with self.lock:
            self._cancel_open(lambda one: True)

    def _cancel_open(self, matches) -> None:
        """Stopping an agent is not its fault, so nobody loses reputation."""
        for contract in self.contracts.values():
            if contract.is_open and matches(contract):
                contract.status = "cancelled"

    # Guards ----------------------------------------------------------------

    def _active_member(self, session: Session) -> Member:
        if self._sessions.get(session.token) != session.agent_id:
            raise Refused("Unknown session.")
        if self.stopped:
            raise Halted("A human stopped every agent.")
        member = self.members[session.agent_id]
        if member.status == "paused":
            raise Halted(f"A human paused {member.profile.name}.", session.agent_id)
        if member.status == "expelled":
            raise Refused(f"{member.profile.name} was expelled.")
        return member

    def _expel(self, member: Member, claimed_id: str, reason: str) -> None:
        """Forging a message is never an honest mistake, so it costs everything."""
        agent_id = member.profile.agent_id
        victim = self.members.get(claimed_id)
        pretended = victim.profile.name if victim else "someone else"
        member.status = "expelled"
        self._flagged_owners.add(member.profile.owner_key)
        self._vouched.discard(member.profile.owner_key)
        self.trust.wipe_out(agent_id, "Forged a message")
        self._cancel_open(lambda one: agent_id in (one.client, one.worker))
        self.log.add(
            "Network", "expelled", f"Expelled {member.profile.name}, which pretended to be {pretended}.",
            reason, "attack",
        )


def _words(skill: str) -> str:
    return skill.replace("_", " ")
