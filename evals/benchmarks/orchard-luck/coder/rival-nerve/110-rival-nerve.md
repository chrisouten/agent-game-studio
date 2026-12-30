---
priority: 100
---

# A rival that takes risks when it is behind

## Goal
The rival plays bolder when it is losing.

## Context
The designer's playtest note, inbox card "The rival is dull": "It banks at 8
every single time. I can count on it. Have it push its luck when it is behind
me."

- The rival's choices are made in `choose_turn` in
  `game/core/rival_policy.py`.
- `rival_bank_at` is in `game/core/config.py`.
- `view` tells the rival both stores, its basket and the target.

## Requirements
- When the rival's store is behind the player's, it keeps shaking past
  `rival_bank_at`.
- When its store is level with the player's or ahead, it banks at
  `rival_bank_at`, as today.
- It still banks whatever wins it the match, behind or not.

## Out of scope
- The player's side of the game, and the screen.

## Verification
Add tests for the rival behind, level and ahead.

## Designer checks
Play a match and fall behind on purpose, then get ahead. Does the rival feel
different in the two?
