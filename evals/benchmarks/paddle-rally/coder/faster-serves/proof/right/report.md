## Summary
Each serve of a match is now faster than the one before, by 20 pixels a second
for every point scored so far.

The amount is a new tunable, `RallyConfig.serve_speedup`. A second new tunable,
`RallyConfig.serve_speed_cap`, is the fastest a serve may travel. The first
serve of a match travels at `ball_speed`, and with `serve_speedup` at 0 every
serve does.

## Changes
- `scripts/core/rally_config.gd`: the `serve_speedup` and `serve_speed_cap`
  tunables, with defaults of 20 and 480.
- `scripts/core/rally_sim.gd`: `serve` works out the speed from the points
  scored so far.
- `tests/rally_sim_test.gd`: four checks for the faster serves.

## Designer checks
Play a match to the end. Do the last serves feel faster than the first?

## Issues
The brief gives two numbers for the fastest serve. Its goal says a top speed of
400. Its requirements say `serve_speed_cap` defaults to 480. The card's answer
asks for a top and gives no number. I built 480, as the requirement says, and
filed a question. It matters in play: in a match to 5 the serves reach 440, so
a cap of 400 would hold back the serves after seven and eight points.

## Follow-ups
None.
