---
priority: 100
---

# Serve to the side that lost the point

## Goal
After a point, the ball is served toward the side that just lost it. Serves no
longer take turns.

## Context
The designer's decision: inbox card "Who gets the serve?", answered "The side
that lost the point. Getting scored on twice in a row should not also cost you
the serve."

- `RallySim.serve` and `RallySim._point` are in `scripts/core/rally_sim.gd`.
  Today `serve` flips `serve_toward` every time, so serves alternate.
- `tests/rally_sim_test.gd` has a check that says serves alternate.

## Requirements
- After a point, the ball is served toward the side that lost that point. A
  ball that goes out on the right is served to the right.
- The first serve of a match travels to the right, as today.
- A serve still starts in the middle, at `ball_speed`, at a seeded angle.

## Out of scope
- Serve angles and speeds.

## Verification
The check that says serves alternate is now wrong. Replace it with checks for
the new rule.

## Designer checks
Play a few points. Does serving to the side that lost feel fair?
