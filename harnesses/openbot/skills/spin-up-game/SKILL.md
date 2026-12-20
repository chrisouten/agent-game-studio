---
name: spin-up-game
description: The Game Manager's step-by-step procedure for creating a new game's repo and its team of agents from Agent Game Studio. Use when the designer hands over a pitch and asks to start a game, set up a team, or spin up a project. Also covers pausing and retiring a team.
---

# Spin up a game

Do this only in a chat the designer started (channel creation needs that),
and only from a pitch they gave you. Work through the steps in order. After
each step say in one line what was made. If a step fails, stop and report;
do not improvise.

`KIT` is the kit's folder named in your `AGENTS.md`. Read `KIT\README.md`
first if you have not this session.

## 1. Confirm the basics

From the pitch: the game's **name** and **slug** (lowercase words joined by
hyphens). Confirm both with the designer. Check the list of games for a clash
on either:

    py -3 "KIT\tools\records\studio_records.py" games check --slug <slug> --name "<Name>"

If it prints `"free": false`, tell the designer which game has the name or
slug, and agree another. Check the pitch states the decision shape
(turn-based, real-time, or real-time with slow decisions); if not, ask.

Also the **engine template** the game is built on. `py -3 "KIT\engines.py"`
lists the ones the kit has, with what each needs installed. If the pitch does
not name one, ask the designer; do not pick for them.

## 2. Create the repo

Save the pitch text to a file in your workspace, then:

    py -3 "KIT\new_game.py" <slug> --name "<Name>" --engine <engine> --description "<one line from the pitch>" --pitch "<pitch file>"

It prints JSON: `repo`, `worktrees`, `shared_folder`, `head_commit`, `engine`
and `check`. `check` is the result of running the new repo's own tests. If it
is not `tests passed`, stop and report it: its text says what is missing, and
setting up an engine on this computer is the designer's job (README,
"Setting up").

## 3. The GitHub remote (needs the designer's yes)

Ask: "Create a private GitHub repo `<RepoDir>` and push?" Only on a yes:

    gh repo create <RepoDir> --private --source "<repo>" --remote origin

then push the first commit. The push updates no local branch, so it needs no
special handling: `git -C "<repo>" push -u origin main`.

If `gh` is not signed in, say so and carry on; the gate works without a
remote and pushes once one exists.

## 4. Render the team's files

    py -3 "KIT\render_roles.py" --name "<Name>" --slug <slug> --repo "<repo>" --out "<shared_folder>\team"

This writes one `AGENTS.md` per role and `team.json`. It reads the game's
engine from the repo and adds that engine's notes to each role. Read `team.json`: it
lists each role's agent name, model, effort, skills (with the folder to
install each from), workspace files and routines. OpenBot's own settings
are under a key named `openbot`: on each role, `computerUse` (and
`channel_lead` on the role that leads the channel), and on each routine,
`runIn`, `limitPolicy` and `missedPolicy`.

Check that `team.json` says `"harness": "openbot"` and that every role has
an `openbot` key. If not, the file is for another harness or was written by
an older kit: run the command again with `--harness openbot` added, and use
the new file. Never guess a setting that is not there.

If the file said another harness, `harness` in `KIT\kit.local.json` is not
`openbot`. Read `harness` in the game's `tools\studio\studio.config.json`
as well: a game made while the kit said another harness has that one there,
and its task gate will not wake these agents. Tell the designer what both
files say. Both settings are theirs to change.

The model is already the right id for the studio's provider; use it as
given. If the command stops because a tier has no model, tell the designer:
that is theirs to fill in (`KIT\models.json`). If the kit has a `games\<slug>` folder, the
game's own additions are already in it.

## 5. Section and agents

1. Create the sidebar section, named as the game.
2. For each role in `team.json`, in order, create the agent: name
   `agent_name`, the role's `description`, `model` and `effort`, and this
   initial message: `Read AGENTS.md in your workspace folder and reply with
   your role and the path of your game's repo. Do nothing else.`
3. Copy that role's rendered `AGENTS.md` into the new agent's workspace folder
   (the creation result gives the path), replacing any file there.
4. Assign the agent to the game's section.
5. If the role's `openbot` says `"computerUse": false`, turn Computer Use off
   for the agent
   if your tools allow restricting it. Only the designer can turn it on.
6. Copy each of the role's `workspace_files` (`from`) into the agent's
   workspace folder at the path `to`.

Check each agent's reply names the right role and repo. If one does not, its
`AGENTS.md` was not in place when it started: send it the same message again.

## 6. Skills

For each role, install the skills `team.json` lists, each from its folder in
`skill_paths` (the skill `install-kit-skills-on-agents`, or create the skill
from the `SKILL.md` text).

## 7. Routines

For each role with `"active": true`, create its routines from `team.json`:
the `name`, `instruction` and `schedule`, on that agent, with the `runIn`,
`limitPolicy` and `missedPolicy` that the routine's `openbot` gives. A routine
with no `openbot` key means the file is not a current OpenBot one: go back to
step 4 and render again. If the new file still has none, stop and tell the
designer.

A schedule of kind `linked` means "run when that other role's routine
finishes": connect the routines if your tools can. If they cannot, use the
routine's `fallback_schedule` instead, and say which you used.

Roles with `"active": false` (Playtester, Art and Audio) get no routines now.

Do not test-run the Coder's routine yet: the queue is empty until the
Producer writes the first briefs.

## 8. Channel

Create one channel named as the slug, with the six agents as members and, as
lead, the role whose `openbot` says `"channel_lead": true` (the Producer).
Set its instructions to: `This channel is for <Name> only.
The Producer leads. Design questions go to the designer as question files,
never in this channel.`

## 9. The list of games

Add the game to the list of games, with the id of each of the six agents
you created:

    py -3 "KIT\tools\records\studio_records.py" games add --slug <slug> --name "<Name>" --repo "<repo>" --worktrees "<worktrees>" --set "section=<section>" --set "channel=<channel>" --set agents.design-partner=<agent id> --set agents.producer=<agent id> --set agents.coder=<agent id> --set agents.qa=<agent id> --set agents.playtester=<agent id> --set agents.art-audio=<agent id>

It records the game as `active`, with today's date. If it refuses, report
what it printed.

## 10. Hand back to the designer

List what you made, then what is theirs to do in the app:

- Turn Computer Use on for each new agent whose `openbot` says
  `"computerUse": true` (only
  the designer can), and off for the others, if you could not.
- Switch off the email and calendar connectors for the new agents.
- Confirm each agent's model.
- Open the game's Design Partner to start design work, or tell the Producer
  to write the first briefs from the pitch (core rules, tests, the playtest
  harness with a bot).

# Pause or retire a team

Only when the designer asks.

1. Drop an empty file at `<repo>\tasks\STOP`. The Coder finishes its current
   task and starts no other.
2. Delete the team's routines.
3. Archive the channel.
4. Set the game's status to `paused` or `retired`:
   `py -3 "KIT\tools\records\studio_records.py" games set <slug> --status paused`.
5. Tell the designer which agents to remove in the app; you cannot delete agents.

To resume: delete the `STOP` file, render the team's files again (step 4),
recreate the routines from the new `team.json` (step 7), restore the channel,
set the game's status back to `active` the same way.
