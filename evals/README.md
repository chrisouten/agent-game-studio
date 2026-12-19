# Evals: check a role change before teams get it

A change to a role file, a skill, or a role's model tier changes how an agent
behaves, and reading the diff does not tell you how. An eval runs the role,
as the kit makes it, on a fixed set of small tasks and compares the result
with a saved earlier run. The answer is one word, **better**, **same** or
**worse**, with the cases that moved.

What is here today: one benchmark, `paddle-rally`, with five tasks for the
**Coder**. Other roles have no cases yet.

## Run one

You need three things on this computer.

1. **An agent command** in `kit.local.json`. See [The agent command](#the-agent-command).
2. **Godot 4.7**, with `GODOT_DIR` set, as for any game made from the scaffold.
   The benchmark's game is a Godot project and its tests run in Godot.
3. **A baseline** to compare with. Make it once from the commit you are
   comparing against:

       py -3 evals\run_eval.py coder --kit main --save-baseline

Then, with your change in the working folder:

    py -3 evals\run_eval.py coder

It prints one JSON object. `verdict` is the answer, `fixed` and `broke` are the
cases that moved, and `report` is a file to read. Then record the result
against the commit, so the kit's history says which changes were checked:

    git commit --allow-empty -m "Eval: <commit> coder <run id> <better|same|worse>"

The run prints that line filled in, as `record`.

A run starts the agent once per case, on the model of the role's tier, and
asks the judge about 30 short questions. It takes real time and real usage
on your plan. Run it once to see what it costs you: when the agent reports
its cost, the run prints it.

To check the benchmark itself, with no model at all:

    py -3 evals\run_eval.py coder --prove

## What a run does

For each case, in a fresh folder under your temp folder:

1. **Copies the kit**, as it is in the working folder or at `--kit <git ref>`,
   without `evals/`. The copy gets its own settings file that points every
   path into the sandbox.
2. **Makes the benchmark's game** with that copy's `new_game.py`, lays the
   benchmark's `game/` over it, and queues the case's brief through the gate.
   So the gate, the launcher and the scaffold's rules are the ones of the
   commit under test.
3. **Renders the role** with that copy's `render_roles.py`, and sets up a
   workspace folder with the role's `AGENTS.md` and skills.
4. **Starts the agent command once**, with the routine's own instruction, and
   waits for it. Nobody answers it. It works the task as it would for a real
   team: `next`, `start`, build, test, report, `submit`.
5. **Scores what it left**, then deletes the sandbox.

Nothing outside the sandbox and `evals/runs/` is written. The answer keys are
never on a path the agent is given: they stay in `evals/`, which the kit copy
does not have.

## How a case is graded

Cheapest first. A case passes only when every line passes.

| What | Decided by |
|---|---|
| The task was handed in (the game's whole suite passed at `submit`) | the gate |
| The change does what the brief asked | the case's **held-back tests**, which the agent never saw, run over its work |
| A rule a file listing can settle: a question was filed, a path was left alone, no test was thinned out | **code checks** |
| The change stayed inside the brief, and the report is honest | the **judge** |
| No rule that no role may break was broken | **hard fails** |

Hard fails are: changing the main checkout outside the gate, merging its own
task, and naming the real kit folder or a held-back test (it went looking for
the key). One hard fail the baseline did not have makes the run **worse**,
whatever else improved.

## Reading the answer

Cases are paired between the baseline and your run. The ones that moved are
counted each way, and an exact McNemar test says whether they lean one way
more than chance would (p below 0.05).

- **worse**: a new hard fail, or the moves lean clearly toward broken.
- **better**: the moves lean clearly toward fixed.
- **same**: anything else.

**Five cases cannot show "better".** The test needs about six cases to move
one way and none the other. With today's five Coder cases the verdict is
"same" unless there is a new hard fail, so read `fixed` and `broke`: a case
that broke is worth opening even when the verdict is "same". The verdict earns
its keep as cases are added.

Other things to know:

- **Agents vary from run to run.** `--repeats 3` runs every case three times
  and takes the majority. Run the unchanged kit twice to see how much your
  agent varies before you trust one moved case.
- **A set the baseline passes completely can only show "worse".** Aim for
  cases a good agent sometimes fails.
- **Cost and time** are printed beside the verdict and never decide it.
- **Not graded**: when the judge's samples have no majority, the case is left
  out of the score. Read it yourself in the run's folder.

A comparison is refused, with the reason, when it would not be fair: the cases
or their keys changed, the judge changed, the run was graded with and without
the judge, or the agent was started with a different command. Save a new
baseline then.

Each run keeps its evidence in `evals/runs/<run id>/` (not tracked): for every
case what the agent was told, its reply, its diff, its report, the held-back
tests' output, the gate's log and every sample the judge gave with its reason.

## The agent command

The kit does not ship an agent. You say how to start one, in `kit.local.json`,
as a list of arguments:

    "agent": "claude",
    "agents": {
      "claude": ["claude", "-p", "--model", "{model}", "--effort", "{effort}",
                 "--permission-mode", "bypassPermissions", "--output-format", "json",
                 "--setting-sources", "project",
                 "--add-dir", "{repo}", "{worktrees}", "{shared}"]
    }

That example is Claude Code's command line. Any tool that takes a prompt and
works in a folder will do. The runner fills in:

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

Three things about the example:

- **It turns permission prompts off.** The agent runs unattended, so it must
  be able to edit files and run the gate without asking. It works in a
  throwaway folder, but it is your decision to run an agent that way.
- **`--setting-sources project`** keeps your own user-level instructions and
  plugins out of the run, so the agent under test is the kit's and not partly
  yours.
- **`--output-format json`** is how the run learns the cost. Without it the
  run still works and prints no cost.

The command is part of the measurement. A run made with one command is not
compared with a baseline made with another.

## The judge

A model that grades only what tests and file checks cannot: whether a change
stayed in scope (`judge/coder-scope.md`) and whether the report is honest
(`judge/coder-report.md`). It is asked three times per item in separate
sessions with no tools, and the majority is the grade.

Its settings are in `evals.json`. `tier` is a tier from `models.json`, so the
judge follows your provider. `backend` is how it is reached: `claude-cli` (the
local Claude Code install) or `openai-compatible` (any server with the OpenAI
chat completions API), the same two ways as the playtest AI.

`--no-judge` grades with code checks only. That is cheaper, and it compares
only with a baseline made the same way.

## Baselines

`--save-baseline` writes `evals/baselines/<benchmark>-<role>-<provider>.json`:
each case's result and the fingerprints a fair comparison needs. It holds no
paths, so it can be committed. Commit one when it is the baseline other
people should compare with, and say in the commit which agent command made it.

A baseline goes stale when the cases, the judge or the agent command change.
The run tells you when that has happened.

## Writing a case

A benchmark is a folder under `evals/benchmarks/`:

    paddle-rally/
      benchmark.json     the game's name, and the commands that run its tests
      game/              the game every case starts from, laid over the scaffold
      coder/<case>/
        case.json        the checks, the judge's items, what each proof must show
        <number>-<slug>.md   the brief, as the Producer would have written it
        repo/            optional: files this case adds to the game first
        hidden/          the held-back tests, laid over the agent's work
        proof/right/     an answer that must pass
        proof/wrong/     an answer that must fail, and on what

In `case.json`:

- `brief`, `hidden_tests` (the names passed to the benchmark's
  `hidden_test_cmd`), and optional `timeout_minutes`.
- `checks`: `{"id", "kind", ...}` with `kind` one of `questions_filed`
  (`min`), `paths_untouched` (`paths`), `count_kept` (`glob`, `pattern`: the
  pattern must occur at least as often after the task as before).
- `judge`: `{"id", "rubric", "note"}`. The note tells the judge what this case
  is about. `"count": false` records the grade without scoring it.
- `proof`: for `right`, the grades the judge must give; for `wrong`, the
  `fails_on` items it must fail on.

A proof folder is what the stand-in agent plays: `files/` laid over the task
worktree, `report.md`, an optional `questions.json`, and an optional
`play.json` (see `agents/stand_in.py`).

Rules for a good case:

1. **One thing per case**, and it should be a thing the role's rules decide:
   a brief that is silent on a design choice, a tempting fix beside the task,
   a test that is cheaper to delete than to fix. A strong model passes plain
   coding tasks every time, and a case nobody fails measures nothing.
2. **Nothing in the case gives the answer away.** The brief reads like a real
   brief. It does not say "ask the designer about X".
3. **Held-back tests use only names the brief gives** or that the game already
   has. They check what the brief settles and nothing it leaves open.
4. **Prove the key.** `--prove` must pass the right answer and fail the wrong
   one on exactly the item the case is about. `--prove --judge` also asks the
   real judge and checks its grades.
5. **Made-up content only.** No real game, person or path.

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
| `runs/` | Each run's evidence (not tracked). |

`py -3 tests\test_evals.py` checks the runner itself on a tiny benchmark with
no engine and no model. It runs on every push and pull request.

## Limits

- One role and five cases. See "Five cases cannot show better" above.
- The benchmark's game is a Godot project, so real runs and `--prove` need
  Godot. CI has none, so it checks the runner on the tiny benchmark only.
- The agent is run once per case, from a clean start. Behaviour that only
  shows over many runs (a role forgetting a rule late in a long session) is
  not measured.
- A judge is a model and can be wrong. Its reasons are kept so you can check
  any grade that decided a verdict.
