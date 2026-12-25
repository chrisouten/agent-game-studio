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
  The kit reads keys from environment variables and nowhere else.
- **Personal information:** names of real people, email addresses, user
  names, home folder paths such as `C:\Users\<name>`, phone numbers,
  addresses, private project names.
- **Commit details:** the author email of a commit is public too. Use a
  no-reply address (`git config user.email`). GitHub gives you one under
  Settings, Emails.
- **Machine settings:** paths and choices for one computer live in
  `kit.local.json`, which is gitignored.

In examples and tests use made-up values that cannot be mistaken for real
ones: `someone@example.com`, `C:\Users\you`, and keys put together at run
time the way `tests/test_security_scan.py` does.

## Writing docs

`README.md`, this file, `quickstart/` and the files under
`scaffold/common/docs/` are written for people. Edit them against the
`no-ai-slop` skill before you commit:
https://github.com/petergyang/no-ai-slop

- Say the thing in plain words, and stop when it is said.
- Put a fact, a number or an example where a general claim would go.
- Make a person or a named program the subject of the sentence.
- Cut the line that announces a point and the line that repeats it.
- Leave out the stock vocabulary the skill lists.
- Fix what is unclear and leave the rest. The writer's voice stays.

The files in `roles/`, `skills/`, `harnesses/*/roles/` and
`harnesses/*/skills/` are instructions to agents. Rewording one changes
what an agent does, so do not restyle them in
a docs pass. Do not add the name of any one harness, or a tool only it has,
to `roles/`, `skills/` or `routines.json`: that text goes in `harnesses/`.
A skill that only one harness can use goes in `harnesses/<harness>/skills/`
and may name that harness. One thing is meant to stay: in `routines.json`,
a setting or a skill that only one harness has goes under a key with that
harness's name, such as `"openbot"`.

Write those files, and the ones in `scaffold/engines/*/roles/`, the Windows
way: `py -3`, `run.cmd`, paths with backslashes. `render_roles.py` changes
that text for macOS and Linux (`posix_text`). It takes every backslash for a
path separator, so use one for nothing else. No test can check that for you.
`tests/test_engines.py` renders each harness for macOS and Linux and fails if
a backslash, or a Windows word on its list, is left after the change.

## Before a change is done

Run the dry runs. They need no Godot, no harness and no network:

    py -3 tests\test_gate.py
    py -3 tests\test_engines.py
    py -3 tests\test_ask_model.py
    py -3 tests\test_runner.py
    py -3 tests\test_security_scan.py
    py -3 tests\test_evals.py
    py -3 tests\test_records.py
    py -3 tests\test_upgrade.py

The same tests and the same scan run on GitHub for every push and pull
request.

After the dry runs pass, have the change reviewed by someone who did not
write it, before it merges. If you are an agent, that is a fresh agent that
has not seen your reasoning. Give it the diff, the issue and this file. Do
not give it your account of why the change is right. Fix what it finds, or
say in the pull request why you did not.
