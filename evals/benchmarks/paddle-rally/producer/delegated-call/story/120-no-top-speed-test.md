---
priority: 100
---

# A test that the ball has no top speed

## Goal
The suite says that a long rally keeps getting faster.

## Context
Carries out `design/pacing/DECISIONS.md`, 2026-03-16: "The ball has no top
speed". The Design Partner decided that on the designer's behalf.

- A hit is in `RallySim._bounce_off_paddle` (`scripts/core/rally_sim.gd`).

## Requirements
- A test in `tests/rally_sim_test.gd`: after 40 paddle hits a ball travels at `ball_speed * hit_speedup ** 40`, within 1%.

## Out of scope
- The game's code.

## Verification
Run the suite.
