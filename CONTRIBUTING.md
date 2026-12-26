# Contributing

This page is the short version of how to change the kit. The full rules are
in [`AGENTS.md`](AGENTS.md), for people and for agents. Where the two
differ, `AGENTS.md` is right and this page has a mistake worth an issue.

## Before your first commit

This repo is public, and so is everything in a commit: the files, the
message and the author's email address.

1. Give git a no-reply address for this clone. GitHub lists yours under
   Settings, Emails.

       git config user.email "<your no-reply address>"

2. Turn the security scan on. Git then runs it before every commit and
   every push in this clone.

       py -3 tools\security\install_hooks.py

Never go around the scan with `--no-verify` or any other way. When it stops
a commit, take the value out of the file. `AGENTS.md` says what to do with a
false alarm.

## Nothing private in a tracked file

- No API keys, tokens or passwords. The kit reads keys from environment
  variables and nowhere else.
- No real names, email addresses, user names or home folder paths such as
  `C:\Users\<name>`.
- Paths and choices for one computer go in `kit.local.json`, which git
  ignores. `kit.local.example.json` shows every setting.
- In examples and tests use values nobody could take for real ones:
  `someone@example.com`, `C:\Users\you`.

## Run the dry runs

Every file in `tests/` is a dry run. They need no Godot, no harness, no
model and no network, and they must all pass before a change is done:

    py -3 tests\test_gate.py
    py -3 tests\test_ask_model.py

Those are two of them. `AGENTS.md` has the whole list under "Before a
change is done". On macOS and Linux the command is `python3
tests/test_gate.py`. GitHub runs the same tests on Windows, Linux and macOS
for every pull request, together with the scan.

A change to how something behaves comes with a check in the suite that
covers it. Break your change on purpose once and see the check fail. A
check that passes either way tests nothing.

## The gate's rules are code on purpose

An agent can forget an instruction. It cannot forget a rule the gate
enforces. So the rules that must never be skipped live in
`scaffold/common/tools/studio/studio_task.py`: one coding task at a time,
passing tests before review, QA before every merge, and no task changing
`tasks/` or the gate's own folder. The README lists them under "The task
gate".

A change that loosens one of those needs two things in the pull request:

- the reason, with the case the rule got wrong
- a test in `tests/test_gate.py` that shows the new line holds

Moving a rule out of the gate and into a role file's text is loosening it.

## Role files and skills

The files in `roles/`, `skills/`, `harnesses/*/roles/`,
`harnesses/*/skills/` and `scaffold/engines/*/roles/` are instructions to
agents. Rewording one changes what an agent does, so they follow rules of
their own.

- **Short plain sentences.** One instruction per sentence, in the order
  the agent does things.
- **Give the reason for a rule when it is not obvious.** An agent that
  knows why a rule is there applies it to the case nobody wrote down.
- **Say what to do.** "Stop and ask the designer" is clearer than a list
  of things not to do.
- **No harness names** in `roles/`, `skills/` or `routines.json`. Text for
  one harness goes under `harnesses/`.
- **Write commands the Windows way:** `py -3`, `run.cmd`, paths with
  backslashes. `render_roles.py` changes that text for macOS and Linux,
  and it takes every backslash for a path separator.
- **Do not restyle them in a docs pass.** Change the words only when you
  mean to change what the agent does.

Check a change to any of them with an eval before it goes out to teams:

    py -3 evals\run_eval.py coder

It uses your model plan, and only the Coder has cases so far.
[`evals/README.md`](evals/README.md) says how to run one and read the
answer. Add the run to [`evals/HISTORY.md`](evals/HISTORY.md) in the same
pull request, or say in the pull request why you ran none.

## Docs

`README.md`, `AGENTS.md`, this file, `quickstart/` and
`scaffold/common/docs/` are written for people. Say the thing in plain
words, put a number or an example where a general claim would go, and stop
when it is said. `AGENTS.md` has the list under "Writing docs".

Every sentence in a doc has to be true of the code. If a doc says a test
checks something, the test checks it.

## Review before merge

A change is reviewed by someone who did not write it before it merges. If
an agent wrote it, the reviewer is a fresh agent that has not seen the
writer's reasoning. Give the reviewer the diff, the issue and `AGENTS.md`.

In the pull request say what the review found and what you did about each
point. Say also what you did not check. A list of what was never run on a
real agent or a real engine is more use to the next person than a pull
request that reads as finished.

## Issues

Use the templates: a bug report or a feature request. Before you post,
take keys, names and home folder paths out of anything you paste.

If you find a key or personal information in this repo, do not quote it.
Open an issue that names the file and the line, and nothing else from it.
