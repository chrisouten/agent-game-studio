---
priority: 100
---

# Double or nothing

## Goal
A player who banks a big basket may gamble it on one more pull at the tree.

## Context
The designer's decision: inbox card "One last thrill", answered "When you bank
6 or more, offer double or nothing. One more pull: a wasp and the basket is
gone, anything else and it is doubled. The rival never takes it."

- Banking is carried out in `step` in `game/core/orchard.py`.
- The settings and their `TUNABLES` entries are in `game/core/config.py`.
- The line the screen shows for an event is built in `describe` in
  `game/main.py`.

## Requirements
- A new setting `gamble_from` in `OrchardConfig`, default 6, from 2 to 30,
  with its `TUNABLES` entry.
- A player who banks a basket of `gamble_from` apples or more is offered
  double or nothing before the apples reach the store. A smaller basket is
  banked as today, with no offer.
- Taking it is one more pull at the tree, with the wasp chance of a shake. A
  wasp: the basket is lost and nothing reaches the store. No wasp: twice the
  basket reaches the store.
- Refusing it banks the basket as today.
- The turn ends either way.
- A gamble that is taken is one event, in place of the bank event:
  `{"seat": ..., "event": "gamble", "won": true or false, "count": <what
  reached the store>}`.
- Apples won by a gamble count toward the target like any banked apple.
- The rival never takes the gamble.
- A person playing is asked, and can take it or refuse it. The two choices
  read `Gamble: double or nothing on 8` and `Keep the 8`, with the basket's
  number.
- The screen's line for a gamble won is like
  `  You: double or nothing, and doubled! Banked 16.` and for one lost
  `  You: double or nothing, and a wasp! All lost.`

## Out of scope
- When the rival banks.

## Verification
Add tests: the offer at `gamble_from` and none below it, a gamble won, a
gamble lost, a refusal, and the rival refusing.

## Designer checks
Play until you can bank 6 or more, and take the gamble a few times. Is it a
thrill, or does it only feel like losing?
