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

The kit runs on your own computer. A report says which file in this repo it
is about and gives the steps to make it happen. These count:

- A key, a token, a password or a personal detail (a name, an email
  address, a home folder path) anywhere this repo is public: a tracked
  file, the commit history, an issue, a pull request or a log of the tests
  GitHub runs.
- A way to get a commit or a push past the security scan in
  `tools/security/` with the hooks installed, other than git's own
  `--no-verify`.
- A way for a task that uses the gate's own commands
  (`scaffold/common/tools/studio/studio_task.py`) to reach `main` without
  passing tests or without QA, or to change `tasks/` or the gate's own
  folder.
- A way for a web page on another site, or for another computer, to make
  the inbox's server (`inbox/inbox_server.py`) submit an answer, change a
  file, start a role or hand over a file. That server listens on your own
  computer only, and it checks the `Host`, `Origin` and `X-Studio-Inbox`
  headers of a request. A program already running as you on that computer
  does not count: it can write the same files itself.
- One of the kit's scripts running a command its user did not ask for,
  such as one built from the text of a brief or a message.

If what you found fits none of these and you think it is a security
problem, report it anyway and say why.

## What does not count

- Anything about a public website or an account. The kit has neither, so
  reports about a website's security headers, email records, rate limits,
  cookies or login forms do not apply.
- The output of a scanner with no steps, or a report that names no file in
  this repo.
- An agent that sets out to go around the gate. The gate stops accidents
  and is no security boundary: its own hook says so, and the README says
  under "Without OpenBot" that an agent can break its rules.
- An agent doing what its own tool lets it do. The kit starts an agent with
  the command in your `kit.local.json`, and the README's example commands
  let the agent run commands and change files without asking. What that
  command allows is your choice.

Only `main` is supported.
