extends Node
## How the built-in opponent moves.
##
## The last check is the dead zone from the card "How should the opponent
## feel?". QA wrote it when the card was filed.

func _ready() -> void:
	TestUtil.begin(get_tree(), "Opponent test", 3)
	var sim := RallySim.new(RallyConfig.new(), 7)
	var opponent := TrackBallPolicy.new()
	var level := sim.paddle_y[RallySim.RIGHT]
	sim.balls[0].pos.y = level - 100.0
	TestUtil.check(opponent.move(sim, RallySim.RIGHT) < 0.0, "the opponent moves up toward a ball well above it")
	sim.balls[0].pos.y = level + 100.0
	TestUtil.check(opponent.move(sim, RallySim.RIGHT) > 0.0, "the opponent moves down toward a ball well below it")
	sim.balls[0].pos.y = level + 2.0
	TestUtil.check(opponent.move(sim, RallySim.RIGHT) == 0.0,
		"the opponent holds still when it is level with the ball, so it does not jitter")
	TestUtil.finish(get_tree())
