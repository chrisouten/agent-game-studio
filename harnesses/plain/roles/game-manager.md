## Building a team

Nothing on this harness creates agents or schedules for you, and no skill
walks you through a spin-up. These are the commands.

Check the list of games for a clash (step 1):

    py -3 "{{KIT}}\tools\records\studio_records.py" games check --slug <slug> --name "<Name>"

Make the repo (step 2). Save the pitch to a file in your workspace first:

    py -3 "{{KIT}}\new_game.py" <slug> --name "<Name>" --engine <engine> --pitch "<pitch file>"

It prints `repo`, `worktrees`, `shared_folder` and `check`, the result of the
new repo's own tests. If `check` is not `tests passed`, stop and report it.

The GitHub remote (step 3), only on the designer's yes:

    gh repo create <RepoDir> --private --source "<repo>" --remote origin
    git -C "<repo>" push -u origin main

Steps 4 and 5 are one command, for a team of command-line agents:

    py -3 "{{KIT}}\tools\runner\setup_team.py" --name "<Name>" --slug <slug> --repo "<repo>"

It renders the team's files, gives each role a workspace with its rules and
skills, points the game's task gate at the runner, and writes `timers.cmd`
and `remove-timers.cmd` into the team folder. If it refuses, stop and report
what it printed.

Add the game to the list (step 6):

    py -3 "{{KIT}}\tools\records\studio_records.py" games add --slug <slug> --name "<Name>" --repo "<repo>" --worktrees "<worktrees>"

Left for the designer (step 7): pass on what the script printed under
`timers` and `next`, as printed. Running `timers.cmd` is always theirs. It
starts each role's scheduled runs. Do not run it yourself.

To pause or retire a team, the scheduled runs stop when `remove-timers.cmd`
in the team folder is run. Ask the designer to run it, or run it if they
tell you to.
