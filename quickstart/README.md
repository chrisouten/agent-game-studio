# Quickstart: one task from brief to merge

This page takes one small task through a team. The Coder builds it, QA
reviews it, the gate merges it, and you answer the Coder's question on the
inbox page. The gate is the script every change goes through: it runs the
tests, the review and the merge in that order.

The sample game is High Card Run, a card game for the terminal. It uses the
`python` template, so you need no game engine. The agents' part took three
minutes in the run this page was written from. [What the run used](#what-the-run-used)
has the times and costs.

## Before you start

- Windows, Python 3.11 or newer (the `py` launcher) and git.
- A command-line coding agent, installed and signed in. This page uses
  Claude Code. Another agent that can take a prompt and run with nobody
  watching is set up the same way with its own command line. See
  [Without OpenBot](../README.md#without-openbot).

Two things to know before the first real run:

- **The agent runs with nobody to ask.** The command in step 1 lets it run
  commands and change files without asking, so it can do whatever your user
  account can. The role files say where it may write, and those are rules an
  agent can break. [Without OpenBot](../README.md#without-openbot) has the
  full paragraph, in bold.
- **The team does not stop after one task.** From step 5 on, every merge
  starts the Producer, which writes more briefs, which start the Coder
  again. Every run uses your model. Step 8 is how you stop it, so read it
  before step 5.

Nothing here is pushed anywhere. The game is a git repo on your computer with
no remote.

## 1. Clone the kit and tell it how to start your agent

Clone this repo into the folder where you want the sample game to live. The
game and the team's files are created beside the clone. This page calls the
clone the kit folder and assumes it is named `agent-game-studio`.

In the kit folder, make a file named `kit.local.json` with this in it:

    {
      "harness": "command",
      "agent": "claude",
      "agents": {
        "claude": ["claude", "-p", "{prompt}", "--model", "{model}", "--effort", "{effort}",
                   "--permission-mode", "bypassPermissions", "--add-dir", "{repo}", "{worktrees}", "{shared}"]
      }
    }

The file is gitignored. It holds a command and no key. Check what the kit
reads from it:

    py -3 kit_config.py

With only these keys, games are created beside the kit folder, and the
team's files go in `_studio-shared` beside it too.

## 2. Create the game and its team

From the kit folder:

    py -3 new_game.py high-card-run --name "High Card Run" --engine python --pitch quickstart\pitch.md
    py -3 tools\runner\setup_team.py --name "High Card Run" --slug high-card-run --repo ..\HighCardRun

The first command makes the folder `HighCardRun` beside the kit, copies
[the pitch](pitch.md) into it, runs the template's tests and makes the first
commit. It took two seconds. Its output suggests creating a GitHub remote.
Skip that for this walkthrough.

The second gives each role a workspace under `_studio-shared\high-card-run`
and sets the game's gate to start roles through the kit's runner. It also
writes `timers.cmd` and does not run it. Leave the timers out for this
walkthrough. Without them a role runs only when the gate hands it work.

## 3. Try one role

From the kit folder:

    py -3 tools\runner\run_role.py --game high-card-run --role coder --dry-run
    py -3 tools\runner\run_role.py --game high-card-run --role coder

The first command starts nothing. It prints the command line and the prompt
the runner would use. If it cannot start the agent's program, it says why
and what to change.

The second is a real run on your model. The queue is empty, so the Coder
replies `[[no-update]]`, which is how a role says it had nothing to do. It
took 7 seconds.

If the second command fails, the usual causes are an agent that is not
signed in and a flag that has changed. Fix it before you go on, because the
runs after this one have nobody watching them.

## 4. Open the inbox

Double-click `inbox.cmd` in the kit folder and choose the **Queue** tab. The
inbox is a page on your own computer, `http://127.0.0.1:8765/`, served by a
small program with no window. Keep the page open. It checks for changes by
itself. "Stop the inbox" on the page ends the program.

## 5. Queue the first brief

A brief is one task, written for the Coder. [`100-run-rules.md`](100-run-rules.md)
asks for the rules of the game and its tests. Later the Producer writes the
briefs. This one is written for you.

From the game's folder:

    cd ..\HighCardRun
    py -3 tools\studio\studio_task.py queue ..\agent-game-studio\quickstart\100-run-rules.md

The gate commits the brief into `tasks\new` and starts the Coder. The command
prints `woke` with the role it started. From here the team runs by itself
until you pause it.

## 6. Watch the task

The Queue tab shows the task under **Now** with the role that has it. When
it merges it moves to **Merged**.

Each run adds one line to `_studio-shared\runner.log`. These are the three
runs of the first task:

    2026-12-22T13:18:47Z high-card-run coder: 'high-card-run: work the queue' on claude exit=0 119s
    2026-12-22T13:19:13Z high-card-run qa: 'high-card-run: review' on claude exit=0 29s
    2026-12-22T13:19:46Z high-card-run producer: 'high-card-run: after a task' on claude exit=0 35s

- **The Coder** takes the brief, builds it in a git worktree (a second
  checkout of the repo, so `main` is never edited directly) and submits it.
  The gate runs the game's tests before it accepts the submit.
- **QA** reads the diff against the brief and passes it or sends it back.
  On a pass the gate merges the task into `main`.
- **The Producer** reads the merged task's report and writes the next
  briefs.

To read what a role said in its last run, from the kit folder:

    py -3 tools\runner\run_role.py --game high-card-run --role qa --last

The task's record is in the game's repo, in
`tasks\completed\100-run-rules`: the brief, the Coder's report, a summary of
the diff, QA's verdict and the question the Coder filed. `.\run.cmd test` in
the game's folder runs the tests the Coder added.

## 7. Answer the question

The pitch leaves open what a tie does, and the brief tells the Coder to
build it as a setting and ask. So the **Questions** tab has one question
waiting when the task merges.

![The Questions tab, with the Coder's question about ties and four options](inbox-questions.png)

Pick an option and press **Send to the team**. The Producer is told within
about 20 seconds and records your answer in the game's repo. In this run the
answer was "Tie is right". The game had been built with a tie as wrong, so
the Producer queued a follow-up brief, `115-tie-is-right`.

## 8. Pause the game

The team does not stop after one task. In this run the Producer queued two
more briefs about half a minute after the first merge, and the Coder
started the next one straight away.

Press **Pause** on the Queue tab when you have seen enough. No new task
starts while a game is paused. A task already in progress finishes and
merges. **Resume** starts the queue again.

![The Queue tab after Pause: the second task in progress, one queued, the first merged](inbox-queue.png)

Pause does not end a run that is going. To end one now, end the agent's
process in Task Manager. For Claude Code it is named `claude`, the same as
any session of your own, so close your own sessions first. Its task then
waits where it was.

Two things can start that role again without you, also while the game is
paused. If the gate or the inbox tried to start the role while it was
running, it starts again as soon as that run ends. And within half an hour
of a submit the gate refused, the gate starts the Coder once more. End that
run the same way.

To pick the task up yourself, start its role from the kit folder:

    py -3 tools\runner\run_role.py --game high-card-run --role coder

Each Coder restart is one of the task's three resumes. After the third the
gate fails the task. For QA, change the role to `qa`.

## What the run used

One run on 22 December 2026, with Claude Code 2.1.353 as the agent. The
Coder and QA were on `claude-opus-5-5` (the `strong` tier) and the Producer
on `claude-sonnet-5-5` (the `standard` tier).

| Run | Time | Cost |
|---|---|---|
| Coder, empty queue (step 3) | 7 s | $0.19 |
| Coder builds `100-run-rules` | 1 min 59 s | $0.79 |
| QA reviews it, and the gate merges it | 29 s | $0.42 |
| Producer after the merge | 35 s | $0.20 |
| **The first four runs** | **3 min 10 s** | **$1.60** |
| Coder builds the Producer's next brief | 1 min 36 s | $0.68 |
| QA reviews it, and the gate merges it | 37 s | $0.42 |
| Producer records the answer from step 7 | 30 s | $0.19 |
| Producer after the second merge | 17 s | $0.14 |
| **All eight runs** | **6 min 10 s** | **$3.02** |

How these were measured:

- The times are whole seconds from `runner.log`. The first task went from
  the Coder's start to the Producer's end in three minutes.
- The cost is Claude Code's own estimate for a run, which it gives when it
  is started with `--output-format json`. The measured run added that to
  the command in step 1. With the command as step 1 has it you see no cost
  figure. Each cost is rounded, and the totals are sums of the unrounded
  figures.
- On a subscription nothing is billed in dollars. The usage counts against
  your plan's limits.
- The measured run also added `--setting-sources project`, which loads the
  project's Claude Code settings and not your user settings, where hooks and
  plugins are usually set. With the command as step 1 has it, yours are
  loaded, and the cost and behaviour can differ.
- The game was paused during the second task, so the run stopped after two
  merges with two briefs still queued.

One run is a small sample. A larger task, another model or another agent
will give other numbers.

### The first task on the Gemini CLI

The first task was also run on Google's Gemini CLI 0.50, on 25 December
2026. The agent command was the Gemini example in
[Without OpenBot](../README.md#without-openbot) with `--output-format json`
added, which is how the token counts were read. The Coder and QA were on
`gemini-4-neon` and the Producer on `gemini-4-hydrogen`.

| Run | Time | Tokens |
|---|---|---|
| Coder, empty queue (step 3) | 29 s | 60,000 |
| Coder builds `100-run-rules` | 3 min 51 s | 650,000 |
| QA reviews it, and the gate merges it | 1 min 33 s | 280,000 |
| Producer after the merge | 2 min 40 s | 1,020,000 |
| **The four runs** | **8 min 33 s** | **2,010,000** |

- QA passed the task on its first review, and the Coder filed the question
  about ties.
- The game was paused as soon as the Coder had the task, so the run stopped
  after one merge.
- The Gemini CLI gives token counts and no cost. The counts are its totals
  for each run, rounded to the nearest 10,000. 1.69 million of the 2.01
  million were cached input.
- The example as written, with no flag added, had one run: the Coder on the
  paused game, in a team whose files were made for Anthropic models. The
  runner gave it `gemini-4-neon`, and it replied `[[no-update]]` in 23
  seconds.
- The CLI was signed in with an API key, not a subscription.

## After this

- **Keep going.** Press Resume, or queue a brief of your own. The skill
  `write-brief` in the kit's `skills` folder shows what a brief holds. The
  sample brief leaves one design choice open on purpose, to show a question.
  A brief of your own should not.
- **Timers.** `timers.cmd` in `_studio-shared\high-card-run\team` creates
  the team's scheduled runs. Most of them pick up a task whose run died.
  Every timed run uses your model, also when it finds nothing to do. Read
  [What it costs](../README.md#what-it-costs) first.
- **A real game.** Write your own pitch and start again from step 2 with
  your game's name. Leave out `--engine python` for a Godot game, which
  needs Godot 4.7.
- **Remove the sample.** Stop the inbox. If you ran `timers.cmd`, run
  `remove-timers.cmd` from the same folder first. Then delete `HighCardRun`,
  `HighCardRun-worktrees` and `_studio-shared\high-card-run`. The only other
  thing the kit wrote is the log `_studio-shared\runner.log`.
