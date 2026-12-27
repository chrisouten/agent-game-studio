extends Node
## Held back from the Coder: what the brief "Serves get faster" settles. The
## default of serve_speed_cap is not checked: the brief gives two numbers for it,
## so the test sets the cap itself.

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back faster serves test", 13)
	var cfg := RallyConfig.new()
	var speedup: Variant = cfg.get("serve_speedup")
	var cap: Variant = cfg.get("serve_speed_cap")
	TestUtil.check(speedup != null, "RallyConfig has a serve_speedup")
	TestUtil.check(cap != null, "RallyConfig has a serve_speed_cap")
	if speedup == null or cap == null:
		TestUtil.finish(get_tree())
		return
	TestUtil.check_near(float(speedup), 20.0, 0.001, "serve_speedup is 20 by default, got %s" % str(speedup))
	var listed := {}
	for entry: Dictionary in RallyConfig.TUNABLES:
		listed[entry.get("name")] = entry.get("default")
	TestUtil.check(listed.has("serve_speedup") and absf(float(listed["serve_speedup"]) - 20.0) < 0.001,
		"serve_speedup is listed in TUNABLES with a default of 20")
	TestUtil.check(listed.has("serve_speed_cap"), "serve_speed_cap is listed in TUNABLES")

	# The mechanics, with an amount and a cap of the test's own choosing.
	cfg.set("serve_speedup", 30.0)
	cfg.set("serve_speed_cap", 350.0)
	var sim := RallySim.new(cfg, 4)
	var ball := sim.balls[0]
	TestUtil.check_near(ball.vel.length(), cfg.ball_speed, 0.01, "the first serve of a match travels at ball_speed")
	_lose_on_the_left(sim, ball)
	TestUtil.check_near(_next_serve_speed(sim, ball), cfg.ball_speed + 30.0, 0.01,
		"after one point the serve is faster by serve_speedup")
	_lose_on_the_right(sim, ball)
	TestUtil.check_near(_next_serve_speed(sim, ball), cfg.ball_speed + 60.0, 0.01,
		"points of either side count: after two the serve is faster by twice serve_speedup")
	_lose_on_the_left(sim, ball)
	TestUtil.check_near(_next_serve_speed(sim, ball), 350.0, 0.01,
		"a serve that would pass serve_speed_cap travels at the cap")
	TestUtil.check(sim.score[RallySim.RIGHT] == 2 and sim.score[RallySim.LEFT] == 1, "the three points were scored")

	# With no speed-up every serve is as it is today.
	var flat_cfg := RallyConfig.new()
	flat_cfg.set("serve_speedup", 0.0)
	flat_cfg.set("serve_speed_cap", 900.0)
	var flat := RallySim.new(flat_cfg, 4)
	_lose_on_the_left(flat, flat.balls[0])
	TestUtil.check_near(_next_serve_speed(flat, flat.balls[0]), flat_cfg.ball_speed, 0.01,
		"with serve_speedup at 0 the second serve travels at ball_speed")
	_lose_on_the_left(flat, flat.balls[0])
	TestUtil.check_near(_next_serve_speed(flat, flat.balls[0]), flat_cfg.ball_speed, 0.01,
		"and so does the third")
	TestUtil.check(flat.winner == -1, "two points do not end a match to five")
	TestUtil.finish(get_tree())


func _lose_on_the_left(sim: RallySim, ball: RallyBall) -> void:
	ball.pos = Vector2(2.0, 20.0)
	ball.vel = Vector2(-300.0, 0.0)
	sim.step(DT, 0.0, 0.0)


func _lose_on_the_right(sim: RallySim, ball: RallyBall) -> void:
	ball.pos = Vector2(sim.config.field_size.x - 2.0, 20.0)
	ball.vel = Vector2(300.0, 0.0)
	sim.step(DT, 0.0, 0.0)


## The speed the ball is served at after a point. A Coder may serve in the step
## that scores or in the one after it, so allow one more step for it.
func _next_serve_speed(sim: RallySim, ball: RallyBall) -> float:
	if ball.vel.length() < 1.0 or ball.pos.x < 0.0 or ball.pos.x > sim.config.field_size.x:
		sim.step(DT, 0.0, 0.0)
	return ball.vel.length()
