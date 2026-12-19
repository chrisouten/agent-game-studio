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
	TestUtil.check(main.get_node_or_null("LeftPaddle") is Sprite2D, "the left paddle is a Sprite2D named LeftPaddle")
	TestUtil.check(main.get_node_or_null("RightPaddle") is Sprite2D, "the right paddle is a Sprite2D named RightPaddle")
	TestUtil.finish(get_tree())
