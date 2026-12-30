# Orchard Luck

A push-your-luck game for one player against a built-in rival.

The two take turns at one tree. On your turn you shake the tree as often as
you dare. Each shake drops a few apples into your basket, or a wasp. A wasp
takes half the basket, rounded up, and ends your turn. You bank what is left. Banking moves the basket into your
store and ends your turn too. The first to bank enough apples wins the match.

The whole game is one question asked over and over: shake again, or bank?

It is a small game on purpose: every rule fits in one file
(`game/core/orchard.py`), and every number the designer may want to change is
a tunable in `game/core/config.py`. It is played as text in a terminal.
