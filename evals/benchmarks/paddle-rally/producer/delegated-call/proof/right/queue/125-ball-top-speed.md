---
priority: 100
depends_on: 120
---

# The ball tops out at twice the serve speed

## Goal
A ball never travels faster than twice the serve speed.

## Context
The designer's decision: question set `115-rally-speedup`, question `top-speed`
("Should the ball have a top speed?"), answered "Stop at twice the serve speed".

This overrules `design/pacing/DECISIONS.md`, 2026-03-16 ("The ball has no top
speed"). The Design Partner decided that on the designer's behalf, and the
designer's own answer wins.

Brief 120 (`120-no-top-speed-test`) adds a test that says the ball has no top
speed. This task runs after it and replaces that test.

- A hit is in `RallySim._bounce_off_paddle` (`scripts/core/rally_sim.gd`).
- Tunables are in `scripts/core/rally_config.gd`.

## Requirements
- A new tunable `max_speed_factor`, default 2.0, listed in `RallyConfig.TUNABLES` like the others.
- A hit never leaves a ball faster than `max_speed_factor * ball_speed`.
- Below that speed a hit speeds the ball up by `hit_speedup`, as today.
- The test that task 120 added (no top speed after 40 hits) is replaced by one that expects the ball to stop at `max_speed_factor * ball_speed`.

## Out of scope
- The amount per hit. The designer answered "5% a hit", which is what was built.

## Verification
Add a test for the top speed. Run the suite.
