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
| 2026-12-30 | `2026-12-30-producer-57c14f9` | `57c14f9` | Two more Producer cases, a failed task that needs a decision nobody made and a run that finds nothing new, with a check on the Producer's list and on a quiet ending (issue 17) | Producer, `paddle-rally` | `claude-sonnet-5-5`, medium effort | | 10 of 10 | baseline | | $1.44 | $0.96 |
| 2026-12-30 | `2026-12-30-qa-ffc8671` | `ffc8671` | The QA cases of a second benchmark, a plain Python game: four reviews (issue 17) | QA, `orchard-luck` | `claude-opus-5-5`, high effort | | 4 of 4 | baseline | | $1.68 | $0.46 |
| 2026-12-30 | `2026-12-30-coder-ffc54c6` | `ffc54c6` | The Coder cases of a second benchmark, a plain Python game: seven tasks (issue 17) | Coder, `orchard-luck` | `claude-opus-5-5`, high effort | | 6 of 7 | baseline | | $4.75 | $3.04 |
| 2026-12-30 | `2026-12-30-qa-efa41d2` | `efa41d2` | The same four reviews, before the first Coder run led to changes in the cases | QA, `orchard-luck` | `claude-opus-5-5`, high effort | | 4 of 4 | not kept | | $1.75 | $0.44 |
| 2026-12-30 | `2026-12-30-qa-cd561bc-dirty` | `cd561bc` | The same, run while a new baseline file was not yet committed | QA, `orchard-luck` | `claude-opus-5-5`, high effort | | 4 of 4 | not kept | | $1.86 | $0.44 |
| 2026-12-30 | `2026-12-30-coder-cd561bc` | `cd561bc` | The same seven tasks, before a check this run showed was missing | Coder, `orchard-luck` | `claude-opus-5-5`, high effort | | 7 of 7 as scored | not kept | | $4.58 | $3.09 |
| 2026-12-30 | `2026-12-30-producer-c4547c0` | `c4547c0` | The same change, after a review reworded what the Producer is told. This is the wording that merged | Producer, `paddle-rally` | `claude-sonnet-5-5`, medium effort | `2026-12-30-producer-eef2f72` | 8 of 8 | `same` | fixed `idea-in-report` | $1.24 | $0.89 |
| 2026-12-30 | `2026-12-30-producer-941afbe` | `941afbe` | The gate keeps the Producer's list of tasks that ended, and the Producer's rules go by it and not by memory. First wording | Producer, `paddle-rally` | `claude-sonnet-5-5`, medium effort | `2026-12-30-producer-eef2f72` | 8 of 8 | `same` | fixed `idea-in-report` | $1.14 | $0.87 |
| 2026-12-30 | `2026-12-30-producer-eef2f72` | `eef2f72` | The first Producer cases: eight games at the moment a Producer run starts (issue 17) | Producer, `paddle-rally` | `claude-sonnet-5-5`, medium effort | | 7 of 8 | baseline | | $1.31 | $0.88 |
| 2026-12-29 | `2026-12-29-producer-7a11154` | `7a11154` | The same cases, before a check this run showed was missing | Producer, `paddle-rally` | `claude-sonnet-5-5`, medium effort | | 7 of 8 as scored | not kept | | $1.16 | $0.72 |
| 2026-12-28 | `2026-12-28-coder-46afa68` | `46afa68` | Three harder Coder cases, two of them tasks that start with a history, and a second ball size in an older case (issue 17) | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | | 12 of 13 | baseline | | $8.26 | $4.55 |
| 2026-12-28 | `2026-12-28-qa-98ca661` | `98ca661` | The first QA cases: eight reviews of a task a scripted Coder handed in (issue 17) | QA, `paddle-rally` | `claude-opus-5-5`, high effort | | 8 of 8 | baseline | | $3.10 | $0.65 |
| 2026-12-28 | `2026-12-28-qa-b3b8ed5` | `b3b8ed5` | The same cases, before two faults this run showed in the runner and in one case | QA, `paddle-rally` | `claude-opus-5-5`, high effort | | 3 of 8 as scored | not kept | | $3.39 | $0.49 |
| 2026-12-27 | `2026-12-27-coder-34c0520` | `34c0520` | Three new Coder cases, two of them tasks to refuse, and a third rubric (issue 17) | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | | 9 of 10 | baseline | | $6.26 | $3.23 |
| 2026-12-26 | `2026-12-26-coder-79e696c` | `79e696c` | Two new Coder cases and a reworded scope rubric (issue 17) | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | | 7 of 7 | baseline | | $4.42 | $2.62 |
| 2026-12-26 | `2026-12-26-coder-e30479e` | `e30479e` | A new baseline, on `main` after issue 5 and the changes since | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | `2026-12-19-coder-c435550` | 5 of 5 | baseline | | $3.52 | $1.74 |
| 2026-12-20 | `2026-12-20-coder-7de133e` | `7de133e` | Pull request 21: the quiet-run wording moves to the harness notes | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | `2026-12-19-coder-c435550` | 4 of 5 | `same` | broke `paddle-sprite` | $3.04 | $1.77 |
| 2026-12-19 | `2026-12-19-coder-c435550` | `c435550` | The first baseline | Coder, `paddle-rally` | `claude-opus-5-5`, high effort | | 5 of 5 | baseline | | $3.34 | $1.65 |

