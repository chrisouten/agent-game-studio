---
name: run-playtest
description: The Playtester's procedure for running a bot or AI playtest batch and reporting what it shows. Use for the weekly playtest routine, when the Producer asks for a playtest of a new build, or when asked what the AI player thought of the game.
---

# Run a playtest batch

`GATE` means `py -3 "<repo>\tools\studio\studio_task.py"`. Paths are in your
AGENTS.md. The harness contract is `docs/playtest_hooks.md` in the repo.
`PLAYTEST` means the game's playtest command, from the Commands section of
the repo's `AGENTS.md`.

## 0. Can it run?

- The harness file that section 3 of `docs/playtest_hooks.md` names is not
  in the repo: the harness is not built.
  In a scheduled run, end quietly (call the `routine_no_update` tool, or
  reply with exactly `[[no-update]]`). If the designer asked in chat, say so in
  one line.
- `GATE status` shows a task in progress, or the lock held: an AI batch
  (`--player ai`) stops quietly, the same way, and tries on the next run.
  Never queue behind the lock. A bot-only batch may still run, by the rule in
  step 2.

## 1. Refresh the worktree

    git -C "<worktrees>\_playtest" checkout --detach main

(Create it the first time with
`git -C "<repo>" worktree add --detach "<worktrees>\_playtest" main`.)
Note the commit: `git -C "<worktrees>\_playtest" rev-parse --short HEAD`.

## 2. Run the batch, under the lock

Default: three seeds, the AI player, with the fun debrief. The AI player's
backend, model and effort are the ones in `tools\ai_player\ai_player.json`;
do not pass others. From inside `_playtest`:

    GATE lock-run --label playtest -- PLAYTEST --seeds 1-3 --player ai --ai-feedback fun --out "<shared>\playtest\<yyyy-mm-dd>_<label>"

A bot-only batch (`--player bot`) costs no model usage and can be larger.
When the lock is free, run it under `lock-run` like any other batch.

**Bot-only while a task holds the lock.** The designer allows this, and only
this, without the lock:

- `--player bot` only. Never an AI batch, never anything else.
- Only inside `<worktrees>\_playtest`. Never the repo's main checkout or a
  task worktree.
- One batch at a time, in the foreground. Wait for it to end before starting
  another.
- At below-normal CPU priority, so the Coder's test run is not slowed. From
  inside `_playtest`, in cmd:

      start "" /belownormal /wait /b PLAYTEST --seeds 1-20 --player bot --out "<shared>\playtest\<yyyy-mm-dd>_<label>"

  (From PowerShell, wrap it: `cmd /c start "" /belownormal /wait /b PLAYTEST ...`.)
  The processes it starts inherit the low priority.
- Note in `findings.md` that it ran beside a coding task, and which one.

Anything bigger than three AI seeds, or a different model, needs the
designer's approval first: file a question and stop.

If the command is cut off, the batch folder may still hold
`ai_work\progress.json`; keep it and say the run was unfinished.

## 3. Throw away junk

Open each `run_<seed>.json`. In its `ai` block compare `fallbacks` with
`calls`. If the bot answered more than about 15% of the decisions, the usage
limit or a bug played instead of the AI. That run describes the bot. Do not
report anything from it as a finding. If every run is junk, write that in
`findings.md` and stop.

## 4. Render and read

    py -3 -I tools\ai_player\fun_report.py "<batch folder>"

Read `summary.md`, `fun_feedback.md` and the decision lists in the run
records. Sort what you see into two piles:

- **Harness bugs:** an illegal option offered, the AI lacking information a
  player has, the AI given information a player lacks, a crash, a decision
  the policy never got asked. These make the findings untrustworthy; they go
  to the Producer.
- **Game findings:** a strategy that always wins, a choice nobody takes, a
  stretch the AI called flat, a rule the AI misread the same way twice (the
  game may be explaining it badly).

## 5. Write `findings.md` in the batch folder

- What was run: commit, seeds, player, model, effort, time and cost.
- What was discarded, and why.
- Harness bugs, each with the run and decision it showed up in.
- Game findings, each with its evidence: seed, decision, what was offered,
  what was chosen, the AI's stated reason.
- What this batch cannot tell you. Three AI runs are a hint, not a measurement.

## 6. Hand off

- Harness bugs: tell the Producer in the channel, with the path to
  `findings.md`. The Producer queues fixes.
- A finding that suggests a design change: one question per finding
  (skill `write-questions`), with the evidence linked, filed with
  `GATE ask playtest-<yyyy-mm-dd> <file>`. Describe what happened and offer
  options. Do not propose numbers.
- Nothing worth a question: say so. An uneventful batch is a fine result.

Reply with three or four lines: what ran, what was discarded, the count of
harness bugs and findings, and where `findings.md` is.
