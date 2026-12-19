---
name: work-task
description: The Coder's procedure for one run of the task queue. Use at the start of every "work the queue" routine run, and whenever asked to do, resume or finish a coding task. Covers asking the task gate what to do, working in the task worktree, the report and questions files, and submitting for review.
---

# Work one task

`GATE` below means `py -3 "<repo>\tools\studio\studio_task.py"`, with the repo
path from your AGENTS.md. Every gate command prints one JSON object. Read its
`action` and `message` and do what they say. Exit code 2 means "not now".

## 1. Ask the gate

    GATE next

| `action` | Do this |
|---|---|
| `start` | `GATE start`. It takes the coding lock, creates the worktree and prints its path. Go to step 2. |
| `resume` | An earlier run ended before `submit`, or QA asked for changes. Go to the printed worktree. Run `git status` and `git log --oneline -5` to see what is there. If `qa_notes` is set, read that file first and fix exactly what it lists. Go to step 2. |
| `finish` | `GATE finish`, report the result, end the run. |
| `failed` | The gate failed an abandoned task. Run `GATE next` once more. |
| `idle`, `wait` | Nothing to report. End the run quietly: call the `routine_no_update` tool and write nothing else. If you do not have that tool, reply with exactly `[[no-update]]`. No sentence, no status line. |

If `start` says the lock is busy, another game is coding. End the run the same
quiet way.

A run that did nothing must not leave a message: the designer gets a
notification for every reply. Write a reply only when a task started, moved
forward, finished or failed.

## 2. Work, inside the worktree only

1. `cd` to the worktree path. Every file you touch is under it.
2. Read `AGENTS.md` in the worktree. Then read the brief (the `brief` path).
3. Read the code the brief names before changing it. Check
   `tasks/completed/INDEX.md` for earlier tasks it builds on; those reports
   are historical, so verify against the current code.
4. Do the task. Add or update tests for what you changed.
5. Run the tests you added or changed, by name, until they pass. The test
   command is in `AGENTS.md`, under Commands. Do not run the whole suite
   yourself: it can take longer than one tool call is allowed, and `submit`
   runs all of it. For anything visual, capture it the way `AGENTS.md` says
   and look at the picture.
6. Never leave a background process running. Wait for it or kill it.

**Ending your reply ends the run.** Nothing wakes you when a background
command finishes. A reply such as "Waiting for the suite to finish" leaves the
task stuck until someone notices. If a command is still running, keep waiting
for it in this run (step 4 has the way to wait for `submit`); never end the
run to wait.

Do not run `git commit`. Do not touch `tasks/` or `tools/studio/`.

## 3. Write the report

`TASK_REPORT.md` at the worktree root:

    ## Summary
    One or two plain sentences saying what now exists or works. Then detail.
    ## Changes
    Files added or modified, and why.
    ## Designer checks
    Exact steps for things only a human can judge. "None" if none.
    ## Issues
    Problems hit, workarounds, anything needing attention.
    ## Follow-ups
    Suggested next tasks, if any.

The first sentences of Summary become the commit message and the designer's
notification, so say what changed for the game, not what you did.

If the task leaves a decision that is the designer's, also write
`TASK_QUESTIONS.json` (skill `write-questions`).

## 4. Submit

    GATE submit

`submit` runs the whole test suite and can take 10 minutes or more. Run it
once, in the foreground, with the longest timeout your tool allows, and wait
for its JSON.

If the tool call times out, or the command is moved to the background, the
submit is still running. Do not end the run and do not start a second
`submit`. Wait for it:

    GATE wait

`wait` blocks for up to 9 minutes until the submit has ended, then prints
where the task stands. Its `action` is one of the three below, or `wait_more`:
run `GATE wait` again. Use `wait` here, not `next`: every `next` on a task in
progress counts as one of its three resumes.

- `wait_for_review`: tests passed and the work is committed on the task
  branch. Reply "<slug> is ready for review" and end the run. Do not touch the
  worktree again.
- `fix`: the tests failed; the message has the output. Fix the cause, then
  `GATE submit` again. Two failed submits are allowed; the third fails the task.
- `refused`: read the message (missing report, protected paths, no changes)
  and correct it.

## If the task cannot be done

Write the question file if a decision is needed, then:

    GATE fail --reason "<one clear sentence the Producer can act on>"

This keeps the worktree for inspection and frees the lock. Reply with the
reason and end the run.
