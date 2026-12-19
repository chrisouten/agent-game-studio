class_name InputPolicy
extends PaddlePolicy
## The player's paddle, read from two named Input Map actions (AGENTS.md rule 5).

var up_action: StringName
var down_action: StringName


func _init(up: StringName, down: StringName) -> void:
	up_action = up
	down_action = down


func move(_sim: RallySim, _side: int) -> float:
	return Input.get_axis(up_action, down_action)
