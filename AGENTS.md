# Working on this repo

This file is for anyone changing the kit itself, person or agent. A game made
from the kit has its own `AGENTS.md`, which comes from `scaffold/`.

This repo is public. Anything committed here can be read by anyone, for ever.

## The rule: scan before every commit and every push

No key and no personal information goes into this repo. A security scan
checks that, and nothing is committed or pushed without it.

1. **Turn the scan on once per clone**, before your first commit:

       py -3 tools/security/install_hooks.py

   After that git runs it before every commit and every push, in every
   worktree of the clone. Check it is on with `--check`. Run the installer
   again after `tools/security/scan.py` changes.

   Git does not run the commit hook for a merge or a cherry-pick. The push
   hook scans those commits before they leave this computer. To check one
   sooner, run `py -3 tools/security/scan.py --history "origin/main..HEAD"`.

2. **Never skip it.** Do not use `git commit --no-verify`, `git push
   --no-verify`, `-n`, `core.hooksPath` tricks or anything else that gets
   around the hooks. If the scan cannot run, fix that first, because a scan
   that did not run counts as failed.

3. **When it stops you, take the value out.** Do not reword a key or an
   address so the pattern no longer matches. If a real key was ever written
   to a file, treat it as leaked: revoke it and make a new one.

4. **A false alarm goes in `.security-scan-allow`**, as one `<rule> <path
   glob>` line with a comment that says why. That file is in the repo, so
   every exception is reviewed. Never add a line for a real value.

5. **If you are an agent, stop and tell your user** when the scan finds
   something you did not put there, or when you are not sure a finding is a
   false alarm. Do not decide alone that personal information is fine to
   publish.

## What counts

- **Keys:** API keys, tokens, passwords, private key files, `.env` files.
  The kit reads API keys from environment variables. The one token it
  reads from a file is OpenBot's own, which OpenBot writes outside the
  repo.
- **Personal information:** names of real people, email addresses, user
  names, home folder paths such as `C:\Users\<name>`, phone numbers,
  addresses, private project names.
- **Commit details:** the author email of a commit is public too. Use a
  no-reply address (`git config user.email`). GitHub gives you one under
  Settings, Emails.
- **Machine settings:** paths and choices for one computer live in
  `kit.local.json`, which is gitignored.
- **Issues, pull requests and comments:** their text is as public as a
  commit, and the scan does not read it. Before you post, take out keys,
  names, user names, home folder paths and the names of private games.
  What a command prints often holds them: the gate, the runner and
  several of the tests print full folder paths, and each line of `runner.log`
  names a game.

In examples and tests use made-up values that cannot be mistaken for real
ones: `someone@example.com`, `C:\Users\you`, and keys put together at run
time the way `tests/test_security_scan.py` does.

## Writing docs

`README.md`, this file, `CONTRIBUTING.md`, `SECURITY.md`, `quickstart/`
and the files under `scaffold/common/docs/` are written for people. Edit
them against the `no-ai-slop` skill before you commit:
https://github.com/petergyang/no-ai-slop

- Say the thing in plain words, and stop when it is said.
- Put a fact, a number or an example where a general claim would go.
- Make a person or a named program the subject of the sentence.
- Cut the line that announces a point and the line that repeats it.
- Leave out the stock vocabulary the skill lists.
- Fix what is unclear and leave the rest. The writer's voice stays.
- Check each sentence against the code. If a doc says a test checks
  something, read the test.

## Role files and skills

The files in `roles/`, `skills/`, `harnesses/*/roles/`,
`harnesses/*/skills/` and `scaffold/engines/*/roles/` are instructions to
agents. Rewording one changes what an agent does, so do not restyle them in
a docs pass. When you do mean to change what an agent does:

- Write short plain sentences, one instruction in each, in the order the
  agent does things.
- Give the reason for a rule when it is not obvious. `roles/coder.md`
  does: "Do not code in your main chat: a long chat loses the rules when
  it compacts."

Do not add the name of any one harness, or a tool only it has, to `roles/`,
`skills/` or `routines.json`: that text goes in `harnesses/`.
A skill that only one harness can use goes in `harnesses/<harness>/skills/`
and may name that harness. One thing is meant to stay: in `routines.json`,
a setting or a skill that only one harness has goes under a key with that
harness's name, such as `"openbot"`.

Write role files and skills the Windows way: `py -3`, `run.cmd`, paths
with backslashes. `render_roles.py` changes that text for macOS and Linux
(`posix_text`). It takes every backslash for a
path separator, so use one for nothing else. No test can check that for you.
`tests/test_engines.py` renders each harness for macOS and Linux and fails if
a backslash, or a Windows word on its list, is left after the change.

Run an eval before a change to a role file or a skill goes out to teams,
and the same for a role's model tier or the prompt in
`tools/runner/run_role.py`:

    py -3 evals\run_eval.py coder
    py -3 evals\run_eval.py qa
    py -3 evals\run_eval.py producer

Run the role your change touches. A change to what every role reads, such as
`roles/_common.md`, needs all three.

Each needs Godot 4.7 and an agent command in `kit.local.json`, and it uses
your model plan. With `--bench orchard-luck` the first two run on a plain
Python game instead, which needs no Godot. `evals/README.md` says how to read the answer. Add the run
to `evals/HISTORY.md` in the same pull request.

The Coder, QA and the Producer have cases, and the other roles have none. A run shows
whether the role it ran moved and nothing about another role, so say in the
pull request which roles no case covers.

A change that leaves what an agent is told the same as on `main` needs no
run. That means all three: the files a team is given, each role's model
and the runner's prompt. To compare the files:

- Render the team with `main`, move that render aside, then render with
  your change from the same folder into the same `--out` folder. The
  role files hold the kit's path and `team.json` holds the `--out` path.
- Do that for each engine, harness and platform (`--platform`) your change
  reaches. A note for one harness or one engine shows only in a render for
  it.
- A render for Windows writes no skill files: a team there gets each skill
  as it is in the repo. So a skill file that differs from `main` is a
  change to what an agent is told.

Say in the pull request how you compared them.

## The gate's rules are code

A rule that must never be skipped is code in
`scaffold/common/tools/studio/studio_task.py`, because an agent can forget
an instruction. The README lists what the gate enforces under "The task
gate".

A change that loosens one of those rules needs two things in its pull
request: the reason, with the case the rule got wrong, and a check in
`tests/test_gate.py` that the new line holds. Moving a rule out of the gate
and into a role file's text loosens it.

## Before a change is done

Run the dry runs:

    py -3 tests\test_gate.py
    py -3 tests\test_engines.py
    py -3 tests\test_ask_model.py
    py -3 tests\test_runner.py
    py -3 tests\test_security_scan.py
    py -3 tests\test_evals.py
    py -3 tests\test_records.py
    py -3 tests\test_upgrade.py

The same tests and the same scan run on GitHub for every push and pull
request. Besides Python they need git, with a name and an email address
set for your user (`git config --global`), because they make commits in
temp folders. They need no Godot, no harness, no model and no network.
Some checks in `test_runner.py` run the inbox page's own script with Node.
A computer with no Node skips them and says so. GitHub's machines run them.

A change to what a program does comes with a check in the suite that
covers it. Break the change on purpose once and see that check fail.

After the dry runs pass, have the change reviewed by someone who did not
write it, before it merges. If you are an agent, that is a fresh agent that
has not seen your reasoning. Give it the diff, the issue and this file. Do
not give it your account of why the change is right. Fix what it finds, or
say in the pull request why you did not. Say there too what nobody ran
for real: an agent, an engine, a timer, another operating system.
