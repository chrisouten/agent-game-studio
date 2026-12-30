---
priority: 100
---

# Pears and quinces

## Goal
The tree drops three kinds of fruit, each worth a different amount.

## Context
The designer's decision: inbox card "More than apples", answered with this
table.

| Fruit | Worth | How often | Line on screen |
|---|---|---|---|
| apple | 1 | 6 in 10 | An apple drops. |
| pear | 2 | 3 in 10 | A pear! Soft and heavy. |
| quince | 4 | 1 in 10 | A quince, hard as a stone. |

- A shake is carried out in `step` in `game/core/orchard.py`. Today a shake
  with no wasp drops from 1 to `max_apples` apples.
- The line the screen shows for an event is built in `describe` in
  `game/main.py`.

## Requirements
- A shake with no wasp drops one fruit. Which kind is drawn by how often each
  falls.
- Its event is `{"seat": ..., "event": "fruit", "fruit": <the kind's name>,
  "count": <what it is worth>}`. The basket grows by `count`.
- The screen shows the kind's line after the player's name, like
  `  You: A pear! Soft and heavy.`
- A wasp is decided first, as today.
- `max_apples` is no longer used. Take the setting and its `TUNABLES` entry
  out.

## Out of scope
- The rival. It counts its basket as it does today.
- More kinds of fruit than these three.

## Verification
Add tests: what each kind is worth, that all three fall over many shakes and
about how often, and the screen's lines. Bring the tests that assume 1 to
`max_apples` apples up to date.

## Designer checks
Play a match. Do the three kinds read well on screen, and is a quince rare
enough to notice?
