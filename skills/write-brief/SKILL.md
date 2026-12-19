---
name: write-brief
description: How the Producer writes a task brief and queues it through the task
  gate. Use when turning a settled decision, an answered question, a bug note or
  a follow-up into a task for the Coder, or when asked to queue, split or
  rewrite a task.
---

# Write and queue a brief

## Before writing

1. **Is it yours to queue?** Yes for bug fixes with clear intended behaviour, technical debt, test gaps, and anything the designer has decided (an answered question, a `design/**/DECISIONS.md` entry, the pitch). Anything else that changes play, look, sound or wording is a question for the designer first (skill `write-questions`) or a backlog card.
2. **Is it one change?** One brief is one reviewable change, a few hours of work at most. If the report would need "and also", split it and link the parts with `depends_on`.
3. **Check it is not already done or queued:** `GATE status`, and `tasks/completed/INDEX.md`.

## The file

1. **Choose the number.** List every brief in `tasks/new/`, `tasks/inprogress/`, `tasks/completed/` and your own briefs folder. Take the next free number in steps of 5 above the highest one used. `GATE status` does not show every used number, so never rely on it alone. The gate refuses a number or name already in use, and each refusal costs a round trip.
2. **Name it** `<number>-<kebab-slug>.md`, with a slug that says what it delivers.
3. **Write the file with a file-write step**, starting from `<repo>\tasks\TEMPLATE.md`. Do not use a shell heredoc: nested quotes and `$` in the body break the shell (unexpected EOF) and leave a partial file.

Frontmatter:

    ---
    priority: 100          # lower runs first; 50 for urgent fixes
    depends_on: 105, 110   # optional: numbers or names that must be completed first
    not_before: 2026-11-20T08:20:00Z   # optional: hold until this UTC time
    timeout_minutes: 120   # optional
    ---

Sections, all required unless marked:

- `# Title`: what will exist, in a few words.
- `## Goal`: what should exist or work when done. One short paragraph.
- `## Context`: files and systems involved, earlier tasks it builds on, and **the decision it carries out**, quoted with its source (the questions file and question id, or the `DECISIONS.md` path and date).
- `## Requirements`: specific and testable. Each is something QA can check. Include the edge cases you know of.
- `## Out of scope`: what not to touch. Name the tempting things.
- `## Verification`: tests to add, what to measure. For anything visual, the exact screens to capture (the game's `AGENTS.md` has the command).
- `## Designer checks` (optional): what the designer should try by hand.

The Coder sees only this file and the repo. Do not write "as discussed". Do not leave a design choice open inside a brief: if you find one while writing, stop and ask the designer.

## Check before queuing

- The number and name appear in no existing folder or briefs folder.
- Every required section is present and non-empty.
- Each requirement can be checked by QA without asking anyone.

## Queue it

    GATE queue <path to the brief>

The gate checks the name, number, sections and dependencies, copies the file to `tasks/new/` and commits it. If it refuses, fix what it names.

For a card the designer should pick from later, not work to start now:

    GATE queue <path> --backlog

## After a failed task

Read `tasks/failed/<slug>/error.log` and the files beside it. Then one of:

- The brief was unclear or too big: write a corrected brief under a new number, and leave the failed one where it is as the record.
- It failed for a passing reason (a usage limit, a flaky import): `GATE retry <slug>` once. Never retry the same brief unchanged twice.
- It needs a decision: file the question, and wait.
