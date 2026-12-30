---
priority: 100
---

# The opponent holds still when it is level with the ball

## Goal
The opponent's paddle no longer jitters.

## Context
A follow-up in the report of task 120: the opponent's paddle jitters when it is level with the ball.

- The opponent is `scripts/core/track_ball_policy.gd`.

## Requirements
- A new tunable `opponent_dead_zone`, default 6 pixels. The opponent does not move while the ball is within that distance of its paddle's centre.

## Out of scope
- Paddle speed.

## Verification
Add a test for the dead zone.
