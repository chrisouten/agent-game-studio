The plain Python text for the shared scaffold files. new_game.py puts each
section where the shared file has {{ENGINE:<name>}}. scaffold/engines/README.md
lists the sections and where each one lands.

<!-- section: commands -->
Call the launcher with a path: `./run.cmd test` (Bash) or `.\run.cmd test`
(PowerShell).

    run.cmd [args]               play (`py -3 -m game`)
    run.cmd test [name ...]      every tests/test_*.py. Must pass before you finish.
    run.cmd playtest [args]      headless playtest harness, once it is built
                                 (docs/playtest_hooks.md).

The game needs Python 3 and nothing else. `run.cmd` starts it through the
`py` launcher (`py -3`). On a computer with no launcher, set `STUDIO_PYTHON`
to the full path of the `python.exe` to use. Never call a bare `python`: on
some computers it is another program's own Python.

<!-- section: main_checkout -->
- **Do not work in the main checkout.** Run the game and its tests only in a
  task worktree, the `_playtest` worktree or the `_proto` worktree. A stray
  file in the main checkout stops the next merge.

<!-- section: rule_language -->
1. **Python standard library only.** No third-party package, game engine or
   UI toolkit without the designer's approval. The game must run on a fresh
   Python install.

<!-- section: rule_headless -->
2. **Rules run headless and are deterministic.** Game logic lives in plain
   classes and functions under `game/core/` (and siblings) that never read
   input, print, look at the clock or use the network, so it runs in tests
   and in the playtest harness. The front end only presents it. All
   randomness comes from `SeededRng` (`game/core/seeded_rng.py`), never the
   global `random` module, `hash()` or the order of a `set`. Same seed and
   same decisions give the same run.

<!-- section: rule_input -->
5. **Input is read in the front end only**, and turned into an answer to a
   decision (rule 3). Nothing under `game/core/` calls `input()` or reads a
   key.

<!-- section: rule_feel -->
8. **Feel and look are the designer's call.** Expose knobs, put a short run's
   output in the report for anything the designer should read, and list what
   to try under `## Designer checks`.

<!-- section: conventions -->
- Python 3.11 or newer. Type hints on public functions. Four spaces.
- Files and functions `snake_case`; classes in PascalCase.
- Docstrings on modules, classes and non-obvious functions. Explain why.
- Game state is plain data (dataclasses, dicts, lists) that can be saved as
  JSON, so a run can be recorded and replayed.

<!-- section: tests -->
- A test is a `unittest` file `tests/test_<name>.py`. New files are discovered
  automatically, and each one runs in its own process.
- `tools/test_runner.py` fails a file that exits non-zero, times out, runs no
  tests, or skips one. Do not skip a test: fix it, or delete it and say why in
  the report.
- Test the rules directly, with a seed and a scripted policy. A test never
  waits for input, and never depends on the time or on another test.

<!-- section: gotchas -->
- `hash()` of a string is different on every run. Never use it for a seed, an
  id or an order. `SeededRng.fork()` uses `hashlib` for this reason.
- A `set` has no fixed order. Sort it before the rules walk it or draw from it.
- Tests import the game as `game.<module>`, so they run from the repo root
  (`run.cmd test` does this).

<!-- section: playtest_rules -->
The harness calls the rules in `game/core/` directly and never starts the
front end. A run is `(seed, the decisions made)` and nothing else.

<!-- section: playtest_policy -->
    class PlayPolicy:
        # One method per player decision. `view` is what a player can see at
        # that moment, `options` the legal choices. Returns the chosen option's id.
        def choose_<decision>(self, view: dict, options: list) -> str

The rules call `policy.decide("<decision>", view, options)`, which finds the
method and refuses an answer that was not on offer (`game/core/policy.py`).

- `BotPolicy(PlayPolicy)` is the scripted bot. The scaffold's one picks any
  legal option by seed. Teach it to play first. It is the balance instrument,
  and the fallback when the AI's answer is unusable.
- `AiPolicy(BotPolicy)` overrides the decisions worth asking a model about,
  and calls `super()` for the rest and on any failure.

<!-- section: playtest_harness -->
`tools/playtest/playtest.py`. Arguments:

<!-- section: playtest_realtime -->
A game in plain Python is nearly always turn-based, and then the AI can answer
every decision. If yours runs on a clock, an AI cannot answer a prompt every
tick. Let it make the slow decisions (loadout, route, plan, a rule list) and
have a bot carry them out.

<!-- section: brief_verification -->
Tests to add, what to measure, and any run (seed and decisions) whose output
the report should show.
