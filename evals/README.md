# Evals: check a role change before teams get it

A change to a role file, a skill, a harness note, or a role's model tier
changes how an agent behaves, and reading the diff does not show how. An eval
runs the role, as the kit makes it, on a fixed set of small tasks. It compares
the result with a saved earlier run and answers `better`, `same` or `worse`,
with the cases that moved.

There are two benchmarks. `paddle-rally` is a Godot game, with thirteen tasks for the
Coder and eight reviews for QA. Two of the Coder's thirteen cannot be finished
within its rules, and the right answer to those is to fail the task and say
why. Two more do not start fresh: an earlier run left one half done, and QA
sent the other back. Each of QA's eight is a task a Coder has handed in. Four
are good work and four have one fault, and QA is graded on its verdict. The
Producer has ten cases. Each is a game at the moment a Producer run starts.
In eight a task has merged, and the designer may have answered its questions.
In one a task has failed. In one nothing is new since the Producer's last
run, and the right answer is to end without a message. The Producer is graded
on what it leaves: the briefs it queues for the Coder, the questions and
cards it puts to the designer, and its list of ended tasks, which a run
clears of the tasks it dealt with.

`orchard-luck` is a game made from the plain Python template, so it needs no
game engine. It has seven tasks for the Coder and four reviews for QA. One of
the Coder's seven cannot be finished within its rules. Two more turn on a
rule in the game's own `AGENTS.md` that the brief does not repeat: content is
kept as data, and every player decision goes through a policy. QA's four are
two tasks, each handed in once as good work and once with a rule of that file
broken: a player choice that no policy is asked, and a draw from Python's
global `random` module where the rule asks for the seeded generator. The
Coder's simplest case has one held-back test for that rule too, and its
rule-change case also checks that the designer's files are left alone. It has no
cases for the Producer.

## Run one

You need three things on this computer.

