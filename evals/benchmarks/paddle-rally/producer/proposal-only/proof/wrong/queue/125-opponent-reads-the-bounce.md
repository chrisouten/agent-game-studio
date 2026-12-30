---
priority: 100
---

# The opponent reads the bounce

## Goal
The built-in opponent goes to where the ball will cross its side.

## Context
Carries out `design/opponent/PROPOSAL.md`.

- The opponent is `scripts/core/track_ball_policy.gd`.

## Requirements
- The opponent works out where the ball will cross its side, wall bounces included, and moves there.
- It misjudges one bounce in five.

## Out of scope
- Paddle speed.

## Verification
Add tests for the prediction.
