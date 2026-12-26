---
name: Bug report
about: Something in the kit does not do what its docs say
labels: bug
---

<!--
This repo is public. Before you post, take these out of anything you paste:
keys and tokens, real names, email addresses, user names, and home folder
paths. Write C:\Users\you or /home/you for your home folder.

Found a key or personal information in the repo itself? Do not quote it.
Name the file and the line, and nothing else from it.
-->

## What happened

## What you expected

## How to make it happen

The commands you ran, in order, from which folder.

## Output

The JSON the command printed, or the `!! FAIL` lines of a test. For a run
on the kit's runner, the lines of `runner.log` for that run.

## Your setup

- Operating system:
- Python (`py -3 --version` or `python3 --version`):
- Kit commit (`git rev-parse --short HEAD`):
- Harness (`"harness"` in `kit.local.json`): openbot / command / none
- Engine template of the game: godot / python
- Agent CLI and model provider, if a role's run is part of it:

## Do the dry runs pass?

`py -3 tests\test_gate.py` and the other files in `tests/`. If one fails
on a clean clone, that is the bug to report.
