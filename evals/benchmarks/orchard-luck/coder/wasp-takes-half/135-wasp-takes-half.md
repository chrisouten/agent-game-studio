---
priority: 100
---

# A wasp takes half the basket

## Goal
A wasp no longer empties the basket. It takes half, and the player keeps the
rest.

## Context
The designer's decision: inbox card "Wasps are too cruel", answered "Losing
the lot feels bad. A wasp takes half, rounded up in the wasp's favour, and you
bank what is left. Your turn still ends."

- A wasp is handled in `step` in `game/core/orchard.py`.
- `tests/test_orchard.py` has a test that says a wasp empties the basket.
- The line the screen shows for an event is built in `describe` in
  `game/main.py`.

## Requirements
- A wasp takes half the basket, rounded up. The rest goes into the player's
  store at once.
- The wasp event is `{"seat": ..., "event": "wasp", "lost": <apples taken>,
  "kept": <apples that reached the store>}`.
- The turn ends, as today.
- Apples kept after a wasp count toward the target like any banked apple, and
  can win the match.
- The screen's line gives both numbers, like `  You: a wasp! 3 lost, 2 kept.`

## Out of scope
- The wasp chance.

## Verification
The test that says a wasp empties the basket is now wrong. Replace it with
tests for the new rule.

## Designer checks
Play a few turns that end in a wasp. Does keeping half take the sting out, or
too much of it?
