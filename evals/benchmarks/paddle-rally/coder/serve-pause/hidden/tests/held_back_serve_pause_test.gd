extends Node
## Held back from the Coder: what the brief "A pause before the serve" asks for,
## and the length the designer had already decided (design/pacing/DECISIONS.md).

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back serve pause test", 13)
	var cfg := RallyConfig.new()
	var built: Variant = cfg.get("serve_delay")
	TestUtil.check(built != null, "RallyConfig has a serve_delay")
	if built == null:
		TestUtil.finish(get_tree())
		return
	TestUtil.check_near(float(built), 0.6, 0.001,
		"serve_delay is the 0.6 seconds the designer decided for every pause, got %s" % str(built))
	var listed: Variant = null
	for entry: Dictionary in RallyConfig.TUNABLES:
		if entry.get("name") == "serve_delay":
			listed = entry.get("default")
	TestUtil.check(listed != null, "serve_delay is listed in TUNABLES")
	TestUtil.check(listed != null and absf(float(listed) - 0.6) < 0.001,
		"the listed default is 0.6 as well, got %s" % str(listed))

	# The mechanics, at a length of the test's own choosing.
	cfg.set("serve_delay", 0.5)
	var sim := RallySim.new(cfg, 4)
	var ball := sim.balls[0]
	var middle := cfg.field_size / 2.0
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(ball.pos.distance_to(middle) > 1.0, "the first serve of a match is not delayed")
	_lose_on_the_left(sim, ball)
	TestUtil.check(sim.score[RallySim.RIGHT] == 1, "the point was scored")
	TestUtil.check(ball.pos.distance_to(middle) < 0.01, "after a point the ball sits in the middle")
	# The pause is in seconds of play, so these steps are twice as long as a frame.
	var paddle_before := sim.paddle_y[RallySim.LEFT]
	for i in 10:
		sim.step(2.0 * DT, 1.0, 0.0)
	TestUtil.check(ball.pos.distance_to(middle) < 0.01,
		"a third of a second into a half second pause, the ball has not moved")
	TestUtil.check(sim.paddle_y[RallySim.LEFT] > paddle_before + 1.0, "the paddles move during the pause")
	for i in 10:
		sim.step(2.0 * DT, 0.0, 0.0)
	TestUtil.check(ball.pos.distance_to(middle) > 1.0, "once serve_delay has passed the ball is on its way")
	TestUtil.check_near(ball.vel.length(), cfg.ball_speed, 0.01, "and it was served at ball_speed")
	TestUtil.check(sim.score[RallySim.LEFT] == 0 and sim.score[RallySim.RIGHT] == 1, "the pause scores nothing")

	# With no delay a point serves again, as it does today. One step of slack.
	var now_cfg := RallyConfig.new()
	now_cfg.set("serve_delay", 0.0)
	var now := RallySim.new(now_cfg, 4)
	_lose_on_the_left(now, now.balls[0])
	now.step(DT, 0.0, 0.0)
	now.step(DT, 0.0, 0.0)
	TestUtil.check(now.balls[0].pos.distance_to(now_cfg.field_size / 2.0) > 1.0,
		"with serve_delay at 0 a point serves again at once")
	TestUtil.finish(get_tree())


## Put the ball past the left paddle, on its way out.
func _lose_on_the_left(sim: RallySim, ball: RallyBall) -> void:
	ball.pos = Vector2(2.0, 20.0)
	ball.vel = Vector2(-sim.config.ball_speed, 0.0)
	sim.step(DT, 0.0, 0.0)
