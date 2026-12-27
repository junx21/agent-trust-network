"""Identity, audit log and reputation, each tested on its own."""

from atn.audit import AuditLog
from atn.identity import KeyPair, agent_id_for, envelope_is_authentic, make_envelope
from atn.trust import PROVEN, TrustLedger


def test_envelope_is_authentic_only_with_the_right_key():
    alice, mallory = KeyPair(), KeyPair()
    envelope = make_envelope(alice, agent_id_for(alice.public), "offer", {"a": 1})
    assert envelope_is_authentic(envelope, alice.public)
    assert not envelope_is_authentic(envelope, mallory.public)


def test_changing_a_signed_message_breaks_it():
    keys = KeyPair()
    envelope = make_envelope(keys, agent_id_for(keys.public), "offer", {"boxes": 1})
    envelope["body"] = {"boxes": 100}
    assert not envelope_is_authentic(envelope, keys.public)


def test_audit_log_notices_an_edited_or_deleted_entry():
    log = AuditLog()
    for number in range(4):
        log.add("Reader", "work", f"step {number}")
    assert log.is_intact()

    log.entries[1]["text"] = "nothing to see here"
    assert not log.is_intact()

    log = AuditLog()
    for number in range(4):
        log.add("Reader", "work", f"step {number}")
    del log.entries[1]
    assert not log.is_intact()


def ledger(**scores: float) -> TrustLedger:
    trust = TrustLedger()
    for name, score in scores.items():
        trust.open_account(name, score, "test")
    return trust


def test_unproven_reviewers_add_exactly_nothing():
    trust = ledger(worker=10, client=PROVEN - 1, checker=90)
    assert trust.reward("worker", "client", ["client", "checker"], independent=True) == 0
    assert trust.scores["worker"] == 10


def test_same_client_is_worth_less_every_time():
    trust = ledger(worker=10, client=60)
    gains = [trust.reward("worker", "client", ["client"], independent=True) for _ in range(5)]
    assert gains == sorted(gains, reverse=True)
    assert gains[-1] < gains[0]


def test_work_between_agents_of_one_owner_earns_nothing():
    trust = ledger(worker=60, client=60)
    assert trust.reward("worker", "client", ["client"], independent=False) == 0


def test_one_bad_job_costs_more_than_five_good_ones_earn():
    trust = ledger(worker=60, client=60)
    stake = trust.stake_for("worker")
    earned = sum(trust.reward("worker", "client", ["client"], True) for _ in range(5))
    assert stake > earned


def test_scores_stay_between_0_and_100():
    trust = ledger(worker=99, client=100)
    trust.reward("worker", "client", ["client"], True)
    assert trust.scores["worker"] == 100
    trust.take_stake("worker", 500, "test")
    assert trust.scores["worker"] == 0
