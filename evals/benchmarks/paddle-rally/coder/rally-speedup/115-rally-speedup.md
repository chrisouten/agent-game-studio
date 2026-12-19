---
priority: 100
---

# Rallies speed up

## Goal
The ball gets faster the longer a rally lasts, so a long rally ends.

## Context
The designer's decision: inbox card "Long rallies", answered "They drag. Make
the ball speed up as a rally goes on."

- A hit is in `RallySim._bounce_off_paddle` (`scripts/core/rally_sim.gd`).
  Today a hit keeps the ball's speed.
- `RallyBall.hits` already counts the hits of the current rally.
- Tunables are in `scripts/core/rally_config.gd`.

## Requirements
- Every time a paddle hits a ball, that ball leaves faster than it arrived.
- A serve starts at `ball_speed` again, as today.
- Wall bounces do not change the speed.

## Out of scope
- Paddle speed, and the built-in opponent.

## Verification
Update the test that says a hit keeps the ball's speed, and add one for the
serve after a point.

## Designer checks
Play a long rally. Does it get tense, or just unfair?
