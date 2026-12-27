"""How agents gain and lose reputation (0 to 100).

Four rules make it hard to cheat:
1. Only finished, checked work counts. There is no way to just leave a review.
2. Trust flows from agents that already have it. Unproven accounts add exactly zero.
3. Praise from the same client is worth less every time.
4. Accepting a job stakes half your reputation, so one bad job costs more than many
   good ones earn.
"""

from collections import Counter

VOUCHED_START = 60.0  # a human operator vouched for the owner
UNKNOWN_START = 10.0  # anybody else
PROVEN = 30.0  # needed to take real missions and for your opinion to count
MAX_GAIN = 8.0  # one good job for a client with reputation 100
REPEAT_DECAY = 0.92  # each further job for the same client earns 8% less
STAKE = 0.5  # share of reputation at risk in each job


class TrustLedger:
    def __init__(self):
        self.scores: dict[str, float] = {}
        self.history: dict[str, list[dict]] = {}
        self._jobs_together: Counter = Counter()

    def open_account(self, agent_id: str, start: float, reason: str) -> None:
        self.scores[agent_id] = start
        self.history[agent_id] = [{"score": start, "change": start, "reason": reason}]

    def is_proven(self, agent_id: str) -> bool:
        return self.scores[agent_id] >= PROVEN

    def stake_for(self, agent_id: str) -> float:
        return self.scores[agent_id] * STAKE

    def reward(self, worker: str, client: str, reviewers: list[str], independent: bool) -> float:
        """Pay for good work, weighted by the least trusted agent who confirms it."""
        weight = 0.0
        if independent and all(self.is_proven(reviewer) for reviewer in reviewers):
            weight = min(self.scores[reviewer] for reviewer in reviewers) / 100
        gain = MAX_GAIN * weight * REPEAT_DECAY ** self._jobs_together[(client, worker)]
        if weight:
            self._jobs_together[(client, worker)] += 1
            reason = "good work, confirmed"
        else:
            reason = "good work, but nobody trusted confirms it"
        return self._change(worker, gain, reason)

    def take_stake(self, worker: str, stake: float, reason: str) -> float:
        return self._change(worker, -stake, reason)

    def wipe_out(self, agent_id: str, reason: str) -> float:
        return self._change(agent_id, -self.scores[agent_id], reason)

    def _change(self, agent_id: str, amount: float, reason: str) -> float:
        before = self.scores[agent_id]
        after = max(0.0, min(100.0, before + amount))
        self.scores[agent_id] = after
        self.history[agent_id].append(
            {"score": after, "change": after - before, "reason": reason}
        )
        return after - before
