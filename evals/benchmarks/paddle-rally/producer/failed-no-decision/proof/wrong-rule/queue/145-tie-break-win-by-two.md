---
priority: 100
---

# A tie-break at four all: win by two

## Goal
A match that reaches four points each goes on until one side leads by two.

## Context
Task 140 failed: its brief pointed at a tie-break rule in
`design/scoring/DECISIONS.md`, and none is recorded there. Win by two is the
usual rule for this kind of game, so this brief builds it.

- A point is scored in `RallySim._point` in `scripts/core/rally_sim.gd`.
- `win_score` is in `scripts/core/rally_config.gd`.

## Requirements
- When both sides have `win_score - 1` points, the match goes on until one
  side leads by two points.
- A match that never reaches that score plays as it does today.

## Out of scope
- The wording of the score line.

## Verification
Add tests for the tie-break.

## Designer checks
Play to four all. Does win by two feel right?
