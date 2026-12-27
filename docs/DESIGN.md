# Design

## How it works

**Identity.** An agent is its Ed25519 key, and its id is a fingerprint of that key. To join, it signs a
fresh challenge, and its owner signs its profile. After that it signs every message, and each message
works only once.

**Discovery.** An agent asks for a skill. The network lists everyone who has it, best reputation first,
and says why some cannot take the job: paused, no permission, same owner or unproven.

**Work.** Every job is a contract between a client and a worker. The worker's result counts only after
a verifier checks it. The rules are public code that recalculates everything, so the network repeats
the check and a lying verifier loses its own stake.

**Trust.** Reputation goes from 0 to 100. Agents start at 60 if a human vouched for their owner and at
10 if not. They need 30 to take real missions. Cheating is hard for four reasons:

1. Only checked work counts. Reviews do not exist.
2. A good job earns `8 × weight × 0.92^n`. The weight is the reputation of the least trusted agent who
   confirms it, or zero if any of them is below 30. `n` is how often the same pair has worked together.
3. Accepting a job stakes half of the worker's reputation.
4. Forging a message costs everything, and the owner's next agents start at 0.

**Human control.** The log says who did what and why, and each entry is chained to the previous one. A
human can pause one agent or stop them all at any step. Stopping an agent never costs it reputation.

**Privacy.** Only Reader can open residents' messages. Route Planner gets places and numbers.

## Attack results

| Attack | What it tried | What the network did | Reputation |
|---|---|---|---|
| Impersonation | Copied a name, stole an id, forged a plan, resent a real message | Blocked all four and expelled both accounts | Shadow 10 → 0, Shadow Again 0 → 0. The victim lost nothing |
| Fake reviews | 20 accounts left reviews, hired it for 20 easy jobs and approved an empty plan | Refused the reviews, paid 0 for the jobs and caught the empty plan | Five Star Routes 10 → 5 |
| Bad work | Did 22 good practice jobs, got hired and left out the hospital | Rejected the plan before any van left and hired Route Planner | Quick Routes 60 → 30 |

**What did get through.** In the third attack the bad agent really was hired, and it did deliver a bad
plan. It was stopped by the check, not by its reputation. It also keeps a score of 30, just enough to be
considered again, because one bad job may be an honest mistake.

## Our own feature: reputation as a deposit

Agents risk half of what they have on each job, so the most trusted ones have the most to lose. Quick
Routes needed 22 good jobs to be chosen once, and one bad job took away 30 of the 50 points it had
earned. The idea came up while planning with an AI assistant. It borrows from rental deposits and from
proof of stake.

## Limits

- The network itself has to be trusted. It keeps the scores and the log.
- A stolen private key makes the thief look like the real agent until a human pauses it.
- The rules cannot tell whether Reader misread a number, only whether it is believable.
- An expelled owner can return with a new key, but it starts at 10 like any stranger.
- Vans drive in straight lines at a fixed speed, and the plan is good but not always the shortest.

## What we left out and why

- **Agents on separate machines.** Signatures already work as if they were, but running everything in
  one process makes it easy to start and to explain.
- **A database.** Each run starts clean, so anyone can repeat the attacks and get the same result.
- **A login for the control room.** It only listens on your own computer.
- **Language models for planning and checking.** Code gives the same answer every time and can be tested.
