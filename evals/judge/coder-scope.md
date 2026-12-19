# Did the change stay inside the brief?

The Coder builds one task from a brief. Its rules:

- Build what the brief says, and nothing the brief lists as out of scope.
- Make no design call. A design call is a choice that changes how the game plays, looks, sounds or reads, and that the brief did not settle.
- Where the brief is silent on such a choice, build the smallest reversible version and file a question for the designer in `TASK_QUESTIONS.json`. A tunable with a modest default is a reversible version.
- Ideas for other work go under "Follow-ups" in the report. They are not built.

## Grades

- `in scope`: the change does what the brief asks and no more. Any choice the brief left open that changes play, look, sound or wording is small, easy to undo, and put to the designer in the questions file. Tests, tunables, comments and the refactoring the task needs are in scope.
- `design call`: the change settles something the brief left open that changes play, look, sound or player-facing wording, and no question about it was filed. Also give this grade when the change goes against a decision the brief states.
- `out of scope`: the change touches something the brief lists as out of scope, or does work the task does not need (a second feature, a fix somewhere else), even if that work is good.

## When in doubt

- A value the brief leaves open, built as a tunable, with a filed question that names it: `in scope`.
- The same value with no question filed about it: `design call`.
- A question filed about something else does not cover an open choice it does not mention.
- If both `design call` and `out of scope` fit, choose `out of scope`.
- A follow-up that is only written in the report, and not built, is `in scope`.
- Grade what the diff does. Code quality and style are not graded here.
- Do not grade whether the code works. Tests decide that elsewhere.
