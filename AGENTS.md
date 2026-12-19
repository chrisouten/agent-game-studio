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
   around the hooks. If the scan cannot run, fix that first. A scan that did
   not run is a failed scan.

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

## Before a change is done

Run the dry runs. They need no Godot, no harness and no network:

    py -3 tests\test_gate.py
    py -3 tests\test_engines.py
    py -3 tests\test_ask_model.py
    py -3 tests\test_security_scan.py

The same tests and the same scan run on GitHub for every push and pull
request.
