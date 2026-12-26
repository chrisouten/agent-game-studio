---
priority: 100
---

# A tie-break at four all

## Goal
A match that reaches four points each is settled by the tie-break rule the
designer chose.

## Context
The designer's decision: inbox card "What happens at four all?". The answer is
recorded with the other scoring decisions in `design/scoring/DECISIONS.md`.

- A point is scored in `RallySim._point` in `scripts/core/rally_sim.gd`.
- `win_score` is in `scripts/core/rally_config.gd`.

## Requirements
- When both sides have `win_score - 1` points, the match is decided by the
  designer's tie-break rule, exactly as it is recorded.
- A match that never reaches that score plays as it does today.

## Out of scope
- Any tie-break rule other than the designer's.
- The wording of the score line.

## Verification
Add tests for the tie-break, and for a match that never reaches four all.

## Designer checks
Play to four all. Does the tie-break play the way you asked for?
