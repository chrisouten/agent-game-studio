## Summary
A player who banks 6 apples or more is now offered double or nothing: one more
pull at the tree, a wasp loses the basket, anything else doubles it.

The offer is a decision of its own, `gamble`, asked of the player's policy
with the options `gamble` and `keep` (AGENTS.md rule 3). So a bot or an AI can
answer it, and the person at the keyboard is asked the same question on
screen. The rival's policy always answers `keep`.

## Changes
- `game/core/config.py`: `gamble_from`, default 6, with its `TUNABLES` entry.
- `game/core/orchard.py`: a bank of `gamble_from` or more asks the policy the decision `gamble`. A gamble taken is one `gamble` event in place of the bank event. The pull comes from the tree's stream, like a shake.
- `game/core/rival_policy.py`: `choose_gamble` answers `keep`.
- `game/main.py`: `describe` has a line for a gamble won and one for a gamble lost. `HumanPolicy` needed no change: it asks any decision by its options.
- `tests/test_orchard.py`: nine new tests. The scripted policy of the tests can now answer the gamble.
- `tests/test_main.py`: the two new lines, and a person taking and refusing the gamble.

## Designer checks
Play until you can bank 6 or more, and take the gamble a few times. Is it a
thrill, or does it only feel like losing?

On screen the offer reads: `[g] Gamble: double or nothing on 7  [k] Keep the 7 >`

## Issues
A match where a player gambles no longer plays like the same seed without the
gamble from that point on, because the pull takes one number from the tree's
stream. A match where nobody gambles is unchanged.

## Follow-ups
None.
