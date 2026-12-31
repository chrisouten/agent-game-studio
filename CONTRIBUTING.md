# Contributing

The rules for changing the kit are in [`AGENTS.md`](AGENTS.md), for people
and for agents. Read it before your first change. This page is how to get
set up and what to expect from a pull request.

## Get set up

You need Python 3.11 or newer and git, with a name and an email set for
your user (`git config --global`): the dry runs make commits in temp
folders. The README's [Setting up](README.md#setting-up) covers the rest, and its
[macOS and Linux](README.md#macos-and-linux) section lists what differs
there. The commands on this page are written for Windows. On macOS and
Linux type `python3` for `py -3`.

This repo is public, and so is everything in a commit: the files, the
message and the author's email address. Before your first commit:

1. Give git a no-reply address for this clone. GitHub lists yours under
   Settings, Emails.

       git config user.email "<your no-reply address>"

2. Turn the security scan on. Git then runs it on each commit you make and
   on every push.

       py -3 tools/security/install_hooks.py

## Check your change

Run the dry runs. They start no engine, no agent and no model:

    py -3 tests/test_gate.py
    py -3 tests/test_ask_model.py

Those are two of them. `AGENTS.md` lists them all under "Before a change is
done", and they must all pass. GitHub runs the same tests on Windows, Linux
and macOS, with the scan. It runs them on Python 3.13, and on Windows and
Linux on Python 3.11 as well. On your first pull request from a fork, GitHub
may wait for a maintainer to start them.

`AGENTS.md` also says what these kinds of change need:

| If you change | Read in `AGENTS.md` |
|---|---|
| What the gate allows or refuses | "The gate's rules are code" |
| A role file, a skill or a harness note | "Role files and skills" |
| The README or another doc | "Writing docs" |
| Anything that could hold a key, a name or a path | "What counts" |

## Open a pull request

The pull request template asks what you checked and what you did not.

Every change is reviewed by someone who did not write it before it merges.
If you wrote the change yourself, the maintainer's review is that review.
If an agent wrote it, have a fresh agent review it first, as `AGENTS.md`
says under "Before a change is done", and put what it found in the pull
request.

## Issues

Use the templates: a bug report or a feature request.

An issue is as public as a commit, and the scan does not read it. What a
command prints often holds your home folder path and your game's name.
Take those out before you paste, along with keys, names and user names.

If you find a key or personal information in this repo, do not quote it
anywhere. If the repo's Security tab has a "Report a vulnerability" button,
use it: that report is private. If it has none, open an issue that names
the file and the line and nothing else from it.
[`SECURITY.md`](SECURITY.md) says what counts as a security report here.
