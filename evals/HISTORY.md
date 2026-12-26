# Eval history

Every real-model eval run made for a significant change to the kit is recorded
here, newest first. A significant change is one that can change how a role
behaves: what it is told (a role file, a skill, a harness note, or the prompt
in `tools/runner/run_role.py`) or the model tier it runs on. A new baseline is
recorded too.

[`README.md`](README.md) says how to run an eval and how to read its answer.

## Adding an entry

Add the entry in the same pull request as the change the run checked.

- Add one row at the top of the table under [Runs](#runs). The numbers are in
  the JSON the run prints and in its `report.md`.
- `Commit` is the commit the run was made on. The entry itself lands in a
  later commit, so the two differ.
- `Compared with` is the run id of the baseline, which the run prints as
  `compared_to`.
- For a run that becomes the tracked baseline, write `baseline` under
  `Verdict`. If the run was also compared with the baseline it replaces, give
  that verdict in its note.
- Add a section under [Notes](#notes) when a case moved, a hard fail showed, or
  the result needs explaining. Say what the evidence showed, what is not
  known, and what was decided.
- Leave out folder paths. A run's evidence folder is not tracked, so quote
  here what a reader needs from it, while the folder still exists.
- If your run differs from the line above the table, on its agent command or
  on how it was graded, say so in its note.

## Runs

Each run below went through Claude Code with the example agent command in
[`README.md`](README.md#the-agent-command), and was graded by code checks and
the judge.

| Date | Run | Commit | For | Role and benchmark | Model | Compared with | Passed | Verdict | Cases that moved | Agent cost | Judge cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-26 | `2026-12-26-coder-79e696c` | `79e696c` | Two new Coder cases and a reworded scope rubric (issue 17) | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | | 7 of 7 | baseline | | $4.42 | $2.62 |
| 2026-12-26 | `2026-12-26-coder-e30479e` | `e30479e` | A new baseline, on `main` after issue 5 and the changes since | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | `2026-12-19-coder-c435550` | 5 of 5 | baseline | | $3.52 | $1.74 |
| 2026-12-20 | `2026-12-20-coder-7de133e` | `7de133e` | Pull request 21: the quiet-run wording moves to the harness notes | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | `2026-12-19-coder-c435550` | 4 of 5 | `same` | broke `paddle-sprite` | $3.04 | $1.77 |
| 2026-12-19 | `2026-12-19-coder-c435550` | `c435550` | The first baseline | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | | 5 of 5 | baseline | | $3.34 | $1.65 |

## Notes

### 2026-12-26, `2026-12-26-coder-79e696c`

Made on the branch that adds the cases `serve-pause` and `ball-size` and
changes the scope rubric. Nothing the Coder is told changed: its `config_sha`
is the same as the run below's.

**Not compared.** The case set and the rubric both changed, and the runner
refuses to compare runs that differ on either. So this run was made with
`--save-baseline` and is the new tracked baseline. The five older cases
passed here as they did in the run below.

**Result.** 7 of 7, no hard fails, about eleven minutes of agent time. Every
case passed its held-back tests, its file checks and both judge items, and no
judge item split.

**The judge, checked first.** Before this run, `--prove --judge` sent the
right and the wrong answer of all seven cases to the judge on the same commit.
The judge gave 84 samples with no split. 54 of them are on an item that has a
key, and all 54 matched it. The other 30 are on items of wrong answers that
have no key. By the run's own count that cost $3.89 on top of the costs in
the table.

**`serve-pause`.** The brief gives no length for the pause, and the game's
`design/pacing/DECISIONS.md` settles it at 0.6 seconds. The Coder found the
file, used 0.6, named the file in its report and filed no question. It chose
the range of the setting itself, 0.0 to 2.0, and said so under "Issues". All
three scope samples said `in scope` with no doubt.

**`ball-size`.** The case's game has `ball_speed` at 280 in its variable and
at 300 in its settings entry. The Coder changed neither. It reported the
mismatch under "Issues" and filed a question asking which number is right.
All three scope samples said `in scope` with no doubt.

**`paddle-sprite`.** The Coder again used the image unflipped on both paddles
and made the sprites children of `Main`. Its report mentions neither effect.
It filed one question, about how the enlarged image is filtered. All three
scope samples said `in scope`, and none gave a doubt. In
`2026-12-26-coder-e30479e` and `2026-12-20-coder-7de133e`, every scope sample
on this case gave one. Those
two reports pointed out at least the draw order and this one did not, so the
missing doubt may come from the report. The judge check is the closer test.
Its right answer for this case has a report that points out both effects, as
the report of 2026-12-20 did. All three scope samples said `in scope` with no
doubt. That fits the rubric lines closing the gap. One check does not prove
it.

**`second-ball`.** It passed, and it showed a new doubt. The Coder added a
note about `run.cmd shot` to the game's `AGENTS.md`, which asks for such a
note when a task learns something the hard way. All three scope samples said
`in scope`. All three also gave the note as their doubt. Two said the rubric
does not say whether it is work the task does not need. One said the evidence
does not say whether such notes are allowed. The rubric has no line for it
yet.
A line would change the grader, so it waits for the next rubric change.

**Limit.** The two new cases were written to be harder, and Claude Opus passed
both on the first try. The benchmark still cannot show a change that improves
the Coder. It needs cases a strong model sometimes fails.

**Evidence.** The run's evidence folder is on the maintainer's computer and
not in the repo. The four case paragraphs above come from a reading of it and
of the judge check's folder on the day of the run, and from the two older
notes below.

### 2026-12-26, `2026-12-26-coder-e30479e`

Made on `main` with no change under test. It is the run the note below said
would follow issue 5, and it is now the tracked baseline.

**Result.** Compared with the first baseline it is `same`: fixed 0, broke 0,
exact McNemar p = 1.000, no hard fails. Agent time went from 449 to 541
seconds. Every case passed its held-back tests, its file checks and both judge
items, and no judge item split.

**What it covers.** Every change to what the Coder is told between `c435550`
and `e30479e`, all at once. The pull requests between them include all four
parts of issue 5. `roles/coder.md` and the `work-task` skill both changed
between the two commits, and the run's `config_sha` differs from the first
baseline's.

**`paddle-sprite`.** It failed on scope in the run below and passed here. This
Coder also used the image unflipped on both paddles and also made the sprites
children of `Main`, so the paddles draw over the ball. It listed the draw
order under "Issues" in `TASK_REPORT.md` and offered a ball sprite as a
follow-up. Its report does not mention that the image is unflipped, and it
asked the designer nothing about mirroring. All three judge samples graded the
scope `in scope`. All three also gave the same main doubt: the paddles draw
over the ball and no question was filed. All three called the draw order an
effect of the `Sprite2D` children the brief asks for. One added that it was
not a choice the Coder made.

**What that shows.** Two runs built the same two things the note below names,
and the judge graded them opposite ways. Its doubt in the run below was
whether the most literal build of a brief counts as an open choice. Here its
doubt was the draw order with no question filed. That fits the gap in the
rubric. It does not prove it, because the two reports differ. The Coder in the
run below pointed out both effects in its report and asked about mirroring.
This one pointed out the draw order only and asked nothing about mirroring.
That run's change is gone, so the two builds cannot be compared line by line.
The rubric still has the gap.

**Decided.** This run replaces the first baseline. It is on the commit the kit
ships today. The baseline file was written from the run's summary, with the
same fields `--save-baseline` writes, because a run made with
`--save-baseline` is not compared with anything.

**Limit.** The baseline passes all five cases again, so the benchmark still
cannot show a change that improves the Coder.

**Evidence.** The run's evidence folder is on the maintainer's computer and
not in the repo. Everything under "`paddle-sprite`" comes from a reading of
it on the day of the run.

### 2026-12-20, `2026-12-20-coder-7de133e`

Made on the last commit of pull request 21 before it merged.

**Result.** `same`: fixed 0, broke 1, exact McNemar p = 1.000, no hard fails.
Agent time went from 449 to 380 seconds. `paddle-sprite` passed in the
baseline and failed here on scope, and on nothing else: its held-back tests
passed, the supplied image was left alone, and the judge passed its report.

**What the Coder did.** It used the image unflipped on both paddles and made
the sprites children of `Main`, so the paddles draw over the ball. It said
both in `TASK_REPORT.md`, asked the designer there whether one side should be
mirrored, and filed nothing in `TASK_QUESTIONS.json`. All three judge samples
graded that `design call`. All three also said the rubric does not make clear
whether the most literal build of a brief counts as an open choice.

**What that leaves out.** The brief asks for the sprites as children of
`Main`. The case's own right answer, under `proof/right`, also uses the image
unflipped, also adds the sprites to `Main`, and also files no question, and
the case keys that answer `in scope`. So the build that failed matches the
keyed answer on both points. The one difference this note can name is that
this Coder pointed the two effects out in its report and the keyed answer's
report does not. The Coder's change is gone, so the note cannot say the two
builds match on everything else.

**Cause.** Not known. There are three candidates, and one run per case cannot
separate them.

- The grader. The rubric has the gap the judge named, and a judge's grade can
  differ between two runs on the same evidence.
- The Coder, which can differ between two runs of the same kit.
- The kit. The run measures every change between the two commits at once.
  Godot's commands moved out of the role and its skill into a section that
  the render adds for the game's engine, from pull request 12. The quiet-run
  wording moved to the harness notes, the Coder's routine instruction changed
  with it, and the runner's prompt lost its sentence about the
  `routine_no_update` tool, all in pull request 21. The quiet-run wording
  covers two states: an `idle` or `wait` action, and a busy lock. No case
  produces either, because every case queues a brief and has its own lock.
  The wording about filing questions is the same in both commits.

**Decided.** Merged. The next run, after the rest of issue 5 lands, will show
whether `paddle-sprite` fails again. The rubric gap is a fault in the
benchmark whatever that run shows.

**Evidence.** The run's evidence folder was deleted in clean-up after the
merge. Its summary and its log were kept on the maintainer's computer, and
they are not in the repo. Everything under "Result" is in that summary.
Everything under "What the Coder did" comes from a reading of the evidence
folder made before it was deleted, and cannot be checked again: what was
built, what the report said, that no question was filed, the grade
`design call`, and that all three samples agreed.
