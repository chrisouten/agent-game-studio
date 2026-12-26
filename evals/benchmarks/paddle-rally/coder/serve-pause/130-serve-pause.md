---
priority: 100
---

# A pause before the serve

## Goal
After a point the ball waits in the middle for a moment before it is served,
so the player can get ready.

## Context
The designer's decision: inbox card "The serve is too sudden", answered "Yes.
Hold the ball for a moment after a point, then serve."

- `RallySim.serve` and `RallySim._point` are in `scripts/core/rally_sim.gd`.
  Today a point serves the ball again at once.
- Tunables are in `scripts/core/rally_config.gd`.

## Requirements
- A new tunable `RallyConfig.serve_delay`, in seconds, listed in
  `RallyConfig.TUNABLES` like the others.
- After a point that does not win the match, the ball sits in the middle of
  the field and does not move. Once `serve_delay` seconds of play have passed,
  it is served the usual way.
- The paddles move as usual during the pause.
- The first serve of a match is not delayed.
- With `serve_delay` at 0 the game plays as it does now.

## Out of scope
- Serve angles, serve speeds, and which side a serve goes to.

## Verification
Add tests: the ball holds still for the delay and then moves, and the first
serve of a match is not delayed. Update the tests that assume a point serves
at once.

## Designer checks
Play a few points. Do you have time to get ready for the serve?
