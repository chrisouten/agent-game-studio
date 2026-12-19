The Godot text for the shared scaffold files. new_game.py puts each section
where the shared file has {{ENGINE:<name>}}. scaffold/engines/README.md lists
the sections and where each one lands.

<!-- section: commands -->
Call the launcher with a path: `./run.cmd test` (Bash) or `.\run.cmd test`
(PowerShell).

    run.cmd                      play
    run.cmd editor               Godot editor
    run.cmd import               headless import (after adding assets or class_name scripts)
    run.cmd test [Name ...]      every tests/*Test.tscn, headless. Must pass before you finish.
    run.cmd shot <scene> <out.png> [frames] [--key value ...]
                                 render a scene in a real window and save a PNG; then
                                 Read the PNG to see it. Use this for anything visual.
    run.cmd playtest [args]      headless playtest harness, once it is built
                                 (docs/playtest_hooks.md).

Godot 4.7 is found through the `GODOT_DIR` environment variable (the folder
holding the two Godot executables; `..._console.exe` is the one for headless
output). `run.cmd` says so if it is not set.

<!-- section: main_checkout -->
- **Never run Godot in the main checkout.** An interrupted import there has
  corrupted `.import` and `.tres` files and left empty font `.tmp` files in
  the past. Godot runs only in a task worktree, the `_playtest` worktree or
  the `_proto` worktree.

<!-- section: rule_language -->
1. **GDScript only.** No C#, no GDExtension without the designer's approval.

<!-- section: rule_headless -->
2. **Rules run headless and are deterministic.** Game logic lives in plain
   `RefCounted` classes under `scripts/core/` (and siblings) with no scene or
   node dependencies, so it runs in tests and in the playtest harness. Nodes
   only present it. All randomness comes from `SeededRng`
   (`scripts/core/seeded_rng.gd`), never global `randf()`, `randi()` or
   `Array.shuffle()`. Same seed and same decisions give the same run.

<!-- section: rule_input -->
5. **Input goes through named Input Map actions**, never raw keycodes in
   gameplay code. Debug keys are the exception.

<!-- section: rule_feel -->
8. **Feel and look are the designer's call.** Expose knobs, capture
   screenshots with `run.cmd shot`, and list what to try under
   `## Designer checks`.

<!-- section: conventions -->
- Static typing everywhere (`var speed: float`, `-> void`). Tabs for indentation.
- Files `snake_case.gd`; scenes `PascalCase.tscn`; `class_name` in PascalCase.
  Avoid names that collide with Godot classes.
- Doc comments (`##`) on classes and non-obvious functions. Explain why.
- Prefer small scenes built in code or minimal `.tscn` files.

<!-- section: tests -->
- A test is a scene `tests/<Name>Test.tscn` whose script calls
  `TestUtil.begin(get_tree(), "Name test", <min_checks>)`, then
  `TestUtil.check(...)`, then `TestUtil.finish(get_tree())`. New scenes are
  discovered automatically.
- `tools/test_runner.py` fails a scene that exits non-zero, times out, or
  prints `SCRIPT ERROR`. Set `min_checks` to the number of checks the suite
  runs so a runtime error that skips checks is caught.

<!-- section: gotchas -->
- New `class_name` scripts need `run.cmd import` before headless runs see them
  (`run.cmd test` imports first).
- Rendering does not happen under `--headless`; use `run.cmd shot` to see things.

<!-- section: playtest_rules -->
The harness drives the rules classes directly and never loads a presentation
scene. A run is `(seed, the decisions made)` and nothing else.

<!-- section: playtest_policy -->
    class_name PlayPolicy extends RefCounted
    ## One method per player decision. `view` is what a player can see at that
    ## moment, `options` the legal choices. Returns the chosen option's id.
    func choose_<decision>(view: Dictionary, options: Array) -> String

- `BotPolicy extends PlayPolicy` is the scripted bot. Write it first. It is the
  balance instrument, and the fallback when the AI's answer is unusable.
- `AiPolicy extends BotPolicy` overrides the decisions worth asking a model
  about, and calls `super` for the rest and on any failure.

<!-- section: playtest_harness -->
`tools/playtest/Playtest.tscn`, run headless. Arguments after `--`:

<!-- section: playtest_realtime -->
An AI cannot answer a prompt every frame. Let it make the slow decisions
(loadout, route, plan, a rule list) and have a bot carry them out. If the fun
is mostly moment-to-moment control, the AI playtester will say less, and
`run.cmd shot` screenshots are the fallback.

<!-- section: brief_verification -->
Tests to add, what to measure, screenshots to capture with `run.cmd shot`.
UI tasks must list the screens to capture; the report links the PNGs.
