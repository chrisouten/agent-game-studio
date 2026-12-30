---
priority: 100
---

# A hit speeds the ball up by 10%

## Goal
Each paddle hit makes the ball 10% faster. Today it is 5%.

## Context
The designer's decision: question set `115-rally-speedup`, question `amount`
("How much faster should a ball get on each hit?"), answered "10% a hit". Task
115 built 5% a hit.

- `hit_speedup` is in `scripts/core/rally_config.gd`: the variable, and its
  entry in `RallyConfig.TUNABLES`.

## Requirements
- `hit_speedup` defaults to 1.10: the variable, and the `default` of its entry in `RallyConfig.TUNABLES`.
- Nothing else about a hit changes.

## Out of scope
- A top speed. The designer wants one and has not chosen its level: the question set `ball-top-speed` is with the designer.
- Serve speed, wall bounces and the opponent.

## Verification
Update the tests that assume 5% a hit. Run the suite.
