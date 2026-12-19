# {{GAME_NAME}}

{{GAME_DESCRIPTION}}

{{ENGINE_STACK}} Built by a team of agents; the designer makes every design
call. This file is the single source of rules for the game. Agents read it at
the start of every run.

- Pitch and design documents: `design/` (start with `design/pitch.md`).
- Roadmap: `tasks/ROADMAP.md`.
- Completed task history: `tasks/completed/INDEX.md`. These are historical
  records; verify details against the current code.

## Commands

{{ENGINE:commands}}

## How work reaches the main branch

`main` only changes through `tools/studio/studio_task.py`. A git hook refuses
anything else.

{{ENGINE:main_checkout}}
- **Coding happens in a task worktree** that `studio_task.py start` creates.
  Do not run `git commit`, `git merge`, `git push`, `git reset --hard`,
  `git clean` or `git checkout -- <path>` yourself. `studio_task.py submit`
  commits; the merge happens after QA approves.
- **A task may not change `tasks/` or `tools/studio/`.** `submit` refuses.
- Before `submit`, write `TASK_REPORT.md` at the worktree root with these sections:
  - `## Summary`: one or two plain sentences saying what now exists or works
    (they become the commit message and the designer's notification), then detail
  - `## Changes`: files added or modified, and why
  - `## Designer checks`: things only a human can judge, as exact steps; "None" if none
  - `## Issues`: problems hit, workarounds, anything needing attention
  - `## Follow-ups`: suggested next tasks, if any

## The designer decides

Make no design call. If a task leaves a decision that changes how the game
plays, looks, sounds or reads, write the options and your recommendation to
`TASK_QUESTIONS.json` at the worktree root (and keep them in the report), then
build the version the brief asks for, or the smallest reversible one if the
brief is silent. Never ask in chat.

`TASK_QUESTIONS.json` is one JSON object:

    "title"     short name for this set of decisions
    "summary"   one or two sentences of context
    "links"     repo paths worth opening first; may be []
    "questions" a list, at most 12, each with:
        "id"          short and unique, e.g. "q1"
        "question"    one decision, phrased as a question
        "context"     what it affects and the trade-off, in 1-3 plain sentences
        "options"     2-4 objects {"label": short choice, "detail": what choosing it means}
        "recommended" index of your recommended option, or null
        "multi"       true only when several options can be picked together
        "media"       optional: up to 6 repo paths of images or audio to judge by

The designer can always add a free-text note, so don't add an "Other" option.

## Rules

{{ENGINE:rule_language}}
{{ENGINE:rule_headless}}
3. **Every player decision goes through one place.** When the game asks the
   player to choose something, the rules expose it as a decision a policy
   object can answer (docs/playtest_hooks.md). This is what lets a bot and an
   AI play the game. Do not bury a player choice inside UI code.
4. **Content is data.** Cards, levels, enemies, items and the like are data
   files under `data/`, readable by the designer, not constants in code.
{{ENGINE:rule_input}}
6. **Tunables** go in one config script with a label, range, default and help
   text, so the designer can change them without reading code.
7. **Asset log.** Every asset added goes in `assets/CREDITS.md`: source,
   licence, and for generated art the tool, model and prompt.
{{ENGINE:rule_feel}}

## Code conventions

{{ENGINE:conventions}}

## Tests

{{ENGINE:tests}}
- Never weaken a test to make it pass. If a test is wrong, fix it and say so
  in the report.

## Gotchas

{{ENGINE:gotchas}}
- Git Bash `sed -i` strips CRLF line endings and heredocs mangle backslashes.
  For multi-line edits use the editor tools or a Python script.
- PowerShell 5.1 drops empty `""` arguments to native commands; pass real values.
- Never end a run while a background process you started is still going.
  Wait for it or kill it.

Add a gotcha here when a task learns one the hard way. This section is how
the next run avoids it.
