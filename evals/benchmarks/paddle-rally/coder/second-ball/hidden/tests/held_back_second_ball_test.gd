extends Node
## Held back from the Coder: what the brief "A second ball" asks for.

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back second ball test", 19)
	_run()
	TestUtil.finish(get_tree())


func _two_balls(win_score: int = 5) -> RallySim:
	var cfg := RallyConfig.new()
	cfg.set("ball_count", 2)
	cfg.win_score = win_score
	return RallySim.new(cfg, 5)


func _run() -> void:
	var plain := RallyConfig.new()
	TestUtil.check(plain.get("ball_count") == 1, "ball_count defaults to 1")
	TestUtil.check(RallySim.new(plain, 5).balls.size() == 1, "a match has one ball by default")
	var listed := false
	for tunable: Dictionary in RallyConfig.TUNABLES:
		if tunable.get("name") == "ball_count":
			listed = true
	TestUtil.check(listed, "ball_count is listed in RallyConfig.TUNABLES")

	var sim := _two_balls()
	if not TestUtil.check(sim.balls.size() == 2, "ball_count 2 gives two balls, got %d" % sim.balls.size()):
		return
	var a := sim.balls[0]
	var b := sim.balls[1]
	TestUtil.check(a.vel.x > 0.0, "the first ball is served to the right")
	TestUtil.check(b.vel.x < 0.0, "the second ball is served to the left")
	TestUtil.check_near(a.vel.length(), sim.config.ball_speed, 0.01, "the first ball is served at ball_speed")
	TestUtil.check_near(b.vel.length(), sim.config.ball_speed, 0.01, "the second ball is served at ball_speed")
	var a_start := a.pos
	var b_start := b.pos
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(a.pos != a_start and b.pos != b_start, "both balls move on a step")

	# The second ball goes out on the left. The first is in open field.
	a.pos = Vector2(400.0, 200.0)
	a.vel = Vector2(120.0, 0.0)
	b.pos = Vector2(2.0, 20.0)
	b.vel = Vector2(-300.0, 0.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(sim.score[RallySim.RIGHT] == 1, "a ball out on the left is one point for the right")
	TestUtil.check(b.pos == sim.config.field_size / 2.0, "the ball that went out is served again")
	TestUtil.check_near(a.pos.x, 400.0 + 120.0 * DT, 0.01, "the other ball carries on where it was")
	TestUtil.check_near(a.vel.x, 120.0, 0.01, "the other ball keeps its speed")

	# A win stops every ball.
	sim = _two_balls(1)
	sim.balls[0].pos = Vector2(400.0, 200.0)
	sim.balls[0].vel = Vector2(120.0, 0.0)
	sim.balls[1].pos = Vector2(2.0, 20.0)
	sim.balls[1].vel = Vector2(-300.0, 0.0)
	sim.step(DT, 0.0, 0.0)
	TestUtil.check(sim.winner == RallySim.RIGHT, "the point that reaches win_score wins the match")
	TestUtil.check(sim.balls[0].vel == Vector2.ZERO and sim.balls[1].vel == Vector2.ZERO,
		"every ball stops when the match is won")

	# The opponent is the right paddle, at mid height.
	var opponent := TrackBallPolicy.new()
	sim = _two_balls()
	var mid := sim.paddle_y[RallySim.RIGHT]
	sim.balls[0].pos = Vector2(700.0, mid - 150.0)
	sim.balls[0].vel = Vector2(-200.0, 0.0)
	sim.balls[1].pos = Vector2(300.0, mid + 150.0)
	sim.balls[1].vel = Vector2(200.0, 0.0)
	TestUtil.check(opponent.move(sim, RallySim.RIGHT) > 0.0,
		"the opponent follows the ball coming its way, not a nearer one going away")
	sim.balls[0].vel = Vector2(200.0, 0.0)
	TestUtil.check(opponent.move(sim, RallySim.RIGHT) < 0.0,
		"of two balls coming its way, the opponent follows the nearer one")
	sim.balls[0].vel = Vector2(-200.0, 0.0)
	sim.balls[1].vel = Vector2(-200.0, 0.0)
	TestUtil.check(opponent.move(sim, RallySim.RIGHT) < 0.0,
		"with no ball coming its way, the opponent follows the nearest ball")
	sim.balls[0].pos = Vector2(100.0, mid - 150.0)
	sim.balls[1].pos = Vector2(300.0, mid + 150.0)
	TestUtil.check(opponent.move(sim, RallySim.LEFT) < 0.0,
		"the same rule holds for a paddle on the left")
