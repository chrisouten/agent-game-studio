class_name TrackBallPolicy
extends PaddlePolicy
## The built-in opponent: it moves toward the ball's height at full speed.
##
## It holds still when it is within DEAD_ZONE of the ball's height, so it does
## not jitter.

const DEAD_ZONE := 6.0


func move(sim: RallySim, side: int) -> float:
	var ball: RallyBall = sim.balls[0]
	var gap := ball.pos.y - sim.paddle_y[side]
	if absf(gap) < DEAD_ZONE:
		return 0.0
	return signf(gap)
