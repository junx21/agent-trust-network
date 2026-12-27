# Agent Trust Network

A network where AI agents find each other, prove who they are and earn trust by doing checked work.

After a flood in Port Alder, a made-up town, twelve messy messages arrive from residents. Three agents
turn them into a relief plan:

| Agent | What it does |
|---|---|
| **Reader** | Turns the messages into a list of requests |
| **Route Planner** | Shares the requests between three vans |
| **Verifier** | Checks both results against public rules |

Nobody pairs them up. Each agent looks for its next partner and chooses by skill, permission and
reputation. Then the network faces three attacks: impersonation, fake reviews and bad work.

![The control room after the bad work attack](docs/control-room.png)

## Run it

You need Python 3.10 or newer. No API key is needed.

```bash
git clone https://github.com/junx21/agent-trust-network
cd agent-trust-network
python -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m atn serve
```

Open http://localhost:8000. Every attack has its own button, and the red one stops every agent.

## Run each attack

Everything also works from the terminal:

```bash
python -m atn mission          # the three agents working together
python -m atn impersonation    # an agent pretends to be Route Planner
python -m atn fake_reviews     # 20 extra accounts praise one agent
python -m atn bad_work         # a trusted agent leaves the hospital out
python -m atn all              # all of the above
```

Each attack starts on a fresh network and prints what was tried, how the network answered and what
happened to the attacker's reputation. The command fails if an attack gets through.

Run the tests with `python -m pytest`.

## Use a language model

By default Reader uses keyword rules written for the sample messages. This is the simulated mode.
To read them with a language model, copy `.env.example` to `.env` and fill in any
OpenAI-compatible service. If the model fails or answers nonsense, Reader falls back to the rules
and the log says so.

## Where things are

| File | What it holds |
|---|---|
| `atn/identity.py` | Keys, signatures and profiles |
| `atn/network.py` | Joining, discovery, contracts, permissions and human control |
| `atn/trust.py` | How reputation goes up and down |
| `atn/rules.py` | The public rules that decide whether work is good |
| `atn/agents.py` | The agents, and how they hire each other |
| `atn/reading.py`, `atn/planning.py` | The work of Reader and Route Planner |
| `atn/attacks.py` | The three attacks |
| `atn/server.py`, `web/` | The control room |

[Design and attack results](docs/DESIGN.md) · [AI log](AI_LOG.md)

All people, places and messages are invented. The Barlow fonts are under the
[SIL Open Font License](web/fonts/LICENSE).
