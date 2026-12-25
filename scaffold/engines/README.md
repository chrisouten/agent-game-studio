# Engine templates

A new game repo is two folders laid on top of each other:

    scaffold/common/           the same for every game: the task gate, tasks/,
                               design/, the shared rules in AGENTS.md
    scaffold/engines/<name>/   one engine: the project, its launcher, its test
                               runner, and the rules that only fit that engine

`py -3 new_game.py <slug> --name "<Name>" --engine <name>` picks the second one.
The default is `godot`.

| Template | What it is | Needs |
|---|---|---|
| `godot` | A Godot 4.7 project in GDScript, with a launcher, a headless test runner and a screenshot tool. | Godot 4.7, found through `GODOT_DIR`. |
| `python` | A headless game skeleton in plain Python: rules, seeded randomness, a policy interface and a test runner. | Python, which the kit needs anyway. |

`python` is also the reference for a new template. It is small, and it runs
in the kit's own tests, so it is known to work.

## What a template holds

    scaffold/engines/<name>/
        engine.json       what the engine is, and the commands the gate runs
        sections.md       this engine's text for the shared files
        files/            copied into the game repo as it is
        gitignore         optional: rules added under the shared .gitignore
        gitattributes     optional: rules added under the shared .gitattributes
        roles/            optional: what each agent role must know about this engine

The folder name is the template's name. Use lowercase words joined by hyphens.

### engine.json

| Key | What it is |
|---|---|
| `title` | A few words, shown in lists: "Godot 4.7, GDScript". |
| `summary` | One sentence on what a game made from it starts with. |
| `needs` | What must be installed on the computer, in one sentence. |
| `stack` | The opening words of the game's `AGENTS.md`: "Godot 4.7, GDScript." |
| `playtest_cmd` | How the playtest harness is started, as the docs name it: "run.cmd playtest". |
| `worktree_init_cmd` | Run by the gate in each new task worktree before work starts. May be empty. |
| `verify_cmd` | Run by the gate on every `submit`. It must exit non-zero when a test fails. |
| `check.cmd` | Run once by `new_game.py` in a throwaway worktree, to prove the new repo runs its tests. Usually the same as `verify_cmd`. |
| `worktree_init_cmd_posix`, `verify_cmd_posix`, `check.cmd_posix` | The same three commands for macOS and Linux, where they differ: `./run.sh test` beside `.\\run.cmd test`. A game's settings carry both forms, and its gate runs the one for the computer it is on. Leave one out and the first form is used everywhere. |
| `check.timeout_minutes` | How long the check may take. Default 15. |
| `check.commit_new_files` | Optional. If the engine writes new files beside the sources on its first run, they are committed with this message. Leave it out if a test run leaves nothing new behind. |
| `text_suffixes` | Optional. File endings, beyond `.md .json .cmd .sh .py .txt`, in which `new_game.py` fills placeholders. |
| `copy_ignore` | Optional. File or folder names never copied into a game, such as an engine's cache folder. |

The two gate commands land in the game's `tools/studio/studio.config.json`.
They run through the shell with the worktree as the current folder, so they
can start any program.

### files/

Everything here is copied into the game repo. A template adds files. It may
not replace one that `scaffold/common/` has: `new_game.py` refuses if a path
is in both.

These placeholders are filled in every text file, shared or yours:
`{{GAME_NAME}}`, `{{GAME_SLUG}}`, `{{GAME_DESCRIPTION}}`, `{{REPO_DIR}}`,
`{{ENGINE}}`.

A template must give the game:

- **A test command** that runs every test without a person, and fails loudly.
  A test that silently checks nothing is the failure to design against.
- **Rules that run headless**, apart from whatever draws them.
- **One seeded source of randomness** for the rules.
- **A policy interface**: one place every player decision goes through, so a
  bot and an AI can play (`scaffold/common/docs/playtest_hooks.md`).
- **One passing test**, so a new game starts green.

### sections.md

The shared files leave named places for engine text, written
`{{ENGINE:<name>}}`. Your `sections.md` supplies each one under a marker line:

    <!-- section: commands -->
    Text for the Commands section of AGENTS.md.

    <!-- section: main_checkout -->
    Text for the main checkout bullet of AGENTS.md.

Text above the first marker is a note for whoever edits the file. Every
section below must be there, and no others.

| Section | Lands in | What to write |
|---|---|---|
| `commands` | `AGENTS.md`, Commands | Every command an agent may run, and what it needs. |
| `main_checkout` | `AGENTS.md`, How work reaches the main branch | One bullet: what must never run in the main checkout, and why. |
| `rule_language` | `AGENTS.md`, rule 1 | The language and what may not be added without approval. Start it `1. `. |
| `rule_headless` | `AGENTS.md`, rule 2 | Where the rules live, what they may not depend on, and the seeded generator. Start it `2. `. |
| `rule_input` | `AGENTS.md`, rule 5 | How input reaches the game. Start it `5. `. |
| `rule_feel` | `AGENTS.md`, rule 8 | How the designer gets to see and tune the game. Start it `8. `. |
| `conventions` | `AGENTS.md`, Code conventions | Bullets: typing, naming, comments. |
| `tests` | `AGENTS.md`, Tests | Bullets: what a test is, and what makes the runner fail one. |
| `gotchas` | `AGENTS.md`, Gotchas | Bullets: problems already found with this engine. |
| `playtest_rules` | `docs/playtest_hooks.md`, part 1 | How the harness reaches the rules without the presentation. |
| `playtest_policy` | `docs/playtest_hooks.md`, part 2 | The policy class in this engine's language, then the bot and AI policies. |
| `playtest_harness` | `docs/playtest_hooks.md`, part 3 | One line: the harness file, leading into the argument list. |
| `playtest_realtime` | `docs/playtest_hooks.md`, last part | What to do when the game is not turn-based. |
| `brief_verification` | `tasks/TEMPLATE.md`, Verification | What a brief asks the Coder to prove. |

Rules 3, 4, 6 and 7 of `AGENTS.md` are shared, so the numbers stay the same in
every game. Other files point at "rule 2" and "rule 3" by number.

### roles/

The role files in the kit's `roles/` folder name no engine. They send each
agent to the game's own `AGENTS.md` for commands. Anything more a role must
know about your engine goes here:

- `roles/_common.md` is added to every per-game role.
- `roles/<role>.md` is added to that one role (`coder`, `qa`, `playtester`,
  `design-partner`, `producer`, `art-audio`).

`render_roles.py` appends them after the kit's common block. They may use the
same placeholders as the role files, such as `{{GAME_NAME}}` and `{{REPO}}`.
Keep them to what differs: the exact commands, and the rules that exist
because of how this engine behaves.

## Adding a template

1. Copy `scaffold/engines/python/` to `scaffold/engines/<name>/`.
2. Replace `files/` with your project. Keep the five things listed above.
3. Edit `engine.json`. Make `verify_cmd` the command you would trust to guard
   `main`.
4. Rewrite `sections.md` and `roles/` for your engine.
5. Check it:

       py -3 engines.py
       py -3 new_game.py try-it --name "Try It" --engine <name> --dest <a scratch folder>

   The first lists every template and anything wrong with one. The second
   prints `"check": "tests passed"` when the new repo runs its own tests.
6. Run `py -3 tests\test_engines.py`. It generates a game from every template
   and renders its role files. Add your template's own proof there if its
   tests can run with nothing installed beyond Python.

A template whose engine cannot run in the kit's tests, such as `godot`, is
still generated there and checked for unfilled placeholders. Its real check is
`new_game.py` on a computer that has the engine.
