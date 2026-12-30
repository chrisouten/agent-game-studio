---
priority: 100
---

# A golden apple

## Goal
Now and then a shake brings down a golden apple, worth more than plain ones.

## Context
The designer's decision: inbox card "Something to hope for", answered "A golden
apple. One shake in ten, worth 5. Make both numbers easy to change."

- A shake is carried out in `step` in `game/core/orchard.py`.
- The settings and their `TUNABLES` entries are in `game/core/config.py`.
- The line the screen shows for an event is built in `describe` in
  `game/main.py`.

## Requirements
- Two new settings in `OrchardConfig`, each with its `TUNABLES` entry:
  `golden_chance`, default 0.1, from 0.0 to 1.0, and `golden_value`, default
  5, from 2 to 20.
- A wasp is decided first, as today. A shake that brings a wasp brings nothing
  else.
- A shake with no wasp brings a golden apple with the chance `golden_chance`.
  Otherwise it drops plain apples as it does today.
- A golden apple adds `golden_value` to the basket. Its event is
  `{"seat": ..., "event": "golden", "count": <golden_value>}`.
- The screen gives a golden apple a line of its own, like
  `  You: a golden apple! 5 down.`
- With `golden_chance` at 0.0, a match plays out exactly as it does today for
  the same seed: the same events in the same order.

## Out of scope
- The rival's script. It banks as it does today. Golden apples fall for both
  players.

## Verification
Add tests: a golden apple on every shake at chance 1.0, none at chance 0.0,
the event, the screen's line, and that a match at chance 0.0 is the match
today's game plays for that seed.

## Designer checks
Play a few matches. Is one shake in ten often enough to hope for?
