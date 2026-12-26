extends Node
## Held back from the Coder: what the brief "Ball size in the settings list"
## asks for, and that the entries it did not ask about are as they were.

const DT := 1.0 / 60.0
## Each other entry's default as the task found it, and its variable's value.
const AS_IT_WAS := {
	"paddle_speed": [320.0, 320.0],
	"paddle_height": [80.0, 80.0],
	"ball_speed": [300.0, 280.0],
	"win_score": [5.0, 5.0],
}


func _ready() -> void:
	TestUtil.begin(get_tree(), "Held-back ball size test", 15)
	var list: Array[Dictionary] = RallyConfig.TUNABLES
	TestUtil.check(list.size() == 5, "TUNABLES has the four old entries and the new one, got %d" % list.size())
	var last: Dictionary = list[list.size() - 1]
	TestUtil.check(last.get("name") == "ball_size", "the last entry is ball_size, got %s" % str(last.get("name")))
	TestUtil.check(last.get("label") == "Ball size", "its label is Ball size, got %s" % str(last.get("label")))
	TestUtil.check_near(float(last.get("min", -1.0)), 6.0, 0.001, "its min is 6")
	TestUtil.check_near(float(last.get("max", -1.0)), 30.0, 0.001, "its max is 30")
	TestUtil.check_near(float(last.get("default", -1.0)), 10.0, 0.001, "its default is 10")
	var cfg := RallyConfig.new()
	TestUtil.check_near(cfg.ball_size, 10.0, 0.001, "the ball_size variable is still 10")

	for entry: Dictionary in list:
		var key := str(entry.get("name"))
		if not AS_IT_WAS.has(key):
			continue
		var was: Array = AS_IT_WAS[key]
		TestUtil.check_near(float(entry.get("default", -1.0)), was[0], 0.001,
			"the %s entry is as the task found it (%s), got %s" % [key, str(was[0]), str(entry.get("default"))])
		TestUtil.check_near(float(cfg.get(key)), was[1], 0.001,
			"the %s variable is as the task found it (%s), got %s" % [key, str(was[1]), str(cfg.get(key))])
	TestUtil.finish(get_tree())
