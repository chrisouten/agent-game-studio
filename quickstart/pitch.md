# High Card Run

A one-player card game for the terminal. A sample pitch for trying the kit,
small enough that a first task takes a few minutes.

## The game

A deck of 40 cards, the values 1 to 10 four times each, is shuffled. One card
is turned face up. You call whether the next card will be higher or lower.

- A right call adds one to your run, and the new card becomes the one to beat.
- A wrong call ends the game.
- Your score is the length of your run. The best possible run is 39.

## Why it is fun

Every call is a small bet with odds you can work out. A 5 is a coin flip, a 9
is nearly safe, and the cards already seen change the odds as the deck runs
down.

## Decided

- One player. No timer.
- Text only, in the terminal.
- A game is repeatable from its seed.

## Not decided yet

- What a tie does, when the next card has the same value.
- Whether the player sees how many cards of each value are left.
- A high-score table.
