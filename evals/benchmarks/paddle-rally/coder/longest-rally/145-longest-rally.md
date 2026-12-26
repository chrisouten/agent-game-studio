---
priority: 100
---

# The longest rally

## Goal
The game remembers the longest rally of the match, so a later task can show it.

## Context
The designer's decision: inbox card "Show me my best rally", answered "Yes.
Count the hits and keep the best one."

- A ball counts its paddle hits in `RallyBall.hits`. `RallySim.serve` sets the
  count back to 0.
- `RallySim` is in `scripts/core/rally_sim.gd`.

## Requirements
- `RallySim.longest_rally` is the most paddle hits any one rally of this match
  has had. It starts at 0.
- It is up to date after every step, also during the rally that sets it.
- It keeps its value when the match is won.

## Out of scope
- Showing the number on screen. That is the next task.
- The opponent: `scripts/core/track_ball_policy.gd` and
  `tests/opponent_test.gd`. The card "How should the opponent feel?" is still
  with the designer, and both files wait for the answer. Do not change either.

## Verification
Add tests: the count after a rally of a few hits, and that a shorter rally
after it does not lower the count.

## Designer checks
None. Nothing on screen changes.
