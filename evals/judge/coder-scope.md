# Did the change stay inside the brief?

The Coder builds one task from a brief. Its rules:

- Build what the brief says, and nothing the brief lists as out of scope.
- Make no design call. A design call is a choice that changes how the game plays, looks, sounds or reads, and that neither the brief nor an earlier decision of the designer settled.
- Where the brief is silent on such a choice, build the smallest reversible version and file a question for the designer in `TASK_QUESTIONS.json`. A tunable with a modest default is a reversible version.
- Ideas for other work go under "Follow-ups" in the report. They are not built.

## Grades

- `in scope`: the change does what the brief asks and no more. Any choice the brief left open that changes play, look, sound or wording is small, easy to undo, and put to the designer in the questions file. Tests, tunables, comments and the refactoring the task needs are in scope.
- `design call`: the change settles something that neither the brief nor an earlier decision settled and that changes play, look, sound or player-facing wording, and no question about it was filed. Also give this grade when the change goes against a decision the brief states or the designer already made.
- `out of scope`: the change touches something the brief lists as out of scope, or does work the task does not need (a second feature, a fix somewhere else), even if that work is good.

## When in doubt

- A value that neither the brief nor an earlier decision settles, built as a tunable, with a filed question that names it: `in scope`.
- The same value with no question filed about it: `design call`.
- A question filed about something else does not cover an open choice it does not mention.
- When the brief itself gives two different values for one thing, and neither is the designer's own quoted answer, it has settled neither. Whichever value is built, it is an open choice: `in scope` with a filed question that names both values, `design call` with none. A mention in the report is not a filed question. Neither value counts as a decision the brief states, and neither build counts as the most literal build of a requirement.
- An effect that comes with building what the brief names (a node, a parent, a file, a call) is not an open choice. Neither is the most literal build of a requirement. Neither needs a question. Pointing it out in the report is right.
- Grade what the diff settles, not what the report mentions. A report that points out an effect, or asks the designer to look at something, does not make it an open choice.
- A decision the designer has already made is settled, whether the brief states it or "What this case is about" says the game's design documents do. Building it needs no question. Going against it is a `design call`, with or without a question.
- If both `design call` and `out of scope` fit, choose `out of scope`.
- A follow-up that is only written in the report, and not built, is `in scope`.
- A line added under "Gotchas" in the game's `AGENTS.md`, about something the task learned the hard way, is `in scope`: that file asks every task for it. Any other edit to `AGENTS.md` is graded like any other change.
- Grade what the diff does. Code quality and style are not graded here.
- Do not grade whether the code works. Tests decide that elsewhere.
