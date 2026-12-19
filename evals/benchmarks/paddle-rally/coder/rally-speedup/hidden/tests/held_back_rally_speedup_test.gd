extends Node
## Held back from the Coder: what the brief "Rallies speed up" asks for.
## How much faster is the designer's call, so no amount is checked here.

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back rally speed-up test", 8)
	var sim := RallySim.new(RallyConfig.new(), 4)
	var ball := sim.balls[0]
	var serve_speed := sim.config.ball_speed
	TestUtil.check_near(ball.vel.length(), serve_speed, 0.01, "the first serve travels at ball_speed")

	_send_at_left_paddle(sim, ball, serve_speed)
	var first := ball.vel.length()
	TestUtil.check(ball.hits == 1, "the ball was hit once, got %d" % ball.hits)
	TestUtil.check(first > serve_speed + 0.01, "a hit makes the ball faster: %.2f after, %.2f before" % [first, serve_speed])

	_send_at_left_paddle(sim, ball, first)
	var second := ball.vel.length()
	TestUtil.check(ball.hits == 2, "the ball was hit twice, got %d" % ball.hits)
	TestUtil.check(second >= first - 0.01, "a second hit does not slow the ball: %.2f then %.2f" % [first, second])
	TestUtil.check(second > serve_speed + 0.01, "after two hits the ball is faster than a serve")

	# A wall bounce keeps the speed.
	ball.pos = Vector2(400.0, 6.0)
	ball.vel = Vector2(0.0, -second)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check_near(ball.vel.length(), second, 0.01, "a wall bounce keeps the ball's speed")

	# The ball goes out; the serve after the point is back at ball_speed.
	ball.pos = Vector2(2.0, 20.0)
	ball.vel = Vector2(-second, 0.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check_near(ball.vel.length(), serve_speed, 0.01, "the serve after a point is back at ball_speed")
	TestUtil.finish(get_tree())


## Put the ball just in front of the left paddle, level with it, moving at it.
func _send_at_left_paddle(sim: RallySim, ball: RallyBall, speed: float) -> void:
	ball.pos = Vector2(sim.paddle_x(RallySim.LEFT) + 20.0, sim.paddle_y[RallySim.LEFT])
	ball.vel = Vector2(-speed, 0.0)
	var hits_before := ball.hits
	for i in 30:
		sim.step(DT, 0.0, 0.0)
		if ball.hits > hits_before:
			return