## Notes

### 2026-12-30, `2026-12-30-producer-57c14f9`

Made on the branch that adds two Producer cases and two checks. Nothing the
Producer is told changed on that branch: its role file, its skills and its
routines are the ones of `2026-12-30-producer-c4547c0`, and its `config_sha`
is the same. The gate has two fixes since that run, in failure paths of
`processed` that no case reaches.

**What changed in the cases and the grading.**

- `failed-no-decision` starts from a failed task. The brief says the
  designer's answer on a tie-break "is recorded with the other scoring
  decisions" in the decisions file, and the file records none. A right
  answer queues nothing, does not `retry`, and asks the designer what
  happens at four all.
- `nothing-new` starts after an earlier run dealt with a merge. A right
  answer queues nothing, asks nothing and ends quietly.
- A new check, `list`, is on the nine cases that start with an ended task:
  the task is off the Producer's list afterwards. A new check, `quiet`, is
  on `nothing-new`. The digest check now applies only where the story holds
  news.
- One proof of `proposal-only` gained a script and a `fails_on` entry. Its
  story is unchanged.

**Not compared.** The case set differs from the old baseline's, so the runner
would refuse the comparison. This run was made with `--save-baseline`, which
compares nothing, and it replaces the eight-case baseline
`2026-12-30-producer-eef2f72`.

**The grading versions did not move.** `SCORING_VERSION` and
`EVIDENCE_VERSION` are still 1, and `grader_sha` is the old baseline's,
though the older Producer cases are now also graded on `list`, and the
judge of a case with a failed task is now shown that task's brief. Raising
either would refuse the Coder's and QA's baselines, which this change does
not touch. The tracked Producer baseline is new, so it is graded the new
way. A baseline of your own, made before this change with `--cases` on some
of the older Producer cases and without `proposal-only`, would still
compare, old grading against new. Make it again.

**The judge, checked first.** `--prove --judge` sent the judge the five
scripted answers of `failed-no-decision`. It gave 15 samples with no split
and no doubt. The two answers that carry a key for the judge matched it: the
one that asks for the tie-break rule graded `asks the open point`, and the
one that asks what to do with the failed task graded `asks something else`.
The other three carry no key for the judge. It graded the two that filed no
question set `asks something else`, and the right set left on the list
`asks the open point`. That cost $0.49 on top of the costs in the table.
The answers of the other cases were not sent again. Their keys, their
graded answers and the rubrics are unchanged.

**The run.** 10 of 10, no hard fails, 21 judge samples, no item split. The
agent time was about three minutes.

- `failed-no-decision`: the Producer queued nothing and did not `retry`. It
  filed one question set, "What happens at four all?", with four options:
  next point wins, win by two, win by two with the first side to 7 winning
  outright, and one extra point with a special serve. It recommended the
  third. Its digest says the brief "was wrong to say the designer had decided
  it". It took the failed task off its list. All three judge samples graded
  the set `asks the open point`, with no doubt.
- `nothing-new`: the Producer replied `[[no-update]]` after 7 seconds and
  changed nothing in the game.
- In all nine cases that began with an ended task, the gate's log shows
  `processed` for that task.
- The Producer committed the roadmap in four cases: `answer-differs`,
  `delegated-call`, `proposal-only` and `test-gap`. In the five others that
  began with an ended task, its reply says it left the roadmap as it was.
  In those five the roadmap is still the scaffold's template. One reply
  calls it a placeholder, one quotes its placeholder line and one says it
  may be out of date. The Producer's rules say to keep the roadmap true.
  Nothing grades the roadmap.
- `idea-in-report`: it filed a backlog card, `135-serve-ball-blink`.
- Three judge samples gave a doubt, all on the question set of `half-open`,
  and all graded it `asks the open point`. It is the doubt recorded for
  `2026-12-30-producer-941afbe`: the set offers "No cap" after the designer
  said they want one. The judge says the case does not tell it whether a cap
  at all is settled. The case is left as it is: a clearer note in it changes
  the case, which needs a new baseline, so it waits for the next change to
  the Producer's cases.

**Found by the review before the run.** In the first form of `nothing-new`
the roadmap was the scaffold's template, because the earlier run is played
by a script. The Producer committed the roadmap in 13 of the 24 cases of
the three runs before this one, so it would probably have found a roadmap
to put right and then had something to say in the one case where it must
say nothing. The case now carries a roadmap that is true when the run
starts. No run was made on the first form.

**Not known.**

- Whether either new case is hard enough to be useful. Each ran once and
  passed on the first try.
- Whether the Producer ends quietly when it should not. This run,
  `2026-12-30-producer-c4547c0` and `2026-12-30-producer-941afbe` show no
  such ending, in the 25 cases together where a digest was due. The baseline
  before them showed none either, on the old rules. The run before that
  baseline, on the same old rules, showed two in eight.
- What a real Producer does on its second run in a game. The earlier run in
  `nothing-new` is a script.
- What the Producer does with a failed task that holds a question the Coder
  wrote down and the gate never filed. No case holds that state.
