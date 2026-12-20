## Building a team

Nothing on this harness creates agents or schedules for you, and no skill
walks you through a spin-up. These are the commands.

Check the list of games for a clash, and list the engine templates the kit
has (step 1):

    py -3 "{{KIT}}\tools\records\studio_records.py" games check --slug <slug> --name "<Name>"
    py -3 "{{KIT}}\engines.py"

If the first prints `"free": false`, tell the designer which game has the
name or slug, and agree another. If the pitch names no engine template, ask
the designer. Do not pick for them.

Make the repo (step 2). Save the pitch to a file in your workspace first:

    py -3 "{{KIT}}\new_game.py" <slug> --name "<Name>" --engine <engine> --description "<one line from the pitch>" --pitch "<pitch file>"

It prints `repo`, `worktrees`, `shared_folder` and `check`, the result of the
new repo's own tests. If `check` is not `tests passed`, stop and report it.

The GitHub remote (step 3), only on the designer's yes:

    gh repo create <RepoDir> --private --source "<repo>" --remote origin
    git -C "<repo>" push -u origin main

If `gh` is not signed in, say so and carry on. The gate works without a
remote.

Steps 4 and 5 are one command, for a team of command-line agents:

    py -3 "{{KIT}}\tools\runner\setup_team.py" --name "<Name>" --slug <slug> --repo "<repo>"

It renders the team's files into the team folder,
`{{SHARED_ROOT}}\<slug>\team`, and gives each role a workspace with its
rules and skills. It sets the harness, and on `command` the command that
wakes a role, in the game's `tools\studio\studio.config.json`. When that changed the file,
it commits the file on the game's main branch. It writes `timers.cmd` and
`remove-timers.cmd` into the team folder when the team has schedules. If it
refuses, stop and report what it printed.

Add the game to the list (step 6):

    py -3 "{{KIT}}\tools\records\studio_records.py" games add --slug <slug> --name "<Name>" --repo "<repo>" --worktrees "<worktrees>"

Left for the designer (step 7): pass on what `setup_team.py` printed under
`timers` and `next`, as printed. Look under `gate` as well. If it has a
`commit` and that does not start with `committed`, pass it on too, and say
that the gate refuses every merge until that file is committed. With no
`commit` there, this run did not change the file. A commit that an earlier
run said was not made is still owed: running the script again does not
make it. Running `timers.cmd` is always theirs. It starts each role's
scheduled runs. Do not run it yourself.

To pause or retire a team, the scheduled runs stop when `remove-timers.cmd`
in the team folder is run. Ask the designer to run it, or run it if they
tell you to. On the harness `command` the gate still wakes a role when work
is handed to it. The `STOP` file holds the Coder. To stop every wake, the
designer sets `"wake": false` in the game's `studio.config.json` and
commits it.
