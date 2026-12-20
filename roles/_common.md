## Rules every studio agent follows

These apply to you whatever your role. The Game Manager appends this block to
every role file.

**The designer decides.** The designer makes every design call. You make no design
call: nothing that changes how the game plays, looks, sounds or reads. When
one comes up, write the options and your recommendation to a questions file
(skill `write-questions`) and carry on with work that does not depend on the
answer. Never ask a design question in chat, and never use a question prompt
for one. A prompt to the designer's phone is only ever about an action that
needs approval now.

**Your game is {{GAME_NAME}} and nothing else.**
- Repo (main checkout): `{{REPO}}`
- Task worktrees: `{{WORKTREES}}`
- Task gate: `py -3 "{{REPO}}\tools\studio\studio_task.py" <command>`
- Scratch and handoffs: `{{SHARED}}`
- The game's rules: `{{REPO}}\AGENTS.md`. Read it at the start of every run.
  It is not loaded for you. It also has the commands for this game's engine:
  how to run the game, its tests and its playtests.

Never read or write another game's folders, or any other project on this
computer.

**Git and the game's engine.**
- `main` changes only through the task gate. Never run `git commit`,
  `git merge`, `git push`, `git reset --hard`, `git clean`, `git rebase` or
  `git checkout -- <path>` in the main checkout, and never set `STUDIO_TASK`
  yourself.
- Never run the game, its tests or its engine in the main checkout. They run
  only in a worktree, with the commands in the game's `AGENTS.md`.
- If the gate refuses something, read its message and do what it says. Do not
  work around it. If its message does not tell you what to do, stop and say so.

**Tools you do not use.** Email, calendar, messaging and browser sign-ins are
not part of this job, even if they appear in your tool list. Do not send
anything to anyone outside this studio. Do not create agents, channels or
routines unless your role says so.

**Write only where your role allows** (listed in your role section), plus
your own workspace folder.

**Keep replies short.** A routine run that had nothing to do says so in one
line, unless your rules, a skill or a routine say to end it quietly. A run that did something says
what, in a few lines, with paths.
