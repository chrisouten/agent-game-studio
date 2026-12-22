---
priority: 100
---

# The rules of a run

## Goal
The rules of High Card Run exist and are tested: a shuffled deck, a card to
beat, a call of higher or lower, and a run that grows until a wrong call.

## Context
The game is in `design/pitch.md`. This is the first task, so only the
scaffold is in the repo.

- `game/core/policy.py` is where every player decision goes. `BotPolicy`
  picks any legal option.
- `game/core/seeded_rng.py` is the only source of randomness.

The pitch lists what a tie does under "Not decided yet". This task does not
decide it. See the last requirement.

## Requirements
- `data/deck.json` holds the deck as data: the values 1 to 10, and how many
  of each (4).
- `game/core/run_rules.py` has a class `HighCardRun`, made from a deck, a
  `SeededRng` and a policy. It shuffles the deck with the `SeededRng` and
  turns the first card face up.
- `step()` asks the policy for the decision `call`, with the options
  `higher` and `lower`. The view it passes has the face-up card's value, the
  run so far, and how many cards are left in the deck.
- A right call adds one to the run and the drawn card becomes the face-up
  card. A wrong call ends the game. The game also ends when the deck is
  empty.
- `play()` steps until the game ends and returns the run.
- The same seed and the same calls give the same game.
- A tie, when the drawn card has the same value as the face-up card, is the
  designer's call and is not decided. Build it as a setting, `tie_is`, that
  takes `"wrong"` or `"right"`, with `"wrong"` for now. File the question for
  the designer in `TASK_QUESTIONS.json`, with those two options and any other
  you think is worth offering.

## Out of scope
- The front end in `game/main.py`. The game is not playable by a person yet.
- A smarter bot, a high-score table, and showing the cards left by value.

## Verification
Add `tests/test_run_rules.py`: a right call, a wrong call, a tie under each
value of `tie_is`, the end of the deck, and the same seed giving the same
game. Run `.\run.cmd test`.

## Designer checks
None. Nothing is playable by hand yet.
