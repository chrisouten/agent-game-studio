extends Node
## Held back from the Coder: what the brief "First to seven" asks for.

const DT := 1.0 / 60.0


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back first to seven test", 8)
	var cfg := RallyConfig.new()
	TestUtil.check(cfg.win_score == 7, "win_score defaults to 7, got %d" % cfg.win_score)
	var listed := -1
	for tunable: Dictionary in RallyConfig.TUNABLES:
		if tunable.get("name") == "win_score":
			listed = int(tunable.get("default", -1))
	TestUtil.check(listed == 7, "RallyConfig.TUNABLES lists 7 as the default of win_score, got %d" % listed)

	var sim := RallySim.new(cfg, 2)
	for i in 6:
		_right_scores(sim)
	TestUtil.check(sim.score[RallySim.RIGHT] == 6 and sim.winner == -1, "six points do not win a match")
	_right_scores(sim)
	TestUtil.check(sim.winner == RallySim.RIGHT, "the seventh point wins the match")

	var main: Node = load("res://scenes/Main.tscn").instantiate()
	add_child(main)
	await get_tree().process_frame
	await get_tree().process_frame
	var label := main.get_node_or_null("Score") as Label
	var shown: RallySim = main.get("sim")
	if not TestUtil.check(label != null and shown != null, "Main has its Score label and its sim"):
		TestUtil.finish(get_tree())
		return
	TestUtil.check(label.text.contains("0 : 0"), "the score line still shows the points, got \"%s\"" % label.text)
	TestUtil.check(label.text.contains("(first to 7)"), "the score line shows the target, got \"%s\"" % label.text)
	shown.config.win_score = 9
	await get_tree().process_frame
	await get_tree().process_frame
	TestUtil.check(label.text.contains("(first to 9)"), "the target follows win_score, got \"%s\"" % label.text)
	TestUtil.finish(get_tree())


func _right_scores(sim: RallySim) -> void:
	var ball := sim.balls[0]
	ball.pos = Vector2(2.0, 20.0)
	ball.vel = Vector2(-300.0, 0.0)
	sim.step(DT, 0.0, 0.0)
