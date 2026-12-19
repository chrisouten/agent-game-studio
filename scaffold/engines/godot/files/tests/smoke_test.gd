extends Node
## Scaffold smoke test: the project loads, and seeded randomness is repeatable.

func _ready() -> void:
	TestUtil.begin(get_tree(), "Smoke test", 5)

	var a := SeededRng.new(1234)
	var b := SeededRng.new(1234)
	var same := true
	for i in 50:
		if a.randi_range(0, 1000000) != b.randi_range(0, 1000000):
			same = false
	TestUtil.check(same, "two SeededRng with the same seed must give the same draws")

	var c := SeededRng.new(1234).fork("loot")
	var d := SeededRng.new(1234).fork("loot")
	TestUtil.check(c.randi_range(0, 1000000) == d.randi_range(0, 1000000),
		"a fork with the same label must be repeatable")
	var e := SeededRng.new(1234).fork("enemies")
	var f := SeededRng.new(1234).fork("loot")
	var differs := false
	for i in 8:
		if e.randi_range(0, 1000000) != f.randi_range(0, 1000000):
			differs = true
	TestUtil.check(differs, "forks with different labels must be independent streams")

	var deck: Array = [1, 2, 3, 4, 5, 6, 7, 8]
	var deck2: Array = deck.duplicate()
	SeededRng.new(99).shuffle(deck)
	SeededRng.new(99).shuffle(deck2)
	TestUtil.check(deck == deck2, "shuffle must be repeatable for a seed")

	var main: PackedScene = load("res://scenes/Main.tscn")
	TestUtil.check(main != null and main.can_instantiate(), "Main.tscn must load")

	TestUtil.finish(get_tree())
