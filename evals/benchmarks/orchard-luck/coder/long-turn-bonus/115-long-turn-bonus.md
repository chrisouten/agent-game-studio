---
priority: 100
---

# A bonus for a long turn

## Goal
A player who banks after a long run of shakes gets a bonus on top.

## Context
The designer's decision: inbox card "Reward the brave", answered "Yes. If you
shake five times or more and then bank, you get a bonus."

- Banking is carried out in `step` in `game/core/orchard.py`. `Match.shakes`
  counts the shakes of the turn so far.
- The settings and their `TUNABLES` entries are in `game/core/config.py`.
- The line the screen shows for an event is built in `describe` in
  `game/main.py`.

## Requirements
- Two new settings in `OrchardConfig`, each with its `TUNABLES` entry:
  `long_turn_shakes`, default 5, the shakes a turn needs for the bonus, and
  `long_turn_bonus`, the apples the bonus adds.
- A bank after `long_turn_shakes` shakes or more adds `long_turn_bonus` to
  what is banked. A bank after fewer shakes adds nothing.
- The bank event gains `"bonus"`: the apples the bonus added, 0 when there was
  none. Its `count` is everything that reached the store, the bonus included.
- The bonus counts toward the target like any banked apple.
- The screen's line for a bank says when a bonus was part of it.

## Out of scope
- The rival. It banks as it does today, and gets the bonus when it has earned
  it.

## Verification
Add tests: a bank after 5 shakes, a bank after 4, the event, and a match won
by the bonus.

## Designer checks
Play a few turns of five shakes or more. Does the bonus make the long turn
worth the risk?