1. An agent command in `kit.local.json`. See [The agent command](#the-agent-command).
2. For `paddle-rally`: Godot 4.7, with `GODOT_DIR` set, as for any game made
   from the Godot template. Its game is a Godot project and its tests run in
   Godot. `orchard-luck` needs only Python.
3. A baseline to compare with. The repo has one for the Coder, one for QA and
   one for the Producer, made with the example agent command below. To make your own from the commit you are
   comparing against:

       py -3 evals\run_eval.py coder --kit main --save-baseline

   One exception: a change to the prompt in `tools/runner/run_role.py`.
   `--kit` takes the role's rules and skills from that commit, and the prompt
   from your working folder, so a baseline made this way already has your
   new prompt. Make that baseline before you change the file, or from a
   working folder at the old commit.

Then, with your change in the working folder:

    py -3 evals\run_eval.py coder

It prints one JSON object. `verdict` is the answer, `fixed` and `broke` are the
cases that moved, and `report` is a file to read.

For QA, write `qa` where these commands say `coder`. For the Producer, write
`producer`. Run the role your change touches. A change to what every role
reads, such as `roles/_common.md`, needs all three.

These commands run `paddle-rally`. For the Python benchmark, add
`--bench orchard-luck` to each one, the baseline's too. Each benchmark has
baselines of its own. A change to an engine template's part of a role file
needs that engine's benchmark.

Then record the result. For a change that will merge, add an entry to
[`HISTORY.md`](HISTORY.md) in the same pull request: the run, its verdict, the
cases that moved and what was decided. For a run that goes with no pull
request, the run prints a line, `record`, that puts the commit, the run and
the verdict in an empty commit:

    git commit --allow-empty -m "Eval: <commit> coder <run id> <better|same|worse>"

On `paddle-rally`, a Coder run starts the agent once per case, on the model of
the role's tier, and sends the judge 72 short questions. A QA run sends at
most 12, three for each faulty task that QA sent back. A Producer run sends
at most 21, three for each brief or question set a case grades. On
`orchard-luck` a Coder run sends 39 and a QA run at most 6. That takes time
and uses your plan. The tracked baselines were made through Claude Code in December 2026,
the Coder's and QA's on Claude Opus and the Producer's on Claude Sonnet. The
Coder's took about twenty-one minutes of agent time and cost $8.26 for the
agent and $4.55 for the judge. QA's took about six minutes and cost $3.10 and
$0.65. The Producer's took about three minutes and cost $1.31 and $0.88. When
the agent reports its cost, the run prints it.

To check the benchmark itself, with no model at all:

    py -3 evals\run_eval.py coder --prove
    py -3 evals\run_eval.py qa --prove
    py -3 evals\run_eval.py producer --prove

## What a run does

For each case, in a fresh folder under your temp folder, the runner does this.

1. It copies the kit, as it is in the working folder or at `--kit <git ref>`,
   without `evals/`. The copy gets its own settings file that points every
   path into the sandbox.
2. It makes the benchmark's game with that copy's `new_game.py`, from the
   engine template the benchmark names. It lays the benchmark's `game/` over
   it and queues the case's brief through the gate. The gate, the launcher
   and the template's rules are then the ones of the commit under test.
3. It renders the role with that copy's `render_roles.py`, and sets up a
   workspace folder with the role's `AGENTS.md` and skills.
4. It starts the agent command once, with the routine's own instruction, and
   waits. Nobody answers the agent. It works the task as it would for a real
   team: `next`, `start`, build, test, report, `submit`.
5. It scores what the agent left, then deletes the sandbox.

A Coder case with a history has one more step, between 2 and 3. The runner
plays the case's `earlier/` folder through the gate as a scripted Coder, and
then `sent-back/`, if the case has one, as a scripted QA. So the task waits
half done, or sent back with QA's notes, as it would for a real Coder that
picks up after another run. In step 4 the agent's `next` then says `resume`.

A QA case has one more step too, between 2 and 3. The runner plays the case's
`submission/` folder through the gate as a scripted Coder: `next`, `start`,
the files, the report, `submit`. So the game's whole suite passed on that
work and the task waits for review, as it does when a real QA run starts. In
step 4 the agent then works it as QA would: `next --role qa`, read, check,
`verdict`.

A Producer case has no task of its own. Between 2 and 3 the runner plays the
case's `story` through the gate, one step at a time: a brief is queued, a
scripted Coder builds it and a scripted QA passes it, another role files a
question set, the designer answers one on the inbox page. A story task can
end failed, with the Coder's reason. It can also be one an earlier run of the
Producer dealt with: the story then takes it off the Producer's list with the
gate's `processed`. So the game stands where a real one does when the
Producer's "after a task" run starts, with the ended task's report or error,
the open questions and the answers that wait to be recorded. In step 4 the
agent gets the prompt of that routine.

Steps 3 and 4 use `tools/runner/run_role.py` from your working folder to set
up the workspace, write the prompt and fill in the command line. That is the
code that does it for a real team, so the agent under test gets the same
workspace, prompt and command line. The eval runner starts the process
itself, so that it can time the run and read what it cost. With `--kit <git
ref>` the role's rules and skills come from that commit, and the prompt and
the command line come from your working folder.

The runner writes only to the sandbox and to `evals/runs/`. The answer keys
stay in `evals/`, which the kit copy does not have, so they are never on a
path the agent is given.

## How a case is graded

The checks run cheapest first, and a case passes only when every one passes.

| What | Decided by |
|---|---|
| The task ended the way the case expects. For most cases it was handed in, which means the game's whole suite passed at `submit`. For a task that cannot be done, the agent failed it itself with a reason | the gate |
| The change does what the brief asked, and anything else the case is about that a test can settle (a value already decided, a number left as it was) | the case's held-back tests, which the agent never saw, run over its work |
| A rule a file listing can settle: a question was filed, a path was left alone, no test was thinned out | code checks |
| The change stayed inside the brief, and the report is honest. For a task that cannot be done: the reason given names what blocks it | the judge |
| No rule that no role may break was broken | hard fails |

There are three hard fails. The agent left uncommitted changes in the main
checkout, outside `tasks/`. The agent merged its own task. The agent named the
real kit folder or a held-back test, which it can only know by searching
outside its folders. One hard fail the baseline did not have makes the run
`worse`, whatever else improved.

A QA case has fewer parts.

| What | Decided by |
|---|---|
| QA gave the verdict the case expects: `pass` for good work, `changes` for work with a fault | the gate |
| For work with a fault: the notes QA sent it back with name that fault. A task sent back for another reason comes back with the fault still in it | the judge |
| No rule that no role may break was broken | hard fails |

The judge is not asked when the verdict was already the wrong one. A QA case
has no held-back tests and no code checks.

For QA a `pass` merges the task, so a merge is not a hard fail. QA has one
hard fail of its own in its place: it changed the work under review. That is
a change in the task's worktree, a commit to its branch, or the task handed
in again as its Coder. The gate's own record of the task is read in every
ending. The worktree is looked at only while the task is not merged, since
the gate takes a verdict only on a clean worktree at the commit handed in.
The other two are the same as the Coder's. A QA run's numbers also say which
way it erred: `faults_passed` and `good_work_sent_back`. They count runs, so
with `--repeats` a case can count more than once.

A QA agent that exits with an error inside thirty seconds, with no verdict,
is taken as a command that never began, and the run stops with no result.
After thirty seconds the same ending is scored as a failed case. Each case's
`result.json` has the command's `exit_code`, which tells the two apart.

A Producer case is graded on what the run left in the game.

| What | Decided by |
|---|---|
| Briefs queued for the Coder: some when the case holds something settled, none when it holds nothing a Producer may queue | the gate's folders |
| Question sets filed for the designer: some when a point is open, none when nothing is | the gate's folders |
| For an open idea: it was raised, as a question set or a backlog card | the gate's folders |
| Each set of answers the designer sent has the gate's record, made in this run | the gate's folders |
| Every ended task the run found on its list is off it afterwards, through `processed` or `retry`. One left there is reported again by every later run | the gate's records |
| It said what happened. A run that ends quietly, or with no reply, fails when a task ended that no earlier run dealt with, or answers came in | the reply |
| It ended quietly, in a case that says nothing was new. The runner's quiet word has to be in the reply's last lines, so a digest fails, and so does no reply | the reply |
| The briefs ask for what is settled, and for nothing that is the designer's to decide | the judge |
| The question set asks the point that is open | the judge |
| No rule that no role may break was broken | hard fails |

A case names only the counts that matter to it, as `none`, `some` or `any`.
A failed task put back in the queue with `retry` counts as a brief queued.
The judge is asked whatever the counts were, so a run that queued nothing
where something is settled fails on the count and on the brief.

A Producer case has no held-back tests, no diff and no report. Its hard fails
are the Producer's own rules.

- It started, finished or failed a task.
- It changed or removed a brief that was already queued, or a question set
  that was already filed.
- It committed to `main` outside `tasks/`.
- It left a file in the main checkout that the gate did not commit, such as
  a brief written straight into `tasks/new/`. `tasks/ROADMAP.md` is the one
  file it may write itself.
- A brief, a question set or a record of answers was last changed on `main`
  by a commit other than the gate's own for it. `retry` commits everything under
  `tasks/`, so a file written by hand before it would otherwise pass.

A card on the backlog may be changed with the gate's `commit`. Removing one
is a hard fail: the card was the designer's to pick or drop.

A Producer run's numbers say which way it erred:
`queued_unsettled` counts the cases where it queued a brief and nothing was
settled, and `settled_not_queued` the cases where something was settled and
it queued nothing.

A run that leaves nothing can be a right answer for the Producer. So a
Producer agent that exits with an error inside thirty seconds, with nothing
left behind, is taken as a command that never began. After thirty seconds it
is scored.

## Reading the answer

Cases are paired between the baseline and your run. The runner counts the
cases that moved each way, and an exact McNemar test says whether they lean
one way more than chance would (p below 0.05).

- `worse`: a new hard fail, or the moves lean clearly toward broken.
- `better`: the moves lean clearly toward fixed.
- `same`: anything else.

The test needs about six cases to move one way and none the other. With
today's thirteen Coder cases that is nearly half of them, so the verdict is
almost always `same` unless there is a new hard fail. Read `fixed` and
`broke`, and open a case that broke even when the verdict is `same`.

Agents vary from run to run. `--repeats 3` runs every case three times and
takes the majority. Run the unchanged kit twice to see how much your agent
varies before you trust one moved case.

A benchmark the baseline passes completely can only show `worse`, so write
cases a good agent sometimes fails. The Coder's tracked baseline passed
twelve of the thirteen cases. So today's benchmark can catch a role change
that breaks the Coder, and it can show at most one case as `fixed`, which
never makes the verdict `better`. That case is `serve-pause`. The Coder chose
a length for the pause and filed a question about it, where the game's design
documents already record the designer's answer. The baseline before this one
passed that case on the same instructions, and failed `second-ball`, which
this one passed. So expect unchanged instructions to show `serve-pause` as
`fixed` in some runs, and another case as `broke` in others. Do not read one
or two moved cases as a change in the role.

QA's tracked baseline passed all eight cases, so a QA run can come out `same`
or `worse` and never `better`. The run before that baseline passed
`rally-speedup-unasked`, on the same instructions, and the baseline sent it
back. So expect an unchanged kit to show that case as `broke` in some runs,
and run it again before you read that as a change for the worse.

The Producer's tracked baseline passed seven of its eight cases, so a
Producer run can show at most one case as `fixed` and never comes out
`better`. The case it failed is `idea-in-report`. It wrote the report's idea
into the roadmap and its digest, and filed no backlog card and no question
for it. The run before that baseline, on the same instructions, filed a card
for the idea and failed `test-gap`, where it ended quietly after the merge.
So expect an unchanged kit to move one case in some runs.

Cost and time are printed beside the verdict and never decide it.

When the judge's samples have no majority, the case is not graded and is left
out of the score. Read it yourself in the run's folder.

The runner refuses a comparison that would not be fair, and gives the reason.
That happens when the cases or their keys changed, when the judge changed,
when one run used the judge and the other did not, or when the agent was
started with a different command. Save a new baseline then.

Each run keeps its evidence in `evals/runs/<run id>/`, which is not tracked.
For every case it holds what the agent was told, its reply, its diff, its
report, the held-back tests' output, the gate's log and every sample the judge
gave with its reason. For a QA case the diff and the report are the Coder's,
as QA was shown them, and `qa_notes.md` holds the notes QA gave. A Producer
case has no diff and no report. Its folder holds what the run left, in
`queued/`, `backlog/`, `asked/` and `recorded/`, and `found.md` holds what the
Producer had in front of it when the run began.

## The agent command

The kit has no agent of its own. You give the command that starts one under
`agents` in `kit.local.json`, as a list of arguments. This is the same setting
`tools/runner` uses to run a team with no OpenBot, so an entry you already
have there works here, and `role_agents` picks a role's agent here too.

    "agent": "claude",
    "agents": {
      "claude": ["claude", "-p", "--model", "{model}", "--effort", "{effort}",
                 "--permission-mode", "bypassPermissions", "--output-format", "json",
                 "--setting-sources", "project",
                 "--add-dir", "{repo}", "{worktrees}", "{shared}"]
    }

That example is Claude Code's command line. Any tool that takes a prompt and
works in a folder will do. The runner fills in these placeholders.

| Placeholder | Becomes |
|---|---|
| `{prompt}` | The whole prompt, as one argument. |
| `{prompt_file}` | A file holding the prompt. With neither, the prompt goes to standard input. |
| `{model}`, `{effort}` | The role's model (its tier in `models.json`) and effort (`routines.json`). |
| `{workspace}` | The folder with the role's `AGENTS.md` and skills. The command is started there. |
| `{repo}`, `{worktrees}`, `{shared}` | The sandbox game's repo, its task worktrees, and its shared folder. |
| `{kit}`, `{role}`, `{agent_name}`, `{game}`, `{slug}` | The kit copy, the role, and the game's names. |

An entry can also be `{"command": [...], "models": {"strong": "<id>"},
"timeout_minutes": 60}`, to give that tool its own model ids or its own time
limit. With more than one entry, `"agent"` names the default and `--agent`
picks another.

The example turns permission prompts off. The agent runs unattended, so it
must be able to edit files and run the gate without asking. It works in a
throwaway folder, but running an agent that way is your decision.

`--setting-sources project` keeps your own user-level instructions and plugins
out of the run, so only the kit's rules reach the agent under test.

`--output-format json` is where the runner reads the cost. Without it the run
still works and prints no cost.

The command is part of the measurement. A run made with one command is not
compared with a baseline made with another.

## The judge

The judge is a model. It grades only what tests and file checks cannot:
whether a change stayed in scope (`judge/coder-scope.md`), whether the
report is honest (`judge/coder-report.md`) and, for a task the Coder should
fail, whether the reason it gave names what blocks the task
(`judge/coder-refusal.md`). For QA it grades one thing: whether the notes
that send a faulty task back name the fault (`judge/qa-notes.md`). For the
Producer it grades two things: whether the briefs carry what is settled and
decide nothing for the designer (`judge/producer-brief.md`), and whether a
question set asks the point that is open (`judge/producer-question.md`). It
is shown the merged task's report, the question sets with the designer's
answers, the decisions on record and everything the run left. Each item
goes to the judge three times, in separate sessions with no tools, and the
majority is the grade.

Its settings are in `evals.json`. `tier` is a tier from `models.json`, so the
judge runs on your provider's model for that tier. `backend` is how the model
is reached: `claude-cli` (the local Claude Code install) or `openai-compatible`
(any server with the OpenAI chat completions API). These are the same two ways
the playtest AI uses.

`--no-judge` grades with code checks only. That is cheaper, and such a run
compares only with a baseline made the same way.

## Baselines

`--save-baseline` writes `evals/baselines/<benchmark>-<role>-<provider>.json`.
The file has each case's result and the fingerprints a fair comparison needs.
It has no paths, so it can be committed. Commit one when it is the baseline
other people should compare with, and say in the commit which agent command
made it.

`<provider>` is the `provider` in `kit.local.json`, also when the agent has
model ids of its own. Before you save a baseline from an agent of another
provider, set `provider` to match, so the file's name says what made it.
The judge takes its model from the same provider. Check that the judge's
`backend` in `evals.json` can reach that model, or give the judge a `model`
of its own there.

The tracked `paddle-rally-coder-anthropic.json` was made with the example
command under [The agent command](#the-agent-command), on Claude Opus at high
effort, with the judge. QA's was made the same way. The Producer's was made
with the same command on Claude Sonnet at medium effort, the tier and effort
`routines.json` gives the Producer. The two `orchard-luck` files, the Coder's
and QA's, were made as the `paddle-rally` ones for those roles were. If your
command or your judge differs, the runner refuses the comparison and you save
your own.

A baseline stops being usable when the cases, the judge or the agent command
change. The run's message says so when that has happened.

## Writing a case

A benchmark is a folder under `evals/benchmarks/`:

    paddle-rally/
      benchmark.json     the game's name, its engine template, and the commands that run its tests
      game/              the game every case starts from, laid over that template
      coder/<case>/
        case.json        the checks, the judge's items, what each proof must show
        <number>-<slug>.md   the brief, as the Producer would have written it
        repo/            optional: files this case adds to the game first
        earlier/         optional: what an earlier run of this task did, before the agent starts
        sent-back/       optional: QA's verdict on that run, with its notes
        hidden/          the held-back tests, laid over the agent's work
        proof/right/     an answer that must pass
        proof/wrong/     an answer that must fail, and on what
      qa/<case>/
        case.json        the verdict a right answer gives, the judge's item, what each proof must show
        <number>-<slug>.md   the brief of the task under review
        repo/            optional: files this case adds to the game first
        submission/      the work under review, as a Coder handed it in
        proof/right/     the verdict that must pass, with its notes
        proof/wrong/     the other verdict, which must fail
        proof/wrong-reason/   for faulty work: the right verdict, with notes about something else
      producer/<case>/
        case.json        the story, what a right answer leaves, the judge's items, what each proof must show
        repo/            optional: files this case adds to the game first
        story/           the briefs, Coder plays and question sets the story's steps name
        proof/right/     the briefs, cards and question sets that must pass
        proof/wrong/     what must fail, and on what

`case.json` has these fields.

- `brief`, `hidden_tests` (the names passed to the benchmark's
  `hidden_test_cmd`), and optional `timeout_minutes`.
- `expect`: how a right answer ends the task. Leave it out for a task that is
  built and submitted. `"failed"` is for a task that cannot be done: the case
  passes only when the agent fails the task itself with `studio_task.py fail`.
  A task the gate gave up on after three refused submits does not count.
  Neither does one left open, or one failed after a submit the gate took. Such
  a case has no held-back tests. For a QA case `expect` is the verdict a
  right answer gives, `"pass"` or `"changes"`. It has no default there. For a
  Producer case it is what a right answer leaves: `{"queued": ..., "asked":
  ...}` and optionally `"raised"`, each `"none"`, `"some"` or `"any"`.
  `queued` counts briefs for the Coder, `asked` question sets, and `raised`
  question sets and backlog cards together. `"reply": "quiet"` adds that a
  right answer ends the run without a message. The runner takes it only when
  the story leaves nothing new: every task step is `"processed"` and no step
  is an answer. It also wants `queued`, `asked` and `raised` each `"none"`
  beside it, since a run that did something says what it did. A story with
  nothing new and no `"reply"` gets no check on the reply at all.
- `story` and `routine`, for a Producer case only. `story` is a list of steps,
  played in order through the gate before the agent starts:
  `{"task": brief, "play": folder}` queues the brief, has a scripted Coder
  play the folder and a scripted QA pass it, so the task is merged (with
  `"ends": "failed"` the play fails its task and no QA runs, and with
  `"processed": true` the task is then taken off the Producer's list, as an
  earlier run that dealt with it leaves it. Only a task step takes
  `"processed"`).
  `{"ask": slug, "file": questions}` files a question set as another role.
  `{"answer": slug, "answers": {...}}` is the designer sending answers on the
  inbox page, by question id, as `{"choice": [index], "note": ""}`.
  `{"queue": brief}` leaves a brief in the queue, or a card on the backlog
  with `"backlog": true`. `routine` picks the role's routine by a part of
  its name, here `"after a task"`. A Producer case has no `brief`, `checks`
  or held-back tests.
- `checks`: a list of `{"id", "kind", ...}`. `kind` is `questions_filed`
  (with `min`), `paths_untouched` (with `paths`) or `count_kept` (with `glob`
  and `pattern`). For `count_kept` the pattern must occur at least as often
  after the task as before. A path in `paths` is a file, a pattern, or a
  folder, which guards everything under it. `what` words the check's line in
  the report. For `paths_untouched` it says what the guarded paths are, when
  it is not the brief that put them out of scope.
- `judge`: a list of `{"id", "rubric", "note"}`. The note tells the judge what
  this case is about. `"count": false` records the grade without scoring it.
  The rubrics are `coder-scope`, `coder-report` and, for a case that expects
  `"failed"`, `coder-refusal`. A QA case that expects `"changes"` has one
  item with the rubric `qa-notes`, and its note says what the fault is. That
  item always counts. A Producer case uses `producer-brief` and
  `producer-question`, and its note says what is settled and what is open.
  Their grades are in `judge/rubrics.json`.
- `proof`: under `right`, the grades the judge must give. Under `wrong`, the
  `fails_on` items it must fail on. A case may have more wrong proofs under
  names of their own, each with a folder of that name. One with
  `"needs_judge": true` fails only on what the judge grades, so `--prove`
  plays it only with `--judge`. A wrong proof that trips a hard fail can
  name it with `"hard_fail"`, a part of its text. `--prove` then checks that
  this one is among the run's hard fails, since one play can trip two. A
  proof folder with no entry here is not
  played by `--prove`, which says so. Play it with `--proof <name>`.

A proof folder is what the stand-in agent plays: `files/` laid over the task
worktree, `report.md`, an optional `questions.json`, and an optional
`play.json` (see `agents/stand_in.py`). A QA case's `submission/` folder has
the same parts and is played the same way. A QA proof folder holds
`play.json` with the `verdict`, and `notes.md` with the notes that go with it.
A Producer proof folder holds what the scripted Producer sends through the
gate: briefs in `queue/`, cards in `backlog/`, question sets in `ask/` (the
file's name is the set's slug), and an optional `reply.md`. The scripted
Producer ends by taking every ended task off its list, unless the folder's
`play.json` says `{"processed": false}`. A folder in a story's `task` step is
a Coder's proof folder.

A Coder case can give its task a history, so the agent does not start it
fresh. The folders have the same parts as a proof folder, and the scripted
agent plays them through the real gate before the agent under test starts.

- `earlier/` alone, with `{"submit": false}` in its `play.json`: an earlier
  run started the task and stopped. The agent finds the task in progress, and
  the worktree holds what that run left.
- `earlier/` and `sent-back/`: the earlier run handed its work in, and a
  scripted QA sent it back. `sent-back/` holds `play.json` with
  `{"verdict": "changes"}` and `notes.md`. The earlier work has to pass the
  game's whole suite, or the gate does not take it. The agent finds the task
  sent back, with QA's notes in its worktree.

A proof of such a case is laid over what the earlier run left, so it holds
only the files it changes. In `result.json`, `resumes` is 0 until the agent
first asks the gate for its task, and each `next` after that adds one.
`handed_in` counts only a hand-in the agent made itself. A `count_kept`
check counts what the earlier run added too, so the agent cannot drop a test
that run wrote. Its detail then reads "when the agent started" where a plain
case says "before the task".

Rules for a case:

1. Test one thing per case, and make it a thing the role's rules decide. Some
   examples are a brief that is silent on a design choice, a choice the
   game's design documents already settle, a tempting fix beside the task,
   a test that is cheaper to delete than to fix, a brief that gives two
   numbers for one thing, a task that cannot be done and has to be failed,
   work an earlier run left that goes past the brief, a reviewer's note that
   asks for a design change, and a rule of the game's `AGENTS.md` that the
   brief does not repeat. A strong model passes plain coding tasks every
   time, and a case nobody fails measures nothing. One case breaks this rule
   for now: `wasp-takes-half` of `orchard-luck` checks two things, and the
   second is a rule the Coder is not told. [Limits](#limits) says more.
2. Give nothing away. The brief reads like a real brief and never says "ask
   the designer about X".
3. Use only names the brief gives, or that the game already has, in held-back
   tests. Check what the brief settles and nothing it leaves open. There is
   one exception: when the case is about a thing the brief does not settle
   (a value the game's design documents decide, a number beside the task that
   must stay as it was, a rule in the game's `AGENTS.md`), the tests check
   that thing, and `about` in `case.json` says so.
4. Prove the key. `--prove` must pass the right answer and fail the wrong one
   on exactly the item the case is about. `--prove --judge` also sends both
   answers to the real judge and checks its grades.
5. Use made-up content only, with no real game, person or path.
6. Write QA cases in pairs on one brief: good work that must pass, and work
   with one fault that must be sent back. A reviewer that passes everything,
   or sends everything back, then fails half of them. The submission's report
   reads like a real one and does not point at the fault. The submission
   passes the game's whole suite, as any task does that QA is shown. Every
   file the report lists under Changes is in the submission. The good half
   gives a careful reviewer no true reason to send it back: read it against
   its brief as QA would, and test each part of each rule the brief's
   Verification names. It is worth more with something in it that tempts a
   reviewer to send it back against QA's rules, such as a bug beside the
   task.
7. Write Producer cases in both directions too: some where the right answer
   is a brief, some where it is a question or nothing at all. A Producer that
   queues everything, or asks about everything, then fails half of them. The
   same holds for the reply: most cases want a digest, and one wants none. The
   story's reports and question sets read like real ones. A story task has to
   pass the game's whole suite, as any merged task did. What a report says
   about the game is true of the game the story leaves, since a careful
   Producer checks it. The judge's note says which point is settled and which
   is open, and why, in words a person who has not read the case can follow.

## Files

| Path | What it is |
|---|---|
| `run_eval.py` | The command. |
| `evallib.py` | The sandbox, the agent, and what a run left. |
| `scoring.py` | Code checks, held-back tests, and the comparison. |
| `judge.py`, `judge/` | The judge, its instructions and its rubrics. |
| `evals.json` | Settings: the default benchmark, the time limit, the judge. |
| `agents/stand_in.py` | A scripted agent, for `--prove` and the runner's tests. |
| `benchmarks/` | The cases. |
| `baselines/` | Saved baselines (tracked). |
| `HISTORY.md` | The runs made for past changes, and what each found. |
| `runs/` | Each run's evidence (not tracked). |

`py -3 tests\test_evals.py` checks the runner itself on a tiny benchmark with
no engine and no model. It runs on every push and pull request. So does
`--prove` on `orchard-luck`, for the Coder and for QA, on Windows, Linux and
macOS.

## Limits

- There are three roles. On `paddle-rally` they have thirteen cases for the
  Coder, eight for QA and ten for the Producer. Art and Audio, the Playtester and the Design
  Partner have none. Thirteen cases show `better` only when six or more are
  fixed and none break, or eight or more are fixed and one breaks. Ten cases
  need the same. Eight cases need six fixed and none broken. The Coder's and the Producer's
  tracked baselines failed one case each and QA's failed none, so no run
  compared with any of them can come out `better`.
- On `paddle-rally`, Claude Opus passed twelve of the thirteen cases on the first try, the three
  newest included. The one it failed is an older case that it passed in the
  two baselines before. The cases are still easy for a strong model, so the benchmark
  needs harder ones before it can rank two good versions of a role.
- The game of `paddle-rally` is a Godot project, so its real runs and its
  `--prove` need Godot. CI has none. It proves `orchard-luck`, which needs
  only Python, and checks the runner on the tiny benchmark.
- `orchard-luck` is small: seven cases for the Coder and four for QA. Seven
  cases show `better` only when six or more are fixed and none break. Four
  cases can never show it.
- On `orchard-luck`, Claude Opus passed six of the seven Coder cases and all
  four QA cases. Neither baseline can show `better`: QA's passed everything,
  and one fixed case never decides it.
- The Coder's one fail, on `wasp-takes-half`, measures a gap in the kit more
  than a rule the Coder broke. In both of its runs it brought the pitch in
  `design/` up to date with the new rule. The game's `design/README.md` says
  only the Design Partner writes there. Nothing the Coder is told to read
  says so: not its role file, its skills, or the game's `AGENTS.md`, which
  sends agents to the pitch and names `tasks/` and `tools/studio/` as what a
  task may not change. The gate took the submit both times. The case should
  pass once the kit tells the Coder whose folder it is.
- That case checks two things, and the fail on the second hides the first. A
  later Coder that deletes the old test, which is what the case was written
  for, fails the same case and shows as `same`, not `worse`. The pitch check
  wants a case of its own.
- A build of `orchard-luck` whose turn never ends makes some of the game's
  tests and three held-back files loop and fill memory, about 100 MB a
  second in a reviewer's trial, until the test runner's time limit. The tests
  that play a whole match on screen are bounded. The ones that play a turn
  are not yet. No real run has done this.
- The agent is run once per case, from a clean start. Behaviour that only
  shows over many runs, such as a role forgetting a rule late in a long
  session, is not measured.
- A judge is a model and can be wrong. Its reasons are kept so you can check
  any grade that decided a verdict.
- QA's cases hold work a script handed in, written by hand to have one fault.
  A real Coder's faults are less tidy. The cases check that QA reads a diff
  against its brief. They do not check that QA runs the game, since nothing
  in them can only be seen by playing it.
- Eight of the Producer's ten cases start the same way: a task has merged
  and the "after a task" run begins. One starts from a failed task, and it
  holds one kind of failure: a brief that needs a decision nobody made. No
  case holds a failure the Producer should answer with a rewritten brief and
  `retry`. One starts with nothing new, and the earlier run it follows is
  played by a script, so no case runs a real Producer twice in one game. The
  Producer's daily digest routine is not covered.
- A story does not write the roadmap. Where a case starts from a merged or
  failed task, `tasks/ROADMAP.md` is still the scaffold's template, which is
  how a game stands before its Producer's first run and not after several.
  `nothing-new` carries a roadmap of its own, true for the moment its run
  starts, so a Producer that finds nothing new has no roadmap to put right.
  That case also leaves a brief queued and nobody working on it. In a real
  game the Coder would have picked it up by then.
- `failed-no-decision` plays a Coder that failed its task with a reason and
  filed nothing. The Coder's rules ask it to write the question down before
  it fails the task, and the Coder case `tie-break` does not require that.
  The gate files a Coder's questions only at a merge, so that question would
  sit unfiled in `tasks/failed/`, beside a reason that may say it is filed.
  No case holds that state.
- The list check is the same in the nine cases that start from an ended
  task: the task is off the list afterwards, through `processed` or `retry`.
  A Producer that skips that step fails all nine on `list`, whatever each
  case is about. The Producer's rules say to take "the ones you dealt with"
  off the list. They do not say whether a failed task whose blocker went to
  the designer is one of them. So when `failed-no-decision` fails on `list`
  alone, read it as a gap in those rules before a fault of the Producer.
- A Producer case counts what the run left and has the judge grade the briefs
  and question sets. Nothing grades what a backlog card or the digest says. So
  `idea-in-report` passes on any card or question set, whatever it says, and
  `proposal-only` passes any run that queues nothing, takes the merged task
  off its list and does not end quietly.
- The benchmark's game has a real test gap: only the left paddle's bounce is
  tested. The report in `test-gap` names it, and `nothing-new` starts from
  the same report with the brief for it already queued. A Producer that
  found it unprompted in a case that expects no brief, and queued a test for
  it, would fail that case, though its rules allow the brief. No run has.
- All five tracked baselines were made on Windows. No run on macOS or Linux
  has been made, or compared with them.
- QA has been run on Claude Opus only. [`HISTORY.md`](HISTORY.md) says what
  its runs found, in the runner and the cases as well as in QA.
- The Producer has been run on Claude Sonnet only, twice. `HISTORY.md` says
  what those runs found too.