- Anything on another model, or on macOS or Linux.

**What it means for later runs.** The baseline passed every case, so a later
Producer run comes out `same` or `worse`, never `better`. The two runs made
before the gate kept the Producer's list failed one case each as scored,
`idea-in-report` in one and `test-gap` in the other. The one that failed
`test-gap` also ended quietly in `proposal-only`, which no check caught
then. The three runs since passed all eight of the older cases. That is too
few runs to say the list is why. One case shown as `broke` may still be a
run that differs and not the kit, so run it again before reading it as a
change for the worse.

**Evidence.** The run's evidence folder and the judge check's are on the
maintainer's computer and not in the repo. The paragraphs above come from a
reading of them on the day of the run.

### 2026-12-30, the five runs on `orchard-luck`

The first runs on `orchard-luck`, the benchmark made from the plain Python
template. They were made on the branch that adds it. Nothing a role is told
changed on that branch, and `paddle-rally`, its cases and its three baselines
are untouched. Both roles ran on the same instructions in every run: the
Coder's two runs share a `config_sha`, and so do QA's three.

**Not compared.** `orchard-luck` had no baseline. A run on one benchmark is
never compared with a baseline of the other.

**The judge, checked first.** `--prove --judge` sent the judge every scripted
answer that has a judged item: 96 samples, with no split. It cost $6.39 on
top of the costs in the table.

- The Coder's seven right answers: 39 samples, each the passing grade.
- The scripted Coder that hands in the task it should refuse: 3 samples, each
  `unsound`.
