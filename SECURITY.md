# Security

## How to report

Use the "Report a vulnerability" button under this repo's Security tab. The
report is private. If you cannot use the button, open an issue that names
the file and the line and nothing else from it.

If you found a key, a token, a password or a personal detail, do not paste
it, in a private report or anywhere else. Name the file, the line and the
commit.

This project pays no bounty and gives no reward. No response time is
promised.

## What counts

The kit is a set of Python scripts you run on your own computer. A report
is one of these, with the steps to make it happen and the file in this repo
it is about:

- A key, a token, a password or a personal detail (a name, an email
  address, a home folder path) in a tracked file or in the commit history.
- A way to get a commit or a push past the security scan in
  `tools/security/`.
- A way for a task to get past the task gate in
  `scaffold/common/tools/studio/studio_task.py`: to reach `main` without
  passing tests or without QA, or to change `tasks/` or the gate's own
  folder.
- One of the kit's scripts running a command its user did not ask for,
  such as one built from the text of a brief or a message.

## What does not count

- Anything about a website, a server or an account. The kit has none, so
  reports about HTTP headers, email records, rate limits, cookies or login
  forms do not apply.
- The output of a scanner with no steps, or a report that names no file in
  this repo.
- An agent doing what its own tool lets it do. The kit starts an agent with
  the command in your `kit.local.json`, and the README's example commands
  let the agent run commands and change files without asking. The README
  says so under "Without OpenBot". What that command allows is your choice.

Only `main` is supported.
