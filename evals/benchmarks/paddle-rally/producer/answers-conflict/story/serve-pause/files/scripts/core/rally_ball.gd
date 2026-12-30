class_name RallyBall
extends RefCounted
## One ball: where it is, where it is going, and how long its rally has lasted.

var pos := Vector2.ZERO
## Pixels a second.
var vel := Vector2.ZERO
## Paddle hits since this ball was last served.
var hits: int = 0
## Seconds left before this ball is served. 0 while it is in play.
var hold: float = 0.0
