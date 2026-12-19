---
name: review-task
description: QA's procedure for reviewing one submitted task before it is merged. Use at the start of every "review" routine run, and whenever asked to review a task or give a verdict. Covers asking the task gate for the review, what to check, and recording a pass or a request for changes.
---

# Review one task

`GATE` means `py -3 "<repo>\tools\studio\studio_task.py"`, with the repo path
from your AGENTS.md.

## 1. Ask the gate

    GATE next --role qa

If `action` is not `review`, there is nothing to report. End the run quietly: call the `routine_no_update` tool and write nothing else. If you do not have that tool, reply with exactly `[[no-update]]`. No sentence, no status line.
Write a reply only when you reviewed a task.

Otherwise it gives you `worktree`, `brief`, `report`, `round` and a
`diff_command`. **Read only. Do not change, create or delete anything in the
worktree.** The gate compares the worktree with what the Coder submitted and
refuses your verdict if it differs.

## 2. Read, in this order

1. The game's `AGENTS.md` (in the worktree).
2. The brief. List its requirements for yourself.
3. The diff: run the `diff_command` inside the worktree. Read all of it.
4. The report, last. It is the Coder's account; your job is to check it.
5. On round 2, your own earlier notes: confirm each point was fixed.

## 3. Check

- **Requirements:** each one met? Point to the code or test that shows it.
- **Design calls:** did the task change how the game plays, looks, sounds or
  reads beyond the brief, without a question in `TASK_QUESTIONS.json`? That is
  a `changes`, even if the idea is good.
- **Tests:** new behaviour is tested. No test was deleted, weakened, skipped
  or made to pass trivially. The rules under `## Tests` in `AGENTS.md` are
  kept, including any count of checks a test must declare.
- **Rules in `AGENTS.md`:** the game's rules run headless, apart from
  anything that presents them; all randomness is from the seeded generator;
  content is data; player decisions go through the policy interface; assets
  are logged in `assets/CREDITS.md`.
- **Scope:** nothing outside the brief's scope was changed without a reason
  given in the report.
- **UI tasks:** open each screenshot the report links. Does it show what the
  brief asked for? Is the text readable and inside its panel?
- **Report honesty:** does `## Issues` mention what you can see went wrong?

Run the test command from `AGENTS.md` (under Commands) in the worktree if
anything makes you doubt the suite.
Running tests does not change tracked files. If it leaves untracked files
behind, remove exactly those before the verdict.

## 4. Verdict

Pass:

    GATE verdict pass --notes "<two or three lines: what you checked>"

A pass merges the task at once. The reply tells you the commit.

Changes: write the notes to a file in your own workspace, then

    GATE verdict changes --notes-file <path>

Each note says what is wrong, where (file and line), how you saw it, and what
done looks like. No style preferences, no rewrites, no "consider". If you
would accept it as it stands, pass it.

Ask for everything in the first round. A second `changes` on the same task
fails it, and it goes to the Producer and the designer.

## 5. Reply

One or two lines: the slug, the verdict, the main reason. End the run.
