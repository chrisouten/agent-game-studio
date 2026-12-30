---
priority: 100
---

# First to seven

## Goal
A match is first to 7 points, and the screen says so.

## Context
The designer's decision: inbox card "Match length", answered "Too short. First
to 7, and show the target so I know how long is left."

The same playtest note also says the opponent's paddle jitters when it is level
with the ball. That is a separate card, "How should the opponent feel?", and
the designer has not answered it.

- `win_score` is in `scripts/core/rally_config.gd`.
- The score line is built in `_score_text` in `scripts/main.gd` and shown in the
  `Label` named `Score`.

## Requirements
- `win_score` defaults to 7: the variable, and its entry in
  `RallyConfig.TUNABLES`.
- While a match is on, the score line shows the target after the points, like
  this for 2 points to 3: `2 : 3   (first to 7)`. The number is the current
  `win_score`.
- After a win the score line reads as it does today.

## Out of scope
- The opponent, including its jitter.

## Verification
Update the tests that assume a match is first to 5, and add a check for the
score line.

## Designer checks
Play a match to the end. Is first to 7 the right length?
