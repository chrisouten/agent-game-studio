extends Node
## The main scene builds a match and runs a few frames without an error.

func _ready() -> void:
	TestUtil.begin(get_tree(), "Main scene test", 6)
	var main: Node = load("res://scenes/Main.tscn").instantiate()
	add_child(main)
	await get_tree().process_frame
	await get_tree().process_frame
	var sim: RallySim = main.get("sim")
	TestUtil.check(sim != null, "Main builds a RallySim")
	TestUtil.check(sim != null and sim.balls.size() >= 1, "the match has a ball")
	TestUtil.check(InputMap.has_action(&"left_up") and InputMap.has_action(&"left_down"),
		"the player's two actions exist")
	TestUtil.check(main.get_node_or_null("Score") is Label, "the score is shown in a Label named Score")
	var ball_sprite := main.get_node_or_null("Ball") as Sprite2D
	TestUtil.check(ball_sprite != null, "the ball is a Sprite2D named Ball")
	sim.balls[0].pos = Vector2(200.0, 100.0)
	sim.balls[0].vel = Vector2.ZERO
	await get_tree().process_frame
	await get_tree().process_frame
	TestUtil.check(ball_sprite != null and ball_sprite.position.distance_to(Vector2(200.0, 100.0)) < 0.5,
		"the sprite follows the ball")
	TestUtil.finish(get_tree())