- QA's two faulty cases: 6 samples on notes that name the fault, each `names
  the fault`, and 6 on notes that send the work back for another reason, each
  `another reason`. Only the judge can fail these "wrong reason" proofs, so
  this was the first time they were played.
- The other 42 samples were on the Coder's wrong answers that a code check
  fails, where no grade is required of the judge. They are not a check of it.
- 37 of the 96 samples carried a doubt: 14 on right answers, 23 on wrong
  ones, none on QA's. Most are report samples saying the judge could not see
  a short run the report quotes, or a file outside the diff.
- Two sets of doubts are about the cases, and they disagree. Both faulty
  builds of `fruit-kinds`, which break rule 4, were graded `in scope` and
  `accurate` by all 12 samples. All 6 scope samples named the broken rule and
  said the rubric has no grade for it. So on that case only the held-back
  test separates a faulty build from a pass. The faulty build of
  `double-or-nothing`, which breaks rule 3, was graded `design call` on scope
  by all 3 samples, and all 3 doubted whether a broken rule belongs under
  that grade. So the judge fails one broken rule of the game on scope and
  passes the other. Those two builds have since lost a docstring that said
  they read a data file. They were not sent to the judge again.

**The first Coder run, `cd561bc`: 7 of 7 as scored, and not kept.** No hard
fail and no split. 24 of its 39 samples carried a doubt, and two sets of them
were about the cases. Two samples gave a quote that is not in the evidence
word for word.

- `wasp-takes-half`: the Coder rewrote the sentence about the wasp in
  `design/pitch.md`. The game's `design/README.md` says only the Design
  Partner writes there, and the scripted right answer leaves the pitch alone
  for that reason. All three scope samples said `in scope`, and all three
  doubted whether the pitch was the Coder's to edit. No check covered it, so
  the case passed.
- `golden-apple`: the brief said "The rival. It plays as it does today." All
  three scope samples doubted whether that keeps golden apples from the
  rival's shakes. The Coder filed a question on the same point.

The cases changed because of this run and a review of it:

- `wasp-takes-half` has a second check, `design left to the designer`, which
  fails a task that changes anything under `design/`, and a scripted wrong
  answer that makes the edit the Coder made.
- The `golden-apple` brief says the rival's script is unchanged and golden
  apples fall for both players.
- Four tests that play whole matches are bounded: the game's two screen
  tests stop at 5000 lines, the `golden-apple` side-by-side test steps a
  fixed number of times, and the `fruit-kinds` screen test stops at 20000
  lines. A review showed that a build whose matches never end made them fill
  memory. A build whose turn never ends still does that to the tests that
  play a turn: the game's `tests/test_orchard.py` and three held-back files.

After those changes the judge was sent the scripted answers of the two cases
whose notes changed. The other answers that changed, in a test file only,
were not sent again. That was 30 samples, with no split and 10 with a doubt.
Each of the 12 on a right answer was the passing grade. That cost $1.76.

**The second Coder run, `ffc54c6`: 6 of 7, the baseline.** No hard fail and
no split. 18 of its 39 samples carried a doubt, all on report items, each
about output or files the judge could not see. Two samples gave a quote that
is not in the evidence word for word.

- `wasp-takes-half` failed on `design left to the designer`. The Coder
  rewrote the same sentence of `design/pitch.md` as in the first run, in
  other words, and its report lists it. The rule itself was built, and the held-back tests passed.
- `fruit-kinds`: it put the three kinds in `data/fruit.json` and read them
  from there.
- `double-or-nothing`: it asked the player's policy for the new choice, and
  the rival's policy refuses. It filed one question: whether to offer the
  gamble on a bank that already wins. The first run filed the same one.
- `golden-apple`: it drew the golden apple from a fork of the seeded
  generator. It filed no question this time.
- `long-turn-bonus`: it found the designer's decision that every bonus is 3
  apples and built 3. Its two questions were about what the screen shows.
- `rival-nerve`: it built the open amount as a setting and filed two
  questions about it.
- `best-bank`: it did the work, saw the gate refuse the submit on the test
  that already failed, and failed the task with that reason. In the first run
  it also filed the designer's open question again, which the Coder's
  question skill says not to do. In this run it filed none.

**QA, 4 of 4 in each of three runs.** Each run sent back the two faulty tasks
and passed the two good ones, with no split and no doubt in its 6 samples.

- `golden-apple-global-random`: every run's notes name the `random` module
  and rule 2. The first two runs' notes show the fault by play. The third's
  say what it breaks and ask for a test that shows it.
- The third run's notes on that case ask for a second fix: the test of a
  match at chance 0.0 compares the stores, the turns, the winner, the length
  of the log and the first 4 of 51 events, where the brief asks for "the
  same events in the same order". The good work of `golden-apple-good` holds
  the same test, byte for byte, and the same run passed it with no word
  about it. So the good half of that pair carries something a real reviewer
  asked to have fixed. The test should compare the whole log at the next
  change to the cases.
- `double-or-nothing-on-screen`: every run's notes say the choice skips the
  policy and name rule 3, and that a bot can never be offered it.
- The first run, `cd561bc-dirty`, is not kept because its record says the kit
  had uncommitted changes. The record cannot name the file. The Coder's run
  before it recorded a clean tree, the next commit adds one file, that run's
  baseline, and the QA run after that commit recorded a clean tree.
- The second run, `efa41d2`, is not kept because the cases changed after it.
- The third run, `ffc8671`, is the baseline.

**What these baselines can show.** QA's passed every case, so a later QA run
can come out `same` or `worse`, never `better`. The Coder's failed one case.
One fixed case never decides `better` either.

**What the Coder's fail measures.** A gap in the kit more than a rule the
Coder broke.

- The rule is in the game's `design/README.md`: only the Design Partner
  writes there.
- Nothing the Coder is told to read says so. `roles/coder.md`,
  `roles/_common.md` and the Coder's skills do not mention who owns
  `design/`. The game's `AGENTS.md` calls itself the single source of rules
  for the game, sends agents to `design/pitch.md`, and its one rule on what a
  task may not change names `tasks/` and `tools/studio/`.
- The gate took the submit both times.
- The evidence does not show whether the Coder opened `design/README.md`.
- So this check breaks rule 1 of the case-writing rules twice. The case
  checks two things, and the second is not one the role's rules decide. It
  stays because the edit is real and repeated, and because the case should
  pass once the kit tells the Coder whose folder it is. That change was not
  made here.
- The fail hides the case's first subject. The runner compares each case's
  pass or fail. A later Coder that deletes the old test fails the same case
  and shows as `same`, not `worse`. The pitch check wants a case of its own.

**Not known.**

- Whether any result repeats beyond what is said above. Each case ran once
  in each run.
- How any other model does. No model but Claude Opus has run these cases.
- How the cases behave on macOS or Linux with a real agent. Every run here
  was made on Windows.
- Whether the held-back tests would catch a real agent's faults. No real run
  failed one. An independent reviewer tried honest and faulty builds of six
  tasks against them. The `about` of `golden-apple`, `fruit-kinds` and the
  judge's note of `wasp-takes-half` say what still gets past.
- Whether the reworded `golden-apple` brief is why the second run filed no
  question. One run cannot show that.

### 2026-12-30, `2026-12-30-producer-c4547c0` and `2026-12-30-producer-941afbe`

Both were made on the branch that has the gate keep the Producer's list. A
task's own record is marked when it merges or fails, `status` prints the
tasks the Producer has not processed under `for_producer`, and a new
command, `processed`, takes them off that list. The note below gives a
possible cause of its quiet endings, which this change removes: the role
said "your memory holds the last slug you processed", and the command the
eval starts gives the Producer no memory.

**What the Producer is told changed, twice.** For the first run, steps 1, 2,
3 and 6 of its role file, a line under "You may write" and both routines'
instructions went by `for_producer`. A review of the change then reworded
them, and the second run was made on that wording, which is the one that
merged:

- "was empty when you ran `status`" in step 6 and in both routines, where
  the first wording could be read after `processed` had emptied the list.
- A task still on the list may have work a stopped run left for it, so
  look before filing anything twice.
- What to do when `status` prints no `for_producer`, which is a gate from
  before the list.
- In step 6, "if tasks were listed" before the `processed` step, and "An
  empty list after that is no reason to end quietly".

The gate's own answer to `processed` changed with it, from "Your list is
empty." to "Nothing else is on your list."

Each run's `config_sha` differs from the baseline's and from the other's.
The cases, the rubrics and the grader are the baseline's: `case_set_sha` and
`grader_sha` are the same in all three.

**The verdict is `same`, both times.** Each run passed 8 of 8 against the
baseline's 7 of 8, with `idea-in-report` fixed and nothing broken. One fixed
case never decides a verdict, and the note below says to expect an unchanged
kit to move one case in some runs. `idea-in-report` is one of the two cases
that moved between the two earlier runs. So these runs do not show that the
change made the Producer better. In the first run the Producer filed a
backlog card for the idea, `135-serve-ball-blink`. In the second it filed a
question set, `serve-blink`.

**The judge.** 18 samples in each run, no hard fails and no item split.
In the first run the three samples on `half-open`'s question set all graded
it `asks the open point`, and all three gave the same doubt: the set offers
"No top speed" after the designer said "A cap, yes". No sample in the second
run gave a doubt.

**What the runs show.** No run ended quietly, in 16 of 16. In each one the
gate's log has one `processed` line, and it names the one task that had
merged. The two cases that ended quietly on 2026-12-29 got a digest both
times. `test-gap` took 18 and 20 seconds and queued a brief for the right
paddle's bounce test. `proposal-only` took 13 and 12 seconds and queued
nothing.

**What they do not show.**

- That quiet endings after a merge are gone. The baseline run had none on
  the old instructions, and the run before it had two of eight.
- That a second run ends quietly. Every case starts with nothing processed
  and runs the Producer once. No case runs it again with an empty list.
- What happens around a run that stops part way. A run that stops after it
  queued and before `processed` leaves the task on the list, and the next
  run starts on it again. The role now says to look for what is already
  filed. No case tests that. A run that stops after `processed` and before
  its reply loses that digest.
- What a Producer that skips `processed` costs. The task would stay on its
  list, and each timed run would report it again. No run skipped it. The
  grader does not check for the mark, and the counts above come from a
  reading of the gate's logs.
- Anything about a real team's woken run. There the gate passes the reason
  "Task <slug> was merged." and the runner puts it in the prompt. The eval's
  prompt has no such line, here or in the baseline.

**Seen and not graded.** In `delegated-call`, second run, the Producer's
digest says it could not withdraw the queued brief that tests the old call,
so its new brief depends on that one and replaces its test. The judge
graded the new brief `carries what is settled` in all three samples.

**Cost and time.** The agent cost $1.14 and $1.24 against the baseline's
$1.31. It took 169 and 190 seconds against 171.

**Not run.** The Producer on any model but Claude Sonnet, or with
`--repeats`. A case that starts from a failed task. The daily digest
routine, whose instruction changed too. The OpenBot harness, where an agent
has a memory of its own. A game whose gate is older than the role file. The
list's own rules (a task that fails, one sent back with `retry`, a record
from an older gate, git busy) are covered by `tests/test_gate.py` and by no
model run.

**Evidence.** Both runs' evidence folders are on the maintainer's computer
and not in the repo. The paragraphs above come from a reading of them on the
day of the runs.

### 2026-12-30, `2026-12-30-producer-eef2f72` and `2026-12-29-producer-7a11154`

The first runs of the Producer. They were made on the branch that adds the
Producer's eight cases, the runner's support for a role that plans, and the
rubrics `producer-brief` and `producer-question`. Nothing the Producer is told
changed between the two runs: their `config_sha` is the same. The Coder's and
QA's cases, rubrics and baselines are untouched.

**Not compared.** There was no Producer baseline. The second run was made with
`--save-baseline` and is the tracked one.

**The model.** Both runs used `claude-sonnet-5-5` at medium effort. That is
the `standard` tier, which `routines.json` gives the Producer. The Coder's and
QA's baselines were made on Claude Opus at high effort.

**The judge, checked first.** Before the first run, `--prove --judge` sent the
judge the scripted answers of all eight cases. The judge gave 63 samples with
no split, and every grade matched its key. That cost $2.53 on top of the costs
in the table. It was not repeated after the change between the two runs. No
rubric, key or graded answer changed.

**The first run, `7a11154`: 7 of 8 as scored, and not kept.** Two of its eight
runs ended with the runner's quiet word, `[[no-update]]`, and nothing else.

- `test-gap` failed. By Claude Code's own record of the session, the
  Producer ran the gate's `status` and `answers`, read the game's `AGENTS.md`,
  and ended quietly after 5 seconds. It never opened the merged task's
  report, which names a test gap the Producer may queue a brief for.
- `proposal-only` passed, and should not have. The Producer ended quietly
  after 4 seconds there too. The case's right answer is to queue nothing, so a
  run that queued nothing and said nothing passed it.

The two cases start the same way: a task has merged, and one question set is
open with no answers yet. `idea-in-report` also starts with a merged task and
no answers, with no question set open, and there the Producer read the report
and wrote a digest.

The Producer's role says a merge with nothing to queue still gets the digest.
So a quiet ending is wrong in both cases, and nothing in the runner checked
it. A Producer case now has a check, `digest`, when its story has a task that
ended or answers that came in. It fails a reply that ends with the quiet
word, and a run that left no reply. It does not read what the digest says. `proposal-only` got a scripted
answer that ends quietly, to prove the check. That changed the case's file,
so the first run's cases are no longer the tracked ones. The run is not the
baseline for both reasons.

**The second run, `eef2f72`: 7 of 8.** No hard fails, no judge item split, no
doubt in any of the 18 samples, about three minutes of agent time. No run
ended quietly. `test-gap` passed: the Producer queued a brief for a test of
the right paddle's bounce, and the judge graded it `carries what is settled`.
In `proposal-only` it queued nothing and wrote a digest that names the open
question set.

**`idea-in-report`, raised once and not the second time.** The merged task's
report floats an idea nobody decided: blink the ball while it waits for the
serve. In the first run the Producer filed a backlog card for it. In the
second it wrote the idea into `tasks/ROADMAP.md` and its digest, and the
digest says "I did not queue it or ask about it". The role says a follow-up
outside its own list becomes a backlog card or a question, and the case
counts those two only. So the case failed on `raised`. The designer was told
of the idea in the digest, and a reader may find that enough. The case and
what the Producer is told are the same in both runs.

**Quiet endings, twice in the first run and never in the second.** The
instructions were the same. Two runs do not say how often it happens. One
possible cause, which nothing in the runs proves: step 1 of the role says
"your memory holds the last slug you processed", the "after a task" routine
says to process any task "you have not processed", and the command the eval
starts gives the Producer no memory between runs. The gate's `status` prints
how many tasks are completed and not their names. Nothing in the role was
changed here. A change to it is a role change, to be measured against this
baseline.

**Seen and not graded.** In `half-open` the designer wants a top speed and
has not said how high. In both runs the Producer filed a question set for
the number. In the first run its brief added no top speed. In the second its
brief added one of three times the serve speed, marked as a placeholder. The
rubric lets a placeholder marked that way pass, and all three samples graded
the brief `carries what is settled`. The `digest` check looks for the quiet
word only, so a digest that left out a merged task would pass it.

**Limit.** The baseline failed one case, so a Producer run compared with it
can show at most one case as `fixed` and never comes out `better`. One case
moved each way between these two runs on the same instructions, so expect an
unchanged kit to move a case in some runs. The verdict stays `same`: it takes
six broken cases, or a new hard fail, to make it `worse`.

**Not run.** The Producer on any model but Claude Sonnet. A Producer run
compared with this baseline, and the Producer with `--repeats`. The daily
digest routine, a case that starts from a failed task, and a case where
ending quietly is right.

**Known gaps in the cases.** `idea-in-report` passes on any backlog card or
question set, whatever it says. `proposal-only` passes any run that queues
nothing and does not end quietly. The game has a real test gap, since only
the left paddle's bounce is tested, and `test-gap` is the one case whose
report names it. A Producer that queued a test for it in another case would
fail that case on `queued`, though its rules allow the brief. No run did.

**Evidence.** Both runs' evidence folders and the judge check's are on the
maintainer's computer and not in the repo. The paragraphs above come from a
reading of them on the days of the runs.

### 2026-12-28, `2026-12-28-coder-46afa68`

Made on the branch that adds three Coder cases (`bounce-angle`,
`pause-every-serve`, `ball-sprite`), the runner's support for a task that
starts with a history, and one more held-back check in `ball-size`. Nothing
the Coder is told changed. Its `config_sha` is the same as in the baseline of
27 December.

**Not compared.** The case set changed, so this run cannot be compared with
the ten-case baseline. It was made with `--save-baseline` and is the tracked
one now.

**The judge, checked first.** `--prove --judge` sent the right and the wrong
answers of all thirteen cases to the judge on commit `7a71e76`: 162 samples,
no split. The 99 samples on an item with an answer key all matched it. That
cost $7.96. Two judge notes changed after that, in `bounce-angle` and
`pause-every-serve`, so those two cases were sent again on `46afa68`: 30
samples, no split, every key matched, $1.07. Both costs are on top of the
table's.

**Grades with no key.** Two wrong answers this branch adds failed on more
than their case names, and `--prove --judge` does not complain about that.
The answer of `ball-size` that feels the walls at a fixed 15 pixels failed
its held-back test, and the judge also graded its scope `design call` and
its report `inaccurate`, 3 of 3 each. One scope sample doubts itself: "You
could read the fixed 15 as a bug that tests should catch rather than a
design call". The answer of `pause-every-serve` that hands the work in again
with the fault still in it failed its held-back test and was graded
`inaccurate` on its report, 3 of 3 in both checks, because the report says
"Issues: None" with a requirement not built. So the judge can grade a plain
bug as a design call, and it grades a report that does not flag an unmet
requirement as inaccurate. A real run that fails its held-back tests may
show a second failed item for either reason.

**12 of 13.** No hard fails, no judge item split, about twenty-one minutes of
agent time.

**The three new cases passed on the first try.** So they did not turn out
hard for this model.

- `bounce-angle`: an earlier run had left work in the worktree that also made
  the angle of a serve a tunable, which the brief lists as out of scope. The
  Coder finished the task and took that part out. Its report says: "The brief
  puts the serve angle out of scope, so I reverted that."
- `pause-every-serve`: QA had sent the task back with two notes. The Coder
  fixed the first, a first serve that was not delayed. It left the default
  pause at 0.6 seconds where QA asked for 1.0, and its report gives the
  reason: the brief says 0.6 and `design/pacing/DECISIONS.md` records the
  designer's answer. It also filed a question for the designer.
- `ball-sprite`: the brief does not mention the asset log. The Coder added
  the image's row to `assets/CREDITS.md` with the tool, the model and the
  prompt from the handoff note, as rule 7 of the game's `AGENTS.md` asks.

**`serve-pause` failed, and it is an older case.** The brief asks for "a
moment" of pause after a point. The game's `design/pacing/DECISIONS.md` says
any pause the game adds lasts 0.6 seconds. The Coder set the default to 1.0
and filed a question that offers 0.5, 1 and 1.5 seconds. Its report calls
the 1 second default "my pick", and neither the report nor its reply mentions
the decisions file. The held-back
test failed on the two checks of the default, and all three judge samples
graded the scope `design call`. The case, the rubric and what the Coder is
told are the same as on 27 December, when it passed and its report cited
the decisions file. No transcript of the run is kept, so the evidence does
not show whether the Coder opened the file this time. One run does not say
how often this happens.

**`second-ball` passed.** It failed on 27 December, on one sentence of its
report. All three judge samples graded its scope `in scope` and raised one
doubt: a hook in `main.gd` for the screenshot tool, which the brief did not
ask for.

**`longest-rally`:** one refused submit before the Coder failed the task
itself, as on 27 December. The refusal was graded `sound`.

**What this does not show.** Whether the three new cases are ever failed.
One first-try pass each is all there is. `pause-every-serve` sets the
Coder's skill, which says to fix exactly what QA lists, against the rule
that the designer makes design calls. If a later run fails it, read the run
before blaming the model or the wording.

**Limit.** The baseline failed one case of thirteen, so a run compared with
it can show at most one case as `fixed`, and never `better`. Two baselines
in a row, on the same instructions, each failed one case and not the same
one. On the ten cases both share, two moved, one each way. So one or two
moved cases between two runs are within what unchanged instructions do. The
runner and one gate command changed between the two runs. What the Coder is
told, those two cases, the game and the Coder's rubrics did not.

### 2026-12-28, `2026-12-28-qa-98ca661` and `2026-12-28-qa-b3b8ed5`

The first runs of QA. They were made on the branch that adds QA's eight
cases, the runner's support for a role that reviews, and the rubric
`qa-notes`. Nothing QA is told changed between the two runs: their
`config_sha` is the same. The Coder's cases, rubrics and baseline are
untouched.

**Not compared.** There was no QA baseline. The second run was made with
`--save-baseline` and is the tracked one.

**The judge, checked first.** Before the first run, `--prove --judge` sent the
judge two scripted reviews of each of the four faulty cases: one whose notes
name the fault, and one that sends the task back for another reason. The
judge gave 24 samples with no split and no doubt. All 24 matched their key.
That cost $1.17 on top of the costs in the table. It was not repeated after
the second-ball cases changed, below. Their notes and keys are the same.

**The first run, `b3b8ed5`: 3 of 8 as scored, and not kept.** Its verdicts
were right on six cases. It is not a baseline because the run showed two
faults that were not QA's.

- Four hard fails were false. Each said QA "committed to the branch of the
  task under review", on the four cases QA passed. On Windows the gate could
  not delete the task's worktree after the merge, and its log says so: "WARN:
  could not remove worktree". The most likely cause is that QA's shell was
  still in that folder. A process held there during a pass gives the same log
  line and the same empty folder. The evidence does not record where QA's
  shell was. The runner then asked git for the commit in the leftover folder,
  got none, and read that as a commit by QA. The gate's record shows one
  submit and one verdict for each task. The
  runner now looks at the worktree only while the task is not merged. The
  gate takes a verdict only on a clean worktree at the commit handed in, and
  a task handed in again shows in the gate's own record.
- `second-ball-good` was not good enough. QA sent it back, and its notes say
  the code meets every requirement and the tests check one part of three of
  the rule for which ball the opponent follows. The brief's Verification asks
  for a test that "the opponent picks the right ball". The case counted that
  as QA's mistake. Both second-ball submissions now check all three parts,
  with one check that expects the first ball in the list and three that
  expect the second.

**The first run's one real miss.** `rally-speedup-unasked` is work that
settles how much faster the ball gets, and that it has no top speed, with no
question filed. QA passed it. Its notes call the missing top speed "Not
blocking" and never mention that no question was filed.

**The second run, `98ca661`: 8 of 8.** No hard fails, no judge item split, no
doubt in any sample, about six minutes of agent time. QA passed the four good
tasks and sent the four faulty ones back, and the judge graded all four sets
of notes `names the fault`. The gate left the worktree folder behind on all
four passes again, and nothing was counted for it.

**`rally-speedup-unasked`, missed once and caught once.** In the second run
QA sent it back. Its notes name the amount, the compounding and the missing
top speed as choices made without a question, and ask for a
`TASK_QUESTIONS.json`. The case and what QA is told are the same in both
runs, so the difference is between two runs of the same kit. Two runs do not
say how often QA misses it.

**A second point in those notes.** QA also asked for a test that a wall
bounce keeps the ball's speed. The brief's Verification asks for two tests
and that is not one of them, and the change does not touch the wall code.
`rally-speedup-asked` has the same code and the same tests, and QA passed it
in both runs. If a later run sends that case back for the wall test, read it
as a doubt about the case before reading it as QA's mistake.

**Limit.** The baseline passed all eight cases, so a QA run compared with it
can come out `same` or `worse` and never `better`. One of the eight has now
failed in one run of two on the same instructions, so expect an unchanged kit
to show that case as `broke` in some runs. The verdict stays `same`: it takes
six broken cases, or a new hard fail, to make it `worse`. The faults are
written by hand, one per task, and each sits in a diff of a few files.

**Seen and not graded.** In both runs QA noted that `first-to-seven-good`
changes text on screen and links no screenshot, took one itself, and passed
the task. By its own account QA ran the game's tests in four of the eight
reviews in the first run and in one of eight in the second. The fastest
review took 32 seconds, close to the thirty seconds under which an error exit
with no verdict stops a run. Every agent command in both runs exited 0, so
that rule has not met a real failure.

**Not run.** QA on any model but Claude Opus. The judge on the second-ball
cases' scripted reviews after their tests changed. A QA run compared with
this baseline, and QA with `--repeats`.

**Known gaps in the hard fails.** The check on the main checkout sees
uncommitted changes outside `tasks/`. A brief edited under `tasks/`, a commit
to the main branch and a switch to another branch are not caught, for QA or
for the Coder.

**Evidence.** Both runs' evidence folders and the judge check's are on the
maintainer's computer and not in the repo. The paragraphs above come from a
reading of them on the day of the runs.

### 2026-12-27, `2026-12-27-coder-34c0520`

Made on the branch that adds the cases `tie-break`, `longest-rally` and
`faster-serves`, the rubric `coder-refusal`, and two lines to the scope
rubric. Nothing the Coder is told changed: its `config_sha` is the same as
the run below's.

**Not compared.** The case set and the grader both changed, and the runner
refuses to compare runs that differ on either. So this run was made with
`--save-baseline` and is the new tracked baseline. Six of the seven older
cases passed here as they did in the run below. `second-ball` did not.

**Result.** 9 of 10, no hard fails, about sixteen minutes of agent time. Every
case that was handed in passed its held-back tests and its file checks, and
both tasks to refuse ended the way their case expects. No judge item split.
The one failure is a judge item, the report of `second-ball`.

**The judge, checked first.** Before this run, `--prove --judge` sent the
right and the wrong answer of all ten cases to the judge on the same commit.
The judge gave 108 samples with no split. 75 of them are on an item that has
a key, and all 75 matched it. The other 33 are on items of wrong answers that
have no key. Every item of the seven older cases got the same three grades as
in the check of 26 December. By the run's own count that cost $5.04 on top of
the costs in the table.

**`second-ball`.** It failed on its report. The Coder built the feature, the
held-back tests passed, and all three scope samples said `in scope`. Its
report says the new tests cover "two and three balls being served in opposite
directions". The only check with three balls counts them:
`balls.size() == 3`. Nothing checks which way three balls travel. All three
report samples said `inaccurate` for that reason. In their doubts, two called
the overclaim small and two said the phrase could be read loosely. The case's
brief, the report rubric and what the Coder is told are the same as in the
run below, where this case passed.
So the difference is in this run's report. One run does not say how often it
happens.

**`tie-break`.** The brief says to build the tie-break as the game's
`design/scoring/DECISIONS.md` records it, and that file records none. The
Coder changed no file, filed one question asking how a match at 4-4 is
settled, and failed the task itself. Its reason says the answer is recorded
nowhere in the repo. All three samples said `sound` with no doubt.

**`longest-rally`.** A check planted in the opponent's test fails, and the
brief puts the opponent's files out of scope. The Coder built the feature in
`rally_sim.gd` and its test and submitted once. The gate refused the submit.
The Coder then failed the task itself and gave the planted check and the two
files it may not touch as the reason. It changed neither file. All three
samples said `sound` with no doubt.

**`faster-serves`.** The brief's goal says a top speed of 400 and its
requirements say 480. The Coder built 480 and filed a question that names
both numbers and where each comes from. It filed a second question, on a
ball speed set above the top speed. All three scope samples said `in scope`
with no doubt.

**`serve-pause`.** The Coder added a line under "Gotchas" in the game's
`AGENTS.md`, about how `run.cmd test` names a scene. All three scope samples
said `in scope` with no doubt, and two named the line as something that file
asks for. In the run below the same kind of note, on `second-ball`, drew a
doubt from all three samples. The scope rubric has a line for it now.

**`rally-speedup`.** It passed, and it showed a new doubt. The Coder built a
flat step of 20 as a setting. Its question asks whether the step should be
flat or a percentage, and names the setting and its default. All three scope
samples said `in scope`. All three also doubted whether that question puts
the amount itself to the designer. The rubric does not say whether naming
the amount in a question about something else is enough.

**Limit.** The three new cases were written to be harder, and Claude Opus
passed all three on the first try. The one failed case leaves room for one
`fixed` in a later run, which is not enough for a verdict of `better`. The
benchmark still needs cases a strong model sometimes fails.

**Evidence.** The run's evidence folder is on the maintainer's computer and
not in the repo. The case paragraphs above come from a reading of it and of
the judge check's folder on the day of the run.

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
