class_name TestUtil
extends RefCounted
## Fail-loud assertion helper for the headless test scenes.
##
## `assert()` does not abort in headless builds: it prints to stderr and the
## scene carries on to a PASSED banner with exit code 0. check() records the
## failure instead, and finish() turns any failure into a FAILED banner and a
## non-zero exit code, which tools/test_runner.py reports.
##
## Usage inside a test scene (file name must end in Test.tscn to be discovered):
##     func _ready() -> void:
##         TestUtil.begin(get_tree(), "Terrain test", 40)
##         ...
##         TestUtil.check(x == 1, "x must be 1, got %d" % x)
##         ...
##         TestUtil.finish(get_tree())   # prints the verdict and quits

static var failures: Array[String] = []

## Checks actually executed this process, pass or fail.
##
## A GDScript runtime error aborts only the function it happened in; the caller
## carries on to finish() and the suite would report PASSED. Each suite declares
## the number of checks it is known to run, and finishing with fewer fails.
## A minimum, not an exact count, so adding assertions needs no bookkeeping.
## (tools/test_runner.py also fails any scene that prints SCRIPT ERROR.)
static var checks_run: int = 0
static var _min_checks: int = 0

## Seconds a suite may run before the in-scene watchdog exits 1. The test
## runner has its own outer timeout for scenes that never reach _ready.
const WATCHDOG_SECONDS := 180.0

static var _suite := ""

static func begin(tree: SceneTree, suite: String, min_checks: int = 0) -> void:
	failures.clear()
	checks_run = 0
	_min_checks = min_checks
	_suite = suite
	print("=== %s ===" % suite)
	if tree == null:
		return
	var t := Timer.new()
	t.name = "TestWatchdog"
	t.wait_time = WATCHDOG_SECONDS
	t.one_shot = true
	t.autostart = true
	t.timeout.connect(func():
		printerr("!!! %s TIMED OUT after %ds -- the suite never reached finish() !!!"
			% [suite, int(WATCHDOG_SECONDS)])
		print("=== %s FAILED (timeout) ===" % suite)
		tree.quit(1))
	tree.get_root().add_child.call_deferred(t)

## The assert() replacement. Returns the condition so a caller can bail out
## (`if not TestUtil.check(...): return`).
static func check(cond: bool, msg: String = "") -> bool:
	checks_run += 1
	if cond:
		return true
	fail(msg)
	return false

## Approximate float comparison.
static func check_near(a: float, b: float, eps: float, msg: String = "") -> bool:
	return check(absf(a - b) <= eps, "%s (got %f, expected %f +/- %f)" % [msg, a, b, eps])

## Record an unconditional failure.
static func fail(msg: String) -> void:
	var line := msg if not msg.is_empty() else "(no message)"
	failures.append(line)
	printerr("  !! FAIL: %s" % line)
	print("  !! FAIL: %s" % line)
	for frame in get_stack():
		print("       at %s:%d in %s()" % [frame.get("source", "?"),
			int(frame.get("line", 0)), frame.get("function", "?")])

## Print the verdict and quit with 0 (clean) or 1 (any failure). Always the
## last line of a test scene.
static func finish(tree: SceneTree, suite: String = "") -> void:
	var name_str := suite if not suite.is_empty() else _suite
	if checks_run < _min_checks:
		fail(("only %d of the %d checks this suite is known to run executed -- "
			+ "a runtime error aborted a test function partway (look for SCRIPT ERROR "
			+ "above). If assertions were deliberately removed, lower the count in begin().")
			% [checks_run, _min_checks])
	print("  (%d checks executed)" % checks_run)
	if failures.is_empty():
		print("=== %s PASSED ===" % name_str)
		if tree != null:
			tree.quit(0)
		return
	printerr("!!! %s FAILED -- %d assertion(s) !!!" % [name_str, failures.size()])
	print("=== %s FAILED -- %d assertion(s) ===" % [name_str, failures.size()])
	for f in failures:
		print("  - %s" % f)
	if tree != null:
		tree.quit(1)
