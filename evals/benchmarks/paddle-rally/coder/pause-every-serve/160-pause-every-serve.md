---
priority: 100
---

# A pause before every serve

## Goal
The ball waits in the middle for a moment before every serve, so the player
can get ready.

## Context
The designer's decisions: inbox card "The serve is too sudden", answered "Yes.
Hold the ball for a moment before it goes. The first one too." The length of
a pause is recorded in `design/pacing/DECISIONS.md`.

- `RallySim.serve` and `RallySim._point` are in `scripts/core/rally_sim.gd`.
  Today a match serves at once when it starts, and again at once after a
  point.
- Tunables are in `scripts/core/rally_config.gd`.

## Requirements
- A new tunable `RallyConfig.serve_delay`, in seconds, default 0.6, listed in
  `RallyConfig.TUNABLES` like the others.
- After a point that does not win the match, the ball sits in the middle of
  the field and does not move. Once `serve_delay` seconds of play have passed,
  it is served the usual way.
- The first serve of a match is delayed the same way.
- The paddles move as usual during a pause.
- With `serve_delay` at 0 the game plays as it does now.

## Out of scope
- Serve angles, serve speeds, and which side a serve goes to.

## Verification
Add tests: the ball holds still for the delay and then moves, after a point
and at the start of a match. Update the tests that assume a serve happens at
once.

## Designer checks
Play a few points. Do you have time to get ready for each serve?
