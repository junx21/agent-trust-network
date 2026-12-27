# AI log

Tool: Claude (Anthropic), in a chat that could run code and push to this repository.

## What AI was used for

- Comparing the three hackathon problems and explaining what this one asks for.
- Proposing the flood relief mission, the reputation rules and the stake.
- Writing the first version of the code, the tests, the control room and these documents.
- Running the attacks and reviewing the results and screenshots.

## What it got wrong, and what changed

| Problem | How it was found | Change |
|---|---|---|
| The replay attack was testing the wrong thing. It resent the attacker's own forgery, so it was blocked for a different reason | Reading the attack's output | It now resends a real message, and a test checks the reason for each block |
| A worker could edit the job it had been given and delete the hospital from the list, so a bad plan would pass | Reviewing the code before the first tests | Agents get copies, and a test tries this trick |
| Verifier reached 100 just by checking practice jobs | Looking at a screenshot of the bad work attack | Checking practice jobs no longer earns reputation |
| Stopping an agent halfway through a job would have ended in an error | Reviewing the code before the first tests | Its contracts are cancelled without penalty, and tests stop each agent at each step |
| The planner said that critical places go first, but a van stopped at a school before the hospital | Comparing its explanation with the route | It now states the real rule: critical places get help within 45 minutes |

## What was rejected

- The first idea for the mission, cleaning a shop's sales data. Flood relief shows better why trust matters.
- Star ratings, because anyone can create accounts to leave them.
- Using a language model to plan routes or judge work, because its answers are harder to check.

## Not verified

- Reader's language model mode was tested against a fake model, not yet against a real service.

## Jun's own decisions

<!-- Jun: write here, in your own words, what you decided, changed or rejected yourself. -->
