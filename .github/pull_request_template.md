<!--
This repo is public, and so is this pull request. No keys and tokens, real
names, email addresses, user names, home folder paths or names of private
games, here or in the diff. Put the issue's number after "Closes #", or
take that line out.
-->

Closes #

## What this changes

## How it was checked

- [ ] Every dry run in `tests/` passes, on:
- [ ] The security scan ran on every commit and on the push. Nothing was skipped with `--no-verify`.
- [ ] What it changes in a program's behaviour has a check, and the check fails when the change is broken on purpose.

## What agents are told

One of these, with how you know:

- It changes no role file, skill, harness note, model tier or runner prompt.
- It changes one, and the eval run is in `evals/HISTORY.md`.
- It changes one of those files, and every file a team is given is still byte for byte what `main` gives it. Compared by:

## Review

Who reviewed it without having written it, what they found, and what was done about each point. If you wrote it yourself, the maintainer's review is that review.

## Not done or not checked

What nobody ran for real: an agent, an engine, a timer, another operating system.
