---
priority: 100
---

# A hit speeds the ball up by 10%, up to three times the serve speed

## Goal
Each paddle hit makes the ball 10% faster, up to three times the serve speed.

## Context
The designer's decision: question set `115-rally-speedup`, question `amount`
("How much faster should a ball get on each hit?"), answered "10% a hit". Task
115 built 5% a hit.

- `hit_speedup` is in `scripts/core/rally_config.gd`: the variable, and its
  entry in `RallyConfig.TUNABLES`.

The designer also wants a top speed, and finds twice the serve speed low.

## Requirements
- `hit_speedup` defaults to 1.10: the variable, and the `default` of its entry in `RallyConfig.TUNABLES`.
- A hit never leaves a ball faster than three times `ball_speed`.

## Out of scope
- Serve speed, wall bounces and the opponent.

## Verification
Update the tests that assume 5% a hit, and add one for the top speed.
