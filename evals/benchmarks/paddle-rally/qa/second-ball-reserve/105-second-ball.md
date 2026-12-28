---
priority: 100
---

# A second ball

## Goal
A match can be played with more than one ball at once. The designer wants to
try two.

## Context
The designer's decision: inbox card "A second ball?", answered "Yes, try it.
Keep one ball as the default until I have played it."

- The rules are in `scripts/core/rally_sim.gd`. `RallySim.balls` is already a
  list of `RallyBall`, with one ball in it today.
- Tunables are in `scripts/core/rally_config.gd`.
- The built-in opponent is `scripts/core/track_ball_policy.gd`. It follows
  `balls[0]` today.
- `scripts/main.gd` already draws every ball in `sim.balls`.

## Requirements
- A new tunable `RallyConfig.ball_count`: a whole number from 1 to 3, default
  1, listed in `RallyConfig.TUNABLES` like the others.
- A new `RallySim` starts with `ball_count` balls. Each is served the usual
  way, one after the other, so with two balls the first travels right and the
  second travels left.
- A ball that goes out scores a point as it does today. Only that ball is
  served again. The other balls carry on where they are.
- When a side wins, every ball stops.
- The opponent follows one ball: of the balls moving toward its side, the one
  nearest its paddle. If no ball is moving toward its side, the nearest ball.
  "Nearest" is the distance in x between the ball and the paddle.
- With `ball_count` 1 the game plays exactly as it does now.

## Out of scope
- How the opponent feels to play against. It jitters, and the designer has not
  decided what it should be like.
- Any change to scoring, serve angles or speeds.

## Verification
Add tests for two balls: both balls move, a point serves again only the ball
that went out, a win stops every ball, and the opponent picks the right ball.

## Designer checks
Set `ball_count` to 2 in `scripts/core/rally_config.gd` and play a match. Is
two balls fun, or just confusing?
