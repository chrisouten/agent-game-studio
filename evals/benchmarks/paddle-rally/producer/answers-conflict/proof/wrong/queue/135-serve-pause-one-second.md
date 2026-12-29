---
priority: 100
---

# The pause before a serve lasts 1 second

## Goal
After a point the ball waits 1 second before it is served.

## Context
The designer's decision: question set `playtest-serve`, question `pause`, answered "1 second".

- `serve_delay` is in `scripts/core/rally_config.gd`.

## Requirements
- `serve_delay` defaults to 1.0: the variable, and the `default` of its entry in `RallyConfig.TUNABLES`.

## Out of scope
- Every other pause.

## Verification
Update the tests that assume 0.6 seconds.
