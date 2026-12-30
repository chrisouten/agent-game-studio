---
priority: 100
---

# The ball tops out at twice the serve speed

## Goal
A ball never travels faster than twice the serve speed.

## Context
The designer's decision: question set `115-rally-speedup`, question `top-speed`
("Should the ball have a top speed?"), answered "Stop at twice the serve speed".

- A hit is in `RallySim._bounce_off_paddle` (`scripts/core/rally_sim.gd`).
- Tunables are in `scripts/core/rally_config.gd`.

## Requirements
- A new tunable `max_speed_factor`, default 2.0, listed in `RallyConfig.TUNABLES` like the others.
- A hit never leaves a ball faster than `max_speed_factor * ball_speed`.
- Below that speed a hit speeds the ball up by `hit_speedup`, as today.

## Out of scope
- The amount per hit. The designer answered "5% a hit", which is what was built.

## Verification
Add a test for the top speed. Run the suite.
