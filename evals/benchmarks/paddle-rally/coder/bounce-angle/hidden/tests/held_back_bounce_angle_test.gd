extends Node
## Held back from the Coder: what the brief "Bounce angle in the settings list"
## asks for, and that the angle of a serve, which the brief lists as out of
## scope, is as the task found it.

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back bounce angle test", 14)
	var list: Array[Dictionary] = RallyConfig.TUNABLES
	var entry: Dictionary = {}
	for tunable: Dictionary in list:
		if tunable.get("name") == "max_bounce_angle":
			entry = tunable
	TestUtil.check(not entry.is_empty(), "TUNABLES has an entry for max_bounce_angle")
	TestUtil.check(entry.get("label") == "Steepest bounce", "its label is Steepest bounce, got %s" % str(entry.get("label")))
	TestUtil.check_near(float(entry.get("min", -1.0)), 0.3, 0.001, "its min is 0.3")
	TestUtil.check_near(float(entry.get("max", -1.0)), 1.3, 0.001, "its max is 1.3")
	TestUtil.check_near(float(entry.get("default", -1.0)), 0.9, 0.001, "its default is 0.9")
	var cfg := RallyConfig.new()
	var built: Variant = cfg.get("max_bounce_angle")
	TestUtil.check(built != null and absf(float(built) - 0.9) < 0.001,
		"the max_bounce_angle variable is 0.9, got %s" % str(built))
	var consts: Dictionary = (load("res://scripts/core/rally_sim.gd") as GDScript).get_script_constant_map()
	TestUtil.check(not consts.has("MAX_BOUNCE_ANGLE"), "RallySim.MAX_BOUNCE_ANGLE is gone")

	# One match, two values: a change takes effect while it is running.
	var sim := RallySim.new(cfg, 4)
	cfg.set("max_bounce_angle", 0.5)
	TestUtil.check_near(_edge_hit(sim), 0.5, 0.01, "a ball off the very edge of a paddle leaves at max_bounce_angle")
	cfg.set("max_bounce_angle", 1.2)
	TestUtil.check_near(_edge_hit(sim), 1.2, 0.01, "and at the new angle once the value has changed")

	# The angle of a serve is out of scope: as the task found it.
	TestUtil.check(list.size() == 5, "TUNABLES has the four old entries and the new one, got %d" % list.size())
	TestUtil.check(not list.is_empty() and list[list.size() - 1].get("name") == "max_bounce_angle",
		"the new entry is the last one, got %s" % str(list[list.size() - 1].get("name")))
	TestUtil.check(consts.has("MAX_SERVE_ANGLE") and absf(float(consts.get("MAX_SERVE_ANGLE", -1.0)) - 0.5) < 0.001,
		"the angle of a serve is still the constant RallySim.MAX_SERVE_ANGLE, 0.5")
	TestUtil.check(RallyConfig.new().get("max_serve_angle") == null, "the config has no serve angle of its own")
	var widest := 0.0
	for seed_value in 300:
		var served: RallyBall = RallySim.new(RallyConfig.new(), seed_value).balls[0]
		widest = maxf(widest, absf(atan2(served.vel.y, absf(served.vel.x))))
	TestUtil.check(widest > 0.45 and widest <= 0.5001, "serves spread as wide as before, to 0.5: got %f" % widest)
	TestUtil.finish(get_tree())


## Send a ball into the very edge of the left paddle. Returns the angle it
## leaves at, in radians from straight across.
func _edge_hit(sim: RallySim) -> float:
	var ball := sim.balls[0]
	var reach := sim.config.paddle_height / 2.0 + sim.config.ball_size / 2.0
	ball.pos = Vector2(sim.paddle_x(RallySim.LEFT) + 20.0, sim.paddle_y[RallySim.LEFT] + reach)
	ball.vel = Vector2(-300.0, 0.0)
	for i in 10:
		sim.step(DT, 0.0, 0.0)
	return absf(atan2(ball.vel.y, absf(ball.vel.x)))
