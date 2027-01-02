# Agent Game Studio

A small game studio made of AI agents, with you as the designer.

This kit is everything a game team is built from: a new-game repo skeleton,
a task gate that every change has to pass through, the rules for each agent,
their skills and their schedules. A team can be rebuilt from this repo, and a
change to how a role works is a reviewable diff.

Agents do the work and you make every design call. A rule that must never be
skipped is code in the gate, because an agent can forget an instruction.

    you            pitch a game, answer questions on one local page
    Producer       turns your decisions into briefs and queues them
    Coder          builds one task at a time in its own git worktree
    QA             reviews each task against its brief before it merges
    Playtester     runs a bot or an AI through the game and reports
    Art and Audio  makes candidates for you to choose from
    the gate       runs tests, review, merge and record, in that order, every time

## Is this for you?

The kit was built on one setup and expects it:

- **Windows.** The kit was built there, and this page writes its commands
  the Windows way. The kit's own programs also run on macOS and Linux, and a
  team set up there is given that system's commands, but no real agent has
  run on either. See [macOS and Linux](#macos-and-linux) for what is checked
  there.
- **A game engine, or none.** Every game starts from an engine template. The
  kit has two. `godot` is a Godot 4.7 project in GDScript, and is the template
  the kit was first built for. `python` is a headless game in plain Python,
  and needs nothing installed beyond the Python the kit already uses. The gate
  only runs the two commands named in its config, so another engine is one
  more template. See [Engine templates](#engine-templates).
- **Python 3.11 or newer** (the `py` launcher) and **git**. `gh` is optional.
  Godot 4.7 only if you make Godot games.
- **Something to run the agents.** The kit was built on
  [OpenBot](#harnesses) and works best there today. Without it, the kit's own
  runner starts each role on a command-line coding agent such as Claude Code,
  the Gemini CLI or Codex. See [Harnesses](#harnesses) for what each way
  gives you, and [Without OpenBot](#without-openbot) for the setup.
- **A model subscription or API key.** Any provider your harness supports.
  The kit names three model tiers and you say which model each one means.
  See [Models and providers](#models-and-providers).

A team uses your model allowance every hour, with or without work to do.
Please read [What it costs](#what-it-costs) before you start one.

To try the kit on one small task first, follow the
[quickstart](quickstart/README.md). It takes a sample game from a brief to a
merge with real agents, and lists what that run used.

## What is here

| Path | What it is |
|---|---|
| `new_game.py` | Creates `<projects>\<GameName>` from `scaffold/common/` and one engine template (`--engine`, default `godot`), with git, hooks and a first commit, and proves the new repo runs its tests. |
| `upgrade_game.py` | Compares an existing game's gate with the kit's and copies the kit's in, and says which role files differ from the kit's. See [Upgrading a game](#upgrading-a-game). |
| `engines.py` | Lists the engine templates and anything wrong with one. |
| `render_roles.py` | Fills in the role files for one game (with its `games/<slug>/` additions, if any) and writes `team.json`, the list of agents to create. |
| `scaffold/common/` | The part of a new game repo that is the same for every engine (below). |
| `scaffold/engines/<name>/` | One engine template: its project files, the commands the gate runs, and its rules. `scaffold/engines/README.md` says how to add one. |
| `roles/` | One rules file per role. None names an engine. `_common.md` is appended to every per-game role, then the harness's notes, then the engine template's notes for that role. |
| `harnesses/` | What a role is told on one harness: how to end a run with no message, and how the Game Manager builds a team. Also the skills only one harness can use. `openbot/` is for OpenBot and `plain/` for everything else. |
| `skills/` | `work-task`, `review-task`, `write-brief`, `write-questions`, `designer-answers-processing`, `run-playtest`, `make-scene-art`. Each is a folder with a `SKILL.md`. The two that build a team with OpenBot's tools, `spin-up-game` and `install-kit-skills-on-agents`, are in `harnesses/openbot/skills/`. |
| `routines.json` | Each role's model tier, skills and schedules. |
| `models.json` | Which model each tier means, per provider. |
| `kit_config.py`, `kit.local.example.json` | This computer's own settings: where games live, which harness, which provider, and the command line of each agent the runner may start. |
| `tools/runner/` | For running a team with no OpenBot. `run_role.py` runs one role once on a command-line coding agent. `setup_team.py` sets a game's team up for it. See [Without OpenBot](#without-openbot). |
| `games/<slug>/` | One game's own additions, so its team can be rebuilt exactly. `games/example-game/` shows the shape. |
| `tools/records/` | `studio_records.py` keeps the studio's list of games and the daily voice quota that every game shares, as two files in the shared folder. |
| `tools/art/` | Optional. `gen_image.py` (one image from a prompt file) and `make_animatic.py` (stills into a short MP4 and GIF), used by the Art and Audio agent. |
| `tools/security/` | `scan.py` looks for keys and personal information. `install_hooks.py` makes git run it before every commit and push. |
| `AGENTS.md` | The rules for changing the kit itself. `CLAUDE.md` points to it. |
| `CONTRIBUTING.md`, `SECURITY.md`, `.github/` | How a contributor gets set up and what a pull request needs, how to report a security problem in private, the templates for a bug report, a feature request and a pull request, and the tests GitHub runs. |
| `inbox.cmd`, `inbox.sh`, `inbox/` | Your inbox: one local page with every game's questions (below). |
| `quickstart/` | A walkthrough of one task from brief to merge, with a sample pitch and a sample first brief. |
| `tests/` | Dry runs with no Godot, no harness and no network. `test_gate.py` plays Producer, Coder and QA through the gate in a throwaway repo. `test_engines.py` makes a game from every engine template, takes a real task through the gate in the plain Python one, and checks the quickstart's commands and sample brief, and that `CONTRIBUTING.md` and the templates point at things that are there. `test_ask_model.py` checks the playtest AI bridge against a stand-in server. `test_runner.py` runs a team on a stand-in agent through the runner: a queued brief wakes the Coder, its submit wakes QA, the merge wakes the Producer. `test_security_scan.py` checks the scan and its hooks with made-up keys. `test_evals.py` checks the eval runner on a tiny benchmark. `test_records.py` checks the list of games and the shared quota, with many programs writing at once. `test_upgrade.py` checks `upgrade_game.py` on a game with an older gate. |
| `evals/` | Runs a role on a fixed set of small tasks and answers better, same or worse than a saved run, so a role change can be checked before teams get it. See [Changing the kit](#changing-the-kit). Past runs are in [`evals/HISTORY.md`](evals/HISTORY.md). |

## Setting up

1. **Clone the kit** into the folder where you want your games to live. Games
   are created beside it unless you say otherwise.

2. **For Godot games, tell the kit where Godot is.** Set `GODOT_DIR` to the
   folder that holds Godot 4.7's two executables, once, for your user:

       setx GODOT_DIR "D:\Tools\Godot_v4.7-stable_win64"

   Open a new terminal afterwards so it takes effect. No Godot path is kept
   in any repo. Skip this step if you only use the `python` template.

3. **Make your local settings file.** Copy `kit.local.example.json` to
   `kit.local.json` and edit it. It is gitignored, so your paths never reach
   the repo. Every key is optional. A relative path in it starts at the
   folder the file is in, so `../shared` is a folder next to the kit. Check
   what is in effect with:

       py -3 kit_config.py

4. **Pick your models.** `models.json` has a column of model ids for each
   provider. The Anthropic and Google columns are filled in. Name your
   provider in `kit.local.json`, and fill in its column first if it is empty.

5. **Run the dry runs.** They need none of the above except Python and git:

       py -3 tests\test_gate.py
       py -3 tests\test_engines.py
       py -3 tests\test_ask_model.py
       py -3 tests\test_runner.py
       py -3 tests\test_security_scan.py
       py -3 tests\test_evals.py
       py -3 tests\test_records.py
       py -3 tests\test_upgrade.py

   If you will commit to the kit itself, turn on the security scan now:

       py -3 tools/security/install_hooks.py

6. **Create the two studio agents** in OpenBot: the Game Manager, who builds
   teams, and the studio Design Partner, who helps you get an idea to a
   pitch. Their rules files come from:

       py -3 render_roles.py --studio-only --out <a folder>

   `team.json` in that folder lists each one's model and skills. With no
   OpenBot, skip this step: `setup_team.py` does the Game Manager's part, and
   you write the pitch with any assistant you like.

## Starting a game

With OpenBot, hand a pitch to the Game Manager and it follows the skill
`spin-up-game`.

With command-line agents, it is two commands. [Without OpenBot](#without-openbot)
walks through them:

    py -3 new_game.py lantern-shift --name "Lantern Shift" --pitch pitch.md
    py -3 tools\runner\setup_team.py --name "Lantern Shift" --slug lantern-shift --repo <repo>

With any other harness, render the team's files and create the agents
`team.json` lists by hand:

    py -3 render_roles.py --name "Lantern Shift" --slug lantern-shift --repo <repo> --out <shared folder>\team

`new_game.py` prints the repo path and the shared folder. Each agent gets its
rendered `AGENTS.md`, the skills its role lists, and the schedules in
`team.json`.

That makes a Godot game. For another template, add `--engine`:

    py -3 new_game.py lantern-shift --name "Lantern Shift" --engine python --pitch pitch.md

`render_roles.py` reads the engine from the new repo, so its command stays the
same.

## The scaffold

Every game gets these, from `scaffold/common/`:

| Path | Notes |
|---|---|
| `AGENTS.md` | The game's standing rules, read by every agent at the start of every run. The shared rules are the same in every game, and the engine template fills in the rest. `CLAUDE.md` is a short pointer to it for Claude Code. |
| `tools/studio/studio_task.py` | The task gate. Queue order, `depends_on`, `not_before`, `tasks/STOP`, the lock, worktrees, the test gate, the report and questions archive and the squash-merge. |
| `tools/studio/hooks/` | `reference-transaction` refuses any change to `main` that does not come from the gate. `pre-commit` gives the friendlier message. |
| `tools/studio/studio.config.json` | The gate's settings for this game: its harness, its engine, and the two commands the gate runs for that engine. |
| `tools/ai_player/ask_model.py`, `ai_player.json` | One decision for the AI playtest player, from whichever model `ai_player.json` names. It keeps a record of each call's seconds, cost and tokens. |
| `tools/ai_player/fun_report.py` | Renders a playtest batch's debrief as markdown, and flags runs to discard. |
| `docs/playtest_hooks.md` | The contract a game builds to so a bot and an AI can play it. The harness itself is built by tasks. |
| `tasks/`, `design/` | The queue, the record of finished tasks, and the designer's documents. |
| `.gitignore`, `.gitattributes` | The gate's local files, and the line-ending rules that stop merges being blocked. The engine template adds its own rules under them. |

A `godot` game also gets, from `scaffold/engines/godot/files/`:

| Path | Notes |
|---|---|
| `project.godot`, `scenes/`, `scripts/` | A Godot 4.7 project with a placeholder main scene and `scripts/core/seeded_rng.gd`. |
| `run.cmd`, `run.sh` | The launcher: play, editor, import, test, shot, playtest. It finds Godot through `GODOT_DIR`. `run.sh` is for macOS and Linux. |
| `tools/test_runner.py`, `tests/test_util.gd` | Runs every `tests/*Test.tscn` headless, with a timeout per scene. |
| `tools/capture/` | `run.cmd shot`: render a scene in a real window and save a PNG. |

A `python` game gets instead, from `scaffold/engines/python/files/`:

| Path | Notes |
|---|---|
| `game/core/` | Where the rules go. `seeded_rng.py` is the one source of randomness. `policy.py` is the one place a player decision goes through, with a bot that picks any legal option by seed. |
| `game/main.py` | A placeholder front end. |
| `run.cmd`, `run.sh` | The launcher: play, test, playtest. `run.sh` is for macOS and Linux. It needs only Python, which `run.cmd` starts through the `py` launcher. Set `STUDIO_PYTHON` to a `python.exe` on a computer with no launcher. |
| `tools/test_runner.py`, `tests/test_smoke.py` | Runs every `tests/test_*.py` with `unittest`, each file in its own process with a timeout. |

## Engine templates

An engine template is a folder under `scaffold/engines/`. It holds:

- `files/`: the project, its launcher and its test runner.
- `engine.json`: the commands the gate runs in a task worktree
  (`worktree_init_cmd`, `verify_cmd`), and the check `new_game.py` runs once to
  prove a new repo passes its own tests.
- `sections.md`: this engine's text for the shared `AGENTS.md` and
  `docs/playtest_hooks.md`, such as its commands and its test rules.
- `roles/`: what each agent role must know about this engine. The kit's own
  role files and skills name no engine. They send the agent to the game's
  `AGENTS.md` for commands.

To add one, copy `scaffold/engines/python/`, replace what is in it, and run:

    py -3 engines.py
    py -3 new_game.py try-it --name "Try It" --engine <name> --dest <a scratch folder>

`engines.py` lists what a template is missing. `new_game.py` prints
`"check": "tests passed"` when the new repo runs its own tests.
`scaffold/engines/README.md` has every key and section, and what a template
must give a game: a test command that fails loudly, rules that run headless,
one seeded source of randomness, a policy interface for player decisions, and
one passing test.

A game keeps the engine it was made with. `new_game.py` records it in the
game's `tools/studio/studio.config.json`.

## The inbox

Double-click `inbox.cmd`. It starts a small server on this computer only
(`http://127.0.0.1:8765/`, no window) and opens the page. The page finds every
game in your projects folder that has `tools/studio/studio.config.json`.

    agent        studio_task.py ask <slug> q.json      (or a task's TASK_QUESTIONS.json)
                   -> tasks/completed/<slug>/questions.json, media copied to media/
    designer     answers on the page. Drafts save as you go. "Send to the team"
                   -> tasks/.inbox/<slug>.answers.json   (gitignored. The page never runs git)
    Producer     studio_task.py answers                (on its timer, or when told)
                   -> tasks/completed/<slug>/answers.json, committed and pushed

"Send to the team" also tells the game's Producer straight away, through the
game's harness, so it records the answers at once. If that is not possible the
answers wait for the Producer's next timed check, and the page says why.

A sent set can be taken back until the Producer records it. After that it is
read-only on the page. A change of mind goes to the Producer.

Away from your computer: tell the game's Producer "ask me the open questions"
in chat. It records the replies with `studio_task.py answers <slug> --file`.

The **Queue** tab shows each game's task in progress and its phase, the
queued tasks in the order the gate will run them and what each waits on,
failed tasks with the reason, backlog cards, the latest merges, and which
game holds the coding slot. It reads `studio_task.py status`.

"Stop the inbox" on the page ends the server. Nothing else needs it running.

## The task gate

`py -3 tools\studio\studio_task.py <command>`. Every command prints one JSON
object. Exit code 0 = done, 1 = refused or failed, 2 = not now.

    Coder      next -> start -> (work in the worktree) -> submit
    QA         next --role qa -> verdict pass | verdict changes --notes-file f
    Producer   queue brief.md [--backlog] | ask slug questions.json
               | answers [--open | slug --show | slug --file answers.json]
               | commit -m "msg" paths... | retry slug | processed slug...
    Anyone     status | lock-run -- command...

What it enforces, in code:

- **One coding task at a time per game.** `start` takes the game's own lock,
  `~/.studio-<slug>.lock`, so games run alongside each other. To make two
  games take turns instead, give them the same `lock_path` in their
  `studio.config.json`. A small detached process holds the lock while the
  task is in progress, because the gate itself exits between commands. The
  holder gives up after 12 hours so a forgotten task cannot block for ever.
- **Handoffs are immediate.** When a command hands the task on, the gate
  wakes the next role through the game's harness: `submit` wakes QA, a
  `changes` verdict wakes the Coder, a merge or failure wakes the Producer
  and (if a task is ready) the Coder, and `queue` wakes the Coder when
  nothing is in progress. The command's output lists who was woken under
  `woke`, or why not. The timed runs are the safety net.
- **A refused submit is not left waiting.** A refused `submit` (a failed test
  run, a missing report) is written to `studio.log`, and the gate leaves a
  small watcher behind. If nothing touches the task for about 10 minutes, the
  watcher wakes the Coder with the refusal's text. Change the wait with
  `"refused_submit_nudge_minutes"` in `studio.config.json`. 0 turns it off.
- **Work happens in a worktree.** `start` creates
  `<Game>-worktrees\<slug>` on branch `task/<slug>` and runs the engine
  template's `worktree_init_cmd` there (for Godot, `run.cmd import`).
- **`submit` refuses** without `TASK_REPORT.md`, with changes under `tasks/`
  or `tools/studio/`, with an unreadable questions file, or with failing
  tests. Two failed test runs are handed back. The third fails the task.
- **QA before every merge.** `submit` parks the task for review. `verdict`
  refuses if the worktree differs from what was submitted, so QA cannot edit.
  `pass` merges. `changes` goes back to the Coder with notes. A second
  `changes` fails the task.
- **The merge** is a squash-merge onto `main` with the report's summary as
  the message, then the record is archived to `tasks/completed/<slug>/`
  (brief, report, questions, QA verdict, diff stat), the worktree and branch
  are removed, `main` is pushed and the lock is freed.
- **A worktree folder that is still in use.** Windows will not delete a
  folder while a program is in it or has one of its files open, and QA's
  shell is often in the worktree when it gives its verdict. The merge still
  goes through and git lets go of the worktree. The folder stays, empty or
  half deleted, with a line in `studio.log`. The gate tries again at the
  start of each later `next`, `start`, `submit`, `verdict`, `finish` and
  `fail`, and deletes the folder once nothing is using it. It deletes a
  folder this way only when `tasks/completed/` records it as the worktree of
  a merged task, and never one that is still a worktree or a clone of any
  repo. A failed task's folder that could not be deleted is not cleared.
  When that task starts again and the old folder still has files in it, its
  worktree gets another name.
- **A merge conflict or a dirty main checkout stops the merge** and leaves
  nothing half-done. A conflict goes back to the Coder. A dirty checkout
  keeps the approval until `finish` is run again.
- **Abandoned tasks.** Each Coder run that finds the task still in progress
  counts as a resume. After three, the task is failed and the lock freed.
- **The Producer's list.** A task that merges or fails is the Producer's to
  process: read the report or the error, queue what follows, tell you. The
  gate keeps the list of tasks it has not processed yet, in each task's own
  record, so the list does not depend on what an agent remembers from its
  last run. `status` prints it under `for_producer`, and
  `processed <slug>...` takes tasks off it. A task sent back with `retry`
  leaves it too. Tasks that ended before a game had this version of the gate
  are never listed, and that includes one the Producer had not got to when
  the gate was upgraded.

## Harnesses

A harness is whatever runs the agents: it gives each one a workspace, a model,
tools, skills and a schedule. The kit keeps the parts that are the same
everywhere in open formats, and the parts that differ behind one setting.

**The same everywhere**

- Each agent's rules are an `AGENTS.md` file, which most coding agents read.
- Each skill is a folder with a `SKILL.md` (the Agent Skills format).
- The gate is a command line program. Any agent that can run a command can
  use it. It never calls a model.

**Different per harness**

There is no shared standard yet for which model a role runs on, its
schedules, or how one agent wakes another. So the kit holds those once, in
`routines.json` and `team.json`, and whoever builds the team applies them in
the harness. Waking the next role is the one thing the gate has to do itself,
and that is the `harness` setting (`kit.local.json` for new games,
`tools/studio/studio.config.json` in each game):

| `harness` | What the gate does on a handoff | What you need |
|---|---|---|
| `openbot` | Starts the next role's routine through OpenBot's Local scripts API. The inbox page messages the Producer the same way. | OpenBot running, with **Local scripts** turned on for the Coder, QA and Producer (the agent's settings, Permissions). |
| `command` | Runs `wake_command` from `studio.config.json` and does not wait for it. The role, the reason and the repo arrive as environment variables (`STUDIO_WAKE_ROLE`, `STUDIO_WAKE_REASON`, `STUDIO_REPO` and others, listed in `studio_task.py`). | The kit's runner, `tools/runner/run_role.py`, which starts that role on a command-line coding agent. `setup_team.py` sets it as the wake command. A command of your own works too. |
| `none` | Nothing. Each role finds its work on its own schedule. | Something that runs each role on a timer. `setup_team.py` writes the Task Scheduler commands that call the runner. Handoffs then take as long as the timer. |

Set `"wake": false` in a game's `studio.config.json` to turn waking off for
that game whatever the harness.

How a run with nothing to report ends also differs. The roles and skills
say when to end a run quietly, and `harnesses/` says how: a tool call on
OpenBot, and the reply `[[no-update]]` everywhere else, which the runner
looks for. `render_roles.py` adds the right text to each role file.

Settings that only one harness has are kept under that harness's name in
`routines.json`. OpenBot's are `computerUse`, `channel_lead`, `runIn`,
`limitPolicy` and `missedPolicy`, under `openbot`. They reach `team.json`
only when the team is for OpenBot.

Skills that only one harness can use work the same way. They are in
`harnesses/<harness>/skills/`, and `routines.json` lists them for a role
under that harness's name. The Game Manager's two are the only ones so
far. How the Game Manager builds a team is in the harness notes too:
with OpenBot's tools on OpenBot, and with `setup_team.py` everywhere else.

**What only works with OpenBot.** The runner covers what the gate needs: a
workspace, the rules, the skills, and a run when there is work. The rest of
what OpenBot does is missing.

- **No channel and no chat.** In OpenBot a team has a channel, and you can
  talk to any role, also from your phone. With the runner a role's reply goes
  to its run log and nowhere else. You read it with `run_role.py --last`.
  Where a role file says to post in the game's channel, nothing carries that
  post. No work is lost, because tasks, questions and answers all travel
  through the gate and the inbox page. You have to go and read the
  Producer's digest yourself.
- **No Game Manager yet.** On OpenBot it creates agents, channels, routines
  and skills with OpenBot's tools, and its two skills for that are in
  `harnesses/openbot/skills/`. `setup_team.py` does the same job for
  command-line agents, and you run it yourself. The Game Manager's rules
  for this harness point it at that script, but no Game Manager has been
  run on the runner. On any other harness you do those steps by hand from
  `team.json`.
- **Nobody adds a game to the list of games.** On OpenBot the Game Manager
  does that at spin-up, and it is the only one that reads the list. Without
  one you can leave the list empty, or run
  `py -3 tools\records\studio_records.py games add` yourself.
- **Only the Coder, QA and Producer have been run through the runner,** and
  mostly with a stand-in agent in the tests. Their real runs so far are the
  [quickstart](quickstart/README.md)'s sample game on Claude Code, its first
  task on the Gemini CLI, and the [eval](evals/HISTORY.md) cases of all three
  on Claude Code, all on Windows. Codex has had no real run. The Playtester,
  Art and Audio and the Design Partner get a workspace and can be started
  with `--message`, but nobody has tried them that way yet.
- **A `linked` schedule in `routines.json`** ("run when that other routine
  ends") is something OpenBot does. With the runner, the gate's wake does
  that job, and the timer that backs it up uses the routine's
  `fallback_schedule`.

Adapters for other harnesses are welcome. `harnesses/README.md` says what
one needs.

## Without OpenBot

You can run the Coder, QA and the Producer on a command-line coding agent.
The kit's runner, `tools/runner/run_role.py`, starts one run of one role: it
gives the role a workspace folder with its `AGENTS.md` and its skills, then
starts the agent there with the routine's instruction. The gate calls it at
every handoff, and Task Scheduler can call it on a timer.

**1. Install the agent's command line and sign in to it.** Run it once by
hand so you know it answers. The kit never sees a key or a login. A sign-in
can run out. A run that nobody watches then fails, and you only see it in
the role's log under `.runner\logs`. Claude Code has `claude setup-token`, a
long-lived sign-in for unattended runs.

**2. Tell the kit how to start it.** In `kit.local.json`:

    "harness": "command",
    "agent": "claude",
    "agents": {
      "claude": ["claude", "-p", "{prompt}", "--model", "{model}", "--effort", "{effort}",
                 "--permission-mode", "bypassPermissions", "--add-dir", "{repo}", "{worktrees}", "{shared}"]
    }

Each entry under `agents` is the command line for one unattended run, as a
list of arguments. The runner fills in the parts in braces: `{prompt}`,
`{model}` (the role's tier, from `models.json`), `{effort}`, `{repo}`,
`{worktrees}`, `{shared}`, `{workspace}` and a few more, listed in
`kit_config.py`. If the command has no `{prompt}`, the prompt is written to
the agent's standard input, or to a file if the command has `{prompt_file}`.

That entry is for Claude Code. `kit.local.example.json` also has one for
OpenAI's Codex:

    "codex": {
      "command": ["codex", "exec", "--skip-git-repo-check", "--sandbox", "danger-full-access",
                  "--model", "{model}", "-"],
      "models": {"strong": "<a model id>", "standard": "<a model id>"}
    }

And one for Google's Gemini CLI:

    "gemini": {
      "command": ["gemini", "--model", "{model}", "--approval-mode", "yolo", "--skip-trust",
                  "--include-directories", "{repo}", "--include-directories", "{worktrees}",
                  "--include-directories", "{shared}"],
      "models": {"frontier": "gemini-4-carbon", "strong": "gemini-4-neon", "standard": "gemini-4-hydrogen"}
    }

The Gemini command has no `{prompt}`, so the prompt goes to standard input.
On Windows `gemini` is a batch file, and the runner passes no prompt to one
as an argument. It also refuses to start a batch file when its path or an
argument has something Windows would read as part of a command, such as `&`
in a folder name with no space in the path, or `%NAME%`. The message names
the path or the argument. The check was made for the launcher npm writes.
Another batch file can still change an argument on its way through.

An agent's own `models` are its ids for the tiers. A role on that agent gets
them, whichever provider the team's files were made for. So two agents from
different providers can share one team, and `"agent": "gemini"` is enough to
run every role on Gemini. To put one role on another agent:

    "role_agents": {"qa": "codex"}

A role on an agent with no `models` of its own gets the id in the team's
files. `setup_team.py` writes those ids from `provider` and `models`, so run
it again after you change either.

Any other agent works the same way, if it can take a prompt and run with
nobody watching. The Claude Code and Gemini examples have had real runs, on
Claude Code 2.1 and Gemini CLI 0.50. The Codex example was checked against
the flags of Codex CLI 0.154 and has not had a real run. Flags change, so if
a run does not start, check `claude --help`, `gemini --help` or
`codex exec --help`.

**All three examples let the agent run commands and change files without
asking.** Nobody is there to ask, and a role has to run the gate, git and the
game's tests. So the agent can do whatever your user account can. The role
files say where it may write, and the gate guards `main`, but those are
rules the agent can break. All three tools have tighter settings (permission
rules in Claude Code, a sandbox in Codex, approval modes in the Gemini CLI).
If you use them, the agent still has to write to the game's repo, its
worktrees folder, the game's shared folder and the gate's lock file in your
home folder (`lock_path` in `studio.config.json`), and it needs the network
to push. The Art and Audio
role also books voice requests in `quota.json`, which is in the shared
folder itself, one level above the game's own folder there.

**3. Create the game and its team.**

    py -3 new_game.py lantern-shift --name "Lantern Shift" --pitch pitch.md
    py -3 tools\runner\setup_team.py --name "Lantern Shift" --slug lantern-shift --repo <repo>

`new_game.py` prints the repo path. For a template other than Godot, add
`--engine` to it, for example `--engine python`. `setup_team.py` reads the
engine from the repo, so its command stays the same. It then:

- renders the team's files into `<shared folder>\lantern-shift\team`,
- checks that each role's agent is set up and its program is installed,
- gives each role a workspace in `<shared folder>\lantern-shift\workspaces`,
- sets the game's `harness`, and for `command` the runner as its
  `wake_command`, and commits that change on the game's `main`,
- writes `timers.cmd` into the team folder. It does not run it.

Run `setup_team.py` again after you change a role file, a skill,
`routines.json`, the game's own additions, or `provider` or `models` in
`kit.local.json`. It is safe to run twice.

The gate merges nothing while `tools\studio\studio.config.json` has an
uncommitted change. So every run looks at that file. When something is
owed, the JSON the script prints has `commit` under `gate`, and when the
file is committed as it stands it has none. A change the script itself
made that an earlier run could not commit, for example because the game's
checkout was on another branch, is committed now, as long as the kit's
harness is still the one that run had. Any other uncommitted change in the
file is treated as yours, and the script leaves it for you to commit.
With `--no-commit` it commits nothing and says so for as long as a commit
is owed.

**4. Try one role.** The first command starts nothing. It prints the command
line and the prompt the runner would use. The second is a real run and uses
your model: with an empty queue the Coder should reply `[[no-update]]`.

    py -3 tools\runner\run_role.py --game lantern-shift --role coder --dry-run
    py -3 tools\runner\run_role.py --game lantern-shift --role coder

**5. Start the work.** Ask the Producer for the first briefs:

    py -3 tools\runner\run_role.py --game lantern-shift --role producer --message "Write the first briefs from design/pitch.md and queue them."

From there the gate starts each role in turn. Queueing a brief starts the
Coder, and its `submit` starts QA. The merge starts the Producer, and the
Coder again if another task is ready. Questions come to you on the inbox page
as before, and "Send to the team" starts the Producer through the same
command.

**6. Add the timers.** Run `timers.cmd` from the team folder. It creates one
Task Scheduler task per routine, on the schedules in `routines.json`. By
default that is hourly for the Coder, QA and the Producer, and the
Producer's daily digest.
With `"harness": "command"` they are the safety net: if a run dies, the next
timed run picks the task up. With `"harness": "none"` they are the only
thing that starts a role. `remove-timers.cmd` takes them away. Each timed
run uses your model even when it finds nothing to do, so read
[What it costs](#what-it-costs) before you add them.

**Where things are**

| What | Where |
|---|---|
| A role's workspace | `<shared folder>\<slug>\workspaces\<role>\`. `AGENTS.md`, a `CLAUDE.md` that points to it, and the skills under `.agents\skills\` and `.claude\skills\`. Brought up to date at the start of every run. |
| What a role said | `.runner\logs\` in its workspace, one file per run. `run_role.py --game <slug> --role <role> --last` prints the latest. |
| Every run, and every wake that did not start one | `<shared folder>\runner.log`, one line each. Look here first when nothing seems to happen: a woken run has no window to show an error in. |

**Two runs of one role never overlap.** Each role has a lock in its
workspace. If the gate wakes a role that is already running, the runner
leaves a note, and the run that is going does one more run when it finishes.
A timed run that finds the role busy ends and leaves no note. The runner
stops a run after 180 minutes (`timeout_minutes` on the agent's entry changes
that).

**To talk to a role yourself,** open a terminal in its workspace folder and
start your agent there the usual way. Its rules and skills are already in
the folder. This is how you work with the Design Partner.

**To pause a game,** drop an empty file at `tasks\STOP` in its repo, as
always. To stop the timed runs as well, run `remove-timers.cmd`.

## Models and providers

`routines.json` gives each role a tier:

| Tier | Used by | For |
|---|---|---|
| `frontier` | studio Design Partner | Open-ended design talk. The most capable model you have. |
| `strong` | Coder, QA, Design Partner, Game Manager | Coding, review, and anything that must hold many rules at once. |
| `standard` | Producer, Playtester, Art and Audio | Bookkeeping, playtest runs and asset jobs. |

`models.json` turns a tier into a model id for each provider. Model ids
change often, so this table says what each filled column has had:

| Column | Date | With | What ran |
|---|---|---|---|
| `anthropic` | 22 December 2026 | Claude Code 2.1 | `strong` and `standard` ran the [quickstart](quickstart/README.md). `frontier` has had no run through the runner. |
| `google` | 25 December 2026 | Gemini CLI 0.50 | `strong` and `standard` ran the quickstart's first task. `frontier` answered one test prompt. |

The `openai` and `local` columns are empty. Fill in the ids your harness
shows in its model picker. `render_roles.py` stops with a message if a tier
it needs is empty, so a team is never built on a guess.

To mix providers, set single tiers in `kit.local.json`:

    "models": {"standard": "your-cheaper-model-id"}

QA is on the same tier as the Coder on purpose. Its independence comes from
its role and from coming to the task fresh, so it does not need a different
model.

**The AI playtester** is separate from the agents. It is a script,
`tools/ai_player/ask_model.py`, that asks a model for one decision at a time.
`tools/ai_player/ai_player.json` in each game says which model and how to
reach it: the local Claude Code install, or any server with the OpenAI chat
completions API, which covers most hosted providers and local model servers.

The second way has had real requests against one hosted provider, Google's
OpenAI-compatible address. A local model server has not been tried. For
Google, `ai_player.json` has:

    "backend": "openai-compatible",
    "model": "gemini-4-hydrogen",
    "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
    "api_key_env": "GEMINI_API_KEY"

**Art.** `tools/art/gen_image.py` uses Google's antigravity command line tool
(`agy`), or the Gemini API when `GEMINI_API_KEY` is set. It is optional. The
Art and Audio role is idle until you hand it a brief.

## Keys and private information

- **No key is ever written to a file.** The kit reads keys from environment
  variables only (`GEMINI_API_KEY`, and whichever variable `ai_player.json`
  names). OpenBot's local token is read from OpenBot's own folder at run time.
  A command-line agent started by the runner uses its own login.
- **Machine paths stay out of the repo.** They live in `kit.local.json`
  (gitignored) and in the `GODOT_DIR` environment variable.
- **A security scan runs before every commit and every push** to this repo.
  It looks for keys, email addresses, home folder paths, files such as
  `.env`, and commits that carry a personal email address. Turn it on once
  per clone:

      py -3 tools/security/install_hooks.py

  Git then stops any commit or push that fails it. The same scan runs on
  GitHub for every push and pull request. The rule is in `AGENTS.md`.
- **Tell the scan your own private words.** The installer makes an empty
  list at `.git/info/security-scan-private.txt`. Put your user name, real
  name, email addresses and private project names in it, one per line. It is
  inside `.git`, so it can never be committed.
- **A finding never prints the value.** You get the rule, the file and line,
  and a masked excerpt. A false alarm is silenced with a line in
  `.security-scan-allow`, where it can be reviewed.
- **Know what the hooks cannot do.** They run on your computer, and git
  lets anyone skip them with `--no-verify`. Do not skip them. The scan on
  GitHub catches a skipped hook, but only after the push has arrived.
- **If you publish a fork,** turn on secret scanning and push protection for
  it in GitHub (Settings, Code security). They are repo settings, so they
  cannot ship in these files. In your own GitHub account, under Settings,
  Emails, turn on "Keep my email addresses private" and "Block command line
  pushes that expose my email".
- **Your games are your own repos.** `new_game.py` never creates a remote.
  The spin-up skill asks before creating a private one.

## What it costs

- A team is six agents, and three of them (Coder, QA, Producer) run on a
  schedule. The default is hourly as a safety net, plus a run on every
  handoff. Most scheduled runs find nothing to do and end at once, but they
  are still runs.
- The Coder and QA use your `strong` tier. A busy day of tasks on a top model
  uses a lot of a subscription's allowance, or real money on an API key.
- Start with one game. Watch a day of usage before you start a second.
- To spend less: put a game on the quiet schedule or cap a role's runs
  ([Running less often](#running-less-often)), put a cheaper model on the
  `standard` tier, or pause a game (below).
- With command-line agents the same holds. Every timer in `timers.cmd` is a
  run, also when it finds nothing to do. With `"harness": "command"` you can
  leave the timers out and pay only for handoffs. No timed run then picks
  up a task whose run died.
- An AI playtest is one model call per decision. The default batch is three
  seeds, and anything larger needs your approval by the Playtester's rules.
  The inbox page shows what those calls used
  ([What a playtest used](#what-a-playtest-used)).
- Paid image generation is counted. `gen_image.py` refuses past 25 paid
  images in 24 hours until you approve more. `"paid_image_limit"` in
  `kit.local.json` changes the 25, and the Art and Audio role is told the
  number when its files are made. The `make-scene-art` skill still says
  25. While `kit.local.json` has a mistake anywhere in it, no paid image is
  made without your approval.

### Running less often

**A schedule.** `"schedule": "quiet"` in `kit.local.json` moves the timed
runs from every hour to every four. For one game that is about 19 timed
runs a day in place of 73: three roles on a timer, plus the daily digest.

    "schedule": "quiet"
    "schedule": {"default": "active", "my-game": "quiet"}

The second form picks a schedule per game. The daily digest and the weekly
playtest keep their times. What the quiet schedule slows depends on what
starts your roles:

- **`"harness": "command"` or OpenBot:** a handoff still wakes the next role
  at once, so tasks move at the same speed. The safety net slows: a task
  whose run died waits up to four hours for a timer to find it.
- **`"harness": "none"`:** the timers are the only start, so every handoff
  waits up to four hours.

The schedules are under `"schedules"` in `routines.json`. Add one of your
own there with another `interval_minutes`, from 1 to 1439.

A schedule takes effect when a team's files are made again. Going back to
`"active"` works the same way.

- **With the runner,** run `setup_team.py` for the game again, then
  `timers.cmd` (`timers.sh` on macOS and Linux). That replaces the game's
  timers. `setup_team.py` prints the schedule and about how many timed runs
  a day it comes to.
- **With OpenBot,** the Game Manager reads the schedule when it spins a
  game up. A team that is already running keeps the routines it has until
  you change them in OpenBot. That has not been tried.

**A cap, for roles the kit's runner starts.** With `"max_runs_per_day"` set,
a role that has made that many runs for a game in the last 24 hours gets
no new timed run. A run the gate woke starts no agent either, and its
reason is kept for the role's next run.

    "max_runs_per_day": 40
    "max_runs_per_day": {"default": 0, "coder": 40, "qa": 40}

0 is no cap, which is the default. Two kinds of run go past a cap, and both
are counted:

- A run you start by hand with `--message` always starts.
- A run that starts also does the jobs noted for the role: the ones kept
  at the cap and the ones noted while it ran. That is up to five more
  rounds, with one job per routine in each.

A cap that is too low stops the team. The Coder's submit wakes QA, QA is at
its cap, and the task waits for QA's next timed run after its oldest run is
a day old. With the timers left out it waits until you start QA by hand.
The inbox page still says a role "has been told" when the cap held the run
back, and the count below is where it shows. Set a cap well above a normal
day's count, as a stop for a team that is spinning.

**The count.** `usage.py` prints each role's runs for the last 24 hours and
for each of the last seven days:

    py -3 tools\runner\usage.py --game <slug>

The inbox page's Queue tab shows the same numbers for a game whose roles
have run on the runner in the last seven days. They are runs and minutes.
The runner never sees what a run was billed, so look at your provider's own
usage page for tokens and money. An AI playtest's model calls are counted
in more detail, and the next section covers them.

### What a playtest used

Every model call of an AI playtest goes through the game's
`tools/ai_player/ask_model.py`, and that script keeps a record. Each call
adds one line: the time, the model, the seconds, the cost where the model
reported one and the tokens where it reported those. Nothing of the prompt
or the answer is kept.

The inbox page's Queue tab adds the lines up under **AI playtests**, for the
last 24 hours and the last seven days. It shows for a game on any harness.
`usage.py` prints the same numbers, and each playtest of those seven days:

    py -3 tools\runner\usage.py --game <slug>
    py -3 tools\runner\usage.py --repo <the game's repo>

How to read it:

- **A cost is the model's own figure.** Claude Code reports an estimate with
  each reply, priced as API usage. On a subscription the calls come out of
  your plan's allowance, and the figure tells you how heavy they were.
- **A server with the OpenAI chat completions API reports tokens and no
  price.** The page then says "cost not known" and shows the tokens. It
  never shows $0 for that. The kit holds no price list to guess from.
- **A call that died reports neither.** A cost that leaves such calls out is
  shown as "or more", with how many calls it leaves out. Tokens that leave
  calls out say how many too.
- **A cost of 0 counts as no cost.** The kit reads a 0 as "not known",
  because no call is free. Nobody has seen Claude Code report one.
- **The minutes are the calls' own time added up.** That is not how long
  the playtest took. `usage.py` prints each playtest's first and last call.
- **A call is one run of `ask_model.py`.** One that had to ask the model
  twice is still one call, with the cost and tokens of both tries.
- **Calls are grouped into playtests by the name `studio_task.py lock-run`
  gives each run.** A playtest started without `lock-run` is counted in the
  calls and not in the playtests.

The record is `studio/playtest-calls.jsonl` inside the repo's `.git` folder.
A playtest runs from its own checkout, and every checkout of a repo shares
that folder. So a game has one record, and git cannot commit it. It stays
on this computer. Delete the file to start the count again.

Two names in a line come from outside the kit: the model's name as its
server gave it, and the label you gave `lock-run`. A local model server may
name a model by its file's path, so only the last part of the name is kept.
The model's name shows on the inbox page, and `usage.py` prints both. Look
at that output before you paste it anywhere public.

The page reads back as far as the week needs. A record with more than
about 250,000 calls in one week is read in part. The week's row then says
that older calls were not read, and a cost is shown as "or more".

A game made before this record existed has an older `ask_model.py` and an
older gate. For the record, copy the kit's
`scaffold/common/tools/ai_player/ask_model.py` over the game's
`tools/ai_player/ask_model.py` and commit it. For the run names, bring the
gate up to date ([Upgrading a game](#upgrading-a-game)). Neither has been
tried on a game with a playtest harness of its own.

## macOS and Linux

The kit's own programs run on macOS and Linux: the gate, `new_game.py`, the
runner, the inbox, the records, the security scan and `upgrade_game.py`.
Every dry run passes on GitHub's Linux and macOS machines on each change.

Read this page's commands with these changes:

| On Windows | On macOS and Linux |
|---|---|
| `py -3 <script>` | `python3 <script>` |
| `run.cmd test` in a game | `./run.sh test` |
| `inbox.cmd` | `./inbox.sh` |
| `timers.cmd`, `remove-timers.cmd` | `timers.sh`, `remove-timers.sh` |
| `setx GODOT_DIR "<folder>"` | `export GODOT_DIR="<folder>"` in your shell's startup file |
| `tools\studio\studio_task.py` | `tools/studio/studio_task.py` |

- **Launchers.** A new game has `run.sh` beside `run.cmd`. Its settings give
  each of the gate's two commands in both forms,
  `{"windows": ".\\run.cmd test", "posix": "./run.sh test"}`, and the gate
  runs the one for the computer it is on. So one game works on either kind of
  computer. `run.sh` starts `python3` from your PATH. Set `STUDIO_PYTHON` to
  use another one.
- **Godot.** `run.sh` looks in `GODOT_DIR` for `Godot_v4.7-stable_linux.x86_64`
  on Linux and `Godot.app` on macOS. Set `GODOT` to the program itself if
  yours has another name.
- **Timers.** They need cron installed and running. `setup_team.py` writes
  three files in the team folder:
  - `timers.sh` puts one line per routine in your crontab, between two marker
    lines. `remove-timers.sh` takes them out. Every other line of your crontab
    is kept as it is, apart from blank lines at its very end. If one of the
    two marker lines has been deleted by hand, both scripts stop and change
    nothing, and you take the game's lines out yourself with `crontab -e`.
  - `timed-run.sh` is what each crontab line starts. Cron starts a program
    with almost no environment and reads no shell startup file, so this file
    holds your PATH, `GODOT_DIR`, `GODOT`, `GODOT_CONSOLE`, `STUDIO_PYTHON` and
    `STUDIO_KIT_CONFIG` as they were when you ran `setup_team.py`. Run
    `setup_team.py` again after you change one of them.
  - Anything else a timed run needs goes in a file of your own,
    `timed-env.sh`, in the same folder: one `export NAME=value` line each. A
    key your agent reads from the environment is the usual case.
    `setup_team.py` never writes or changes that file. `timed-run.sh` runs it
    at the start of every timed run, so a mistake in it stops them all, and
    cron shows no error. After you change it, try one run by hand:
    `sh timed-run.sh --role coder --dry-run`. Save it with Unix line endings.
  - Both files are in the game's shared folder, which every role can read and
    write. So a role can read a key kept in `timed-env.sh`, and an agent you
    keep in a sandbox could change what the next timed run starts. With the
    example agent commands, which give an agent the run of your account, this
    adds nothing new.

  Cron cannot run every 45 or 90 minutes, so such an interval becomes the
  next shorter one it can run (30 and 60), and `setup_team.py` says so.
- **What agents are told.** The role files and skills in the kit are written
  the Windows way. `render_roles.py` and `setup_team.py` change the kit's own
  text when they run on macOS or Linux: `python3` for `py -3`, `./run.sh` for
  `run.cmd`, `/` in paths. The skills are written out that way under the
  team folder's `skills/`, and each role's skills are installed from there.
  After a skill in the kit changes, run `setup_team.py` again: on Windows a
  role gets the change at its next run, here only after that. A game's own
  additions in `games/<slug>/` are left as you wrote them.
- **A game made before this.** It has no `run.sh`, and its settings name
  `run.cmd` alone. To run it on macOS or Linux:
  1. Bring its gate up to date: `python3 upgrade_game.py <repo> --apply`.
     An older gate does not know a command can have two forms.
  2. Copy `run.sh` from `scaffold/engines/<engine>/files/` into the game and
     mark it as a program: `git add run.sh`, then
     `git update-index --chmod=+x run.sh`.
  3. In `tools/studio/studio.config.json`, give `verify_cmd` both forms, as
     shown under Launchers. For a Godot game do the same for
     `worktree_init_cmd`, with `import` in place of `test`.
  4. Commit both files on the game's `main`, with `STUDIO_TASK=1` set
     ([By hand](#by-hand)).

What is not there yet, or not checked:

- **A game's own `AGENTS.md` and docs still speak Windows.** They are part
  of the game's repo, which both kinds of computer share, so they name
  `run.cmd` and `py -3`. So do a game's own role notes in
  `games/<slug>/roles/`. Each role's rules on macOS and Linux carry a short
  note on reading them. An agent can still get that wrong.
- **The OpenBot harness has not been tried there.** Its role notes and
  skills are changed like the rest, but its `install-kit-skills-on-agents`
  skill sends the Game Manager to the kit's `skills` folder, which holds the
  Windows wording. The folders in `team.json` are the right ones.
- **Real eval runs have been made on Windows only.** `evals/run_eval.py`
  itself runs on any of the three. The Godot benchmark's commands name
  `run.cmd`. The plain Python one is proved on all three with a stand-in
  agent, on every push.
- **No real agent has run there.** Every check so far is a dry run with
  stand-in agents.
- **Godot has not been run there.** `run.sh` for the Godot template is
  checked with a stand-in program in Godot's place.
- **Cron has not fired a real timer.** The scripts are checked against a
  stand-in for `crontab`, and one crontab line is run the way cron runs it.
  On macOS, cron may need permission to read your folders before a timed run
  can start (System Settings, Privacy and Security, Full Disk Access).
- **A `run.sh` reached through a symbolic link to the file** takes the link's
  folder for the game. A link to the game's folder works.

## By hand

The hooks apply to you too. To commit to a game's `main` yourself:

    set STUDIO_TASK=1 && git commit ...        (cmd)
    $env:STUDIO_TASK=1; git commit ...         (PowerShell)
    STUDIO_TASK=1 git commit ...               (macOS and Linux)

If a merge or reset is refused by the hook, git has already changed the index
and files. `git reset --hard HEAD` (with `STUDIO_TASK=1`) puts them back.

To hold a game's queue: click **Pause** on the inbox page's Queue tab, or drop
an empty file at `tasks\STOP`. No new task starts. The one in progress
finishes. **Resume** removes the file and starts the Coder if a task is ready.

## Upgrading a game

A game keeps its own copy of the gate, so a fix to the kit's copy does not
reach a game that already exists. `upgrade_game.py` compares the two and
copies the kit's in:

    py -3 upgrade_game.py <repo>              (what differs. Changes nothing.)
    py -3 upgrade_game.py <repo> --apply      (copy the kit's gate in and commit it)

Run it on the checkout the game's gate runs in. A second clone of the game
does not show a task in progress.

The report puts each file under `tools\studio\` in one of five states:

| State | Meaning | What `--apply` does |
|---|---|---|
| `same` | The game has the kit's copy. | Nothing. |
| `untracked` | The game has the kit's copy, and git does not track it. | Has git track it. |
| `missing` | The game does not have the file. | Copies it in. |
| `behind` | The game's copy is one the kit had at an earlier commit. The report names the commit. | Copies the kit's in. |
| `changed` | The game's copy is not a version this kit has had. Someone edited it in the game, or it came from a kit older than this one's git history. | Stops and copies nothing, until you add `--replace-all`. |

A kit downloaded as a zip, or cloned with `--depth 1`, has no history to look
in. There, every file that differs is `changed`.

**Settings.** `studio.config.json` keeps the game's values. A key only the
game has is left alone. A key the kit's template has and the game lacks is
added with the template's value, and the report lists those under `config`,
`add`. Read that list before you apply:

- A game with no `engine` is a Godot one, and a game with no `harness` gets
  `"openbot"`. Both keep the game working as it does today.
- `lock_path` can be added only when the script knows the game's slug
  (`--slug`). Without it the key is listed under `cannot_add` and left out.
- Any other added key takes effect. Every game made from this repo has all
  of the template's keys except the newest. A game from before then may lack
  `worktree_root`, `lock_path`, `worktree_init_cmd` or `verify_cmd`, and
  adding one of those changes where its worktrees and lock are, or turns on
  the step that sets up a task's worktree or the step that runs its tests.

**When it refuses.** `--apply` changes nothing while a task is in progress,
while the game holds its lock, or while a `start`, `submit`, `verdict`,
`finish` or `fail` is running. It also refuses when the checkout is off the
base branch, has uncommitted changes under `tools\studio\` or anything
staged, and when the kit's own copy of the gate has uncommitted changes. For
a busy game, pause the queue (`tasks\STOP`) and wait for the task in
progress to end.

While it works, `start`, `submit`, `verdict`, `finish` and `fail` wait for it.
The gate's other commands do not. A `queue`, `ask`, `answers`, `commit` or
`processed` at the same moment makes its own commit, and if git stays busy
for more than a few seconds the upgrade gives up.

**What it leaves.** One commit on the game's base branch, made the way
[By hand](#by-hand) describes. It reaches the remote with the gate's next
merge. If anything fails, the files are put back, and the message says so or
names what could not be. `--apply` also turns the hooks on in a checkout that
has them off, such as a fresh clone of a game.

**QA verdicts from earlier tasks.** In a repo where git ignores case, as one
made on Windows does, an earlier gate left each finished task's
`qa_verdict.json` on disk and out of git. The upgraded gate commits all of
them the next time a task merges, fails or is sent back with `retry`, in
that one commit. They reach the remote with the next push, so QA's notes on
old tasks become as public as the game's remote is. A clone never had the
files, so run the gate where it has always run.

**Role files.** With the game's slug, the report also says which copies of a
role's `AGENTS.md` differ from what the kit renders now:

    py -3 upgrade_game.py <repo> --slug <slug> --agents <folder>

It looks in the team folder (`<shared folder>\<slug>\team`), in the runner's
workspaces, and under each `--agents` folder. There it goes four folders down
and takes any `AGENTS.md` that starts with a role's own first line, so give it
the folder your harness keeps its agents' workspaces under. That line is the
game's name and the role, so another game with the same name is listed too.
The slug can be left out when the studio's list of games has the repo.

Upgrade the gate before you bring the role files up to date. The Producer's
rules go by the list `status` prints under `for_producer`, and a gate from
before that list prints none.

This part only reports. To bring a team up to date on the runner, run
`setup_team.py` again. On OpenBot, render the role files again and copy each
into its agent's workspace, or ask the Game Manager to. A copy that differs
may be behind the kit or edited by hand, and the report cannot tell which.
Skills are not compared.

The command covers `tools\studio\` and nothing else in the game. The
launcher, `tools\ai_player\` and the game's `AGENTS.md` are the game's own
once it is made.

## Changing the kit

The rules are in `AGENTS.md`: read it first. Its first rule is that the
security scan runs before every commit and every push.
[`CONTRIBUTING.md`](CONTRIBUTING.md) says how to get set up and what a pull
request needs.

Run the dry runs after any change to `studio_task.py`, the hooks, the inbox,
`ask_model.py`, `new_game.py`, `upgrade_game.py`, `render_roles.py`,
`kit_config.py`, the scan,
or anything under `tools/runner/`, `tools/records/`, `scaffold/` or `evals/`:

    py -3 tests\test_gate.py
    py -3 tests\test_engines.py
    py -3 tests\test_ask_model.py
    py -3 tests\test_runner.py
    py -3 tests\test_security_scan.py
    py -3 tests\test_evals.py
    py -3 tests\test_records.py
    py -3 tests\test_upgrade.py

They also run on every push and pull request (`.github/workflows/tests.yml`),
together with the scan itself.

A change to a role file reaches an existing team only when it is copied out
to that team's agents again. A change to `scaffold/common/tools/studio/`
reaches an existing game only when it is copied into that repo and
committed: `upgrade_game.py` does that, and so can you by hand. A task cannot
change that folder. See [Upgrading a game](#upgrading-a-game).

No test here starts Godot. After a change to `scaffold/engines/godot/`, make
a game with `new_game.py` on a computer that has Godot 4.7, and read its
`check` result.

Evaluate a change to a role file, a skill, a harness note, a role's model tier
or the prompt in `tools/runner/run_role.py` before it goes out to teams:

    py -3 evals\run_eval.py coder

This runs the Coder, as your working folder's kit makes it, on thirteen small
tasks in a made-up game. With `qa` in place of `coder` it runs QA on eight
tasks a scripted Coder has handed in. With `producer` it runs the Producer on
ten games: eight where a task has just merged, one where a task has failed
and one where nothing is new. It looks at the briefs and questions the
Producer leaves. It compares the result with a saved run
of an earlier commit and answers `better`, `same` or `worse`, with the cases
that moved and a report to read. It needs an agent command in
`kit.local.json` and Godot, and it uses your model plan. The saved run is the
tracked baseline, or one you make yourself with `--save-baseline`. With
`--bench orchard-luck`, the Coder and QA run on a second made-up game, a
plain Python one that needs no Godot.
[`evals/README.md`](evals/README.md) has the set-up, how to read the answer and
how to add a case. [`evals/HISTORY.md`](evals/HISTORY.md) lists the runs made
for past changes and what each found. Add yours to it in the same pull
request. `AGENTS.md` says, under "Role files and skills", which change
needs no run.

The Coder, QA and the Producer have cases, and the other roles have none. Thirteen cases show
`better` only when six or more are fixed and none break, or eight or more are
fixed and one breaks. The Coder's tracked baseline failed one case, and QA's
and the Producer's failed none, so a run compared with any of them cannot
come out `better`. Read which cases moved.

## The old name

This kit was called StudioKit until December 2026. What you set up under
that name keeps working:

- The `STUDIOKIT_CONFIG` variable is still read. Its name is now
  `STUDIO_KIT_CONFIG`.
- Timers made by an older `timers.cmd` keep running. They sit in a Task
  Scheduler folder named StudioKit. The next time you run `setup_team.py`
  for a game, it writes a new `timers.cmd` and `remove-timers.cmd`. Running
  either one takes that game's old timers away first, so no role runs
  twice. An empty StudioKit folder may be left in Task Scheduler, and you
  can delete it there.
- Games made before the change work as they are.

## License

MIT. See `LICENSE`.
