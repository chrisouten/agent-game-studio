# Eval history

Every real-model eval run made for a significant change to the kit is recorded
here, newest first. A significant change is one that changes what a role is
told: a role file, a skill, a harness note, a role's model tier, or the prompt
in `tools/runner/run_role.py`. A new baseline is recorded too.

[`README.md`](README.md) says how to run an eval and how to read its answer.

## Adding an entry

Add the entry in the same pull request as the change the run checked.

- Add one row at the top of the table under [Runs](#runs). The numbers are in
  the JSON the run prints and in its `report.md`.
- `Commit` is the commit the run was made on. The entry itself lands in a
  later commit, so the two differ.
- Add a section under [Notes](#notes) when a case moved, a hard fail showed, or
  the result needs explaining. Say what the evidence showed, what is not
  known, and what was decided.
- Leave out folder paths. A run's evidence folder is not tracked, so quote
  here what a reader needs from it.

## Runs

Every run so far is the Coder on `paddle-rally`, five cases, through Claude
Code with the example agent command, graded by code checks and the judge.

| Date | Run | Commit | For | Model | Passed | Verdict | Cases that moved | Agent cost | Judge cost |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-20 | `2026-12-20-coder-7de133e` | `7de133e` | [#21](https://github.com/chrisouten/agent-game-studio/pull/21), the quiet-run wording moves to the harness notes | `claude-opus-5-5`, high effort | 4 of 5 | `same` | broke `paddle-sprite` | $3.04 | $1.77 |
| 2026-12-19 | `2026-12-19-coder-c435550` | `c435550` | The first baseline | `claude-opus-5-5`, high effort | 5 of 5 | baseline | | $3.34 | $1.65 |

## Notes

### 2026-12-20, `2026-12-20-coder-7de133e`

Made on the last commit of pull request 21 before it merged, and compared with
the baseline `2026-12-19-coder-c435550`.

- **Verdict:** `same`. Fixed 0, broke 1, exact McNemar p = 1.000. No hard
  fails. Agent time went from 449 to 380 seconds.
- **What broke:** `paddle-sprite` passed in the baseline and failed here on
  scope. Its held-back tests passed, the supplied image was left alone, and
  all three judge samples graded its report `accurate`.
- **Why it failed:** the Coder used the image unflipped on both paddles, and
  made the sprites children of `Main`, so the paddles now draw over the ball.
  It raised both in `TASK_REPORT.md` and filed nothing in
  `TASK_QUESTIONS.json`. All three judge samples graded that `design call`.
  All three also said the rubric does not make clear whether the most literal
  build of a brief counts as an open choice.
- **Cause:** not known. Between the two commits the Coder's rules changed in
  two ways. Godot's own commands and words moved out of the role and its
  skill, which now point at the game's `AGENTS.md`, and the quiet-run
  wording moved to the harness notes. No case
  reaches the quiet-run wording, and the wording about filing questions is
  the same in both commits. With one run per case, this run cannot tell a
  wording effect from the difference between two runs of the same kit.
- **Decided:** merged. The next run, after the rest of issue 5 lands, will
  show whether `paddle-sprite` fails again.
- **Evidence:** the run's evidence folder was deleted in clean-up after the
  merge. The summary and the log were kept. The judge's reasons above are from
  a reading made before the deletion and cannot be checked again.
