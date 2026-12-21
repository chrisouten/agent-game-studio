# Harness notes

A harness is whatever runs the agents. What a role is told about one
harness goes here, and `render_roles.py` appends it to the role file after
the common block. The skills only one harness can use are here too.

Two things a role is told are here:

- **How a role ends a run with no message.** The role files and the skills
  say when to end a run quietly, and point at the section "Ending a run
  quietly". The routine instructions in `routines.json` say "the way your
  AGENTS.md says". Each folder's `roles/_common.md` has that section.
- **How the Game Manager builds a team.** `roles/game-manager.md` has the
  outline of a spin-up and points at the section "Building a team". Each
  folder's `roles/game-manager.md` has that section: OpenBot's tools and
  the skill `spin-up-game` in `openbot/`, and `setup_team.py` in `plain/`.
  No Game Manager has been run on the plain notes yet.

The list of games and the shared voice quota were kept in OpenBot's shared
tables. They are now two files in the shared folder, kept by
`tools/records/studio_records.py`, so a role on any harness can use them.
A studio that has games in the old tables moves over once:

1. Add each game with
   `py -3 tools\records\studio_records.py games add --slug <slug> --name "<Name>" --repo "<repo>"`.
   Step 9 of `openbot/skills/spin-up-game` has the whole command, with the worktrees,
   section, channel and agent ids. Add `--status paused` or `--status retired`
   for a game that is not active.
2. Render each team again and copy the new role files out to its agents.
   Until every game's Art and Audio agent has its new file, some book voice
   requests in the table and some in the file, and neither count is whole.
3. On the day you move, book what was already used that day by hand, with
   `quota book voice <used>`.

Nothing in the kit reads the old tables after that.

| Folder | Used when `harness` is |
|---|---|
| `openbot/` | `openbot` |
| `plain/` | anything else (`command`, `none`) |

In each folder, `roles/_common.md` goes to every per-game role and
`roles/<role>.md` to that one role, studio roles included.

`skills/` in a folder holds the skills only that harness can use, one
folder each with a `SKILL.md`. `openbot/skills/` has `spin-up-game` and
`install-kit-skills-on-agents`, which create agents, channels and routines
with OpenBot's tools. A role gets one when `routines.json` lists it under
that harness's name, as in `"openbot": {"skills": ["spin-up-game"]}`.
`render_roles.py` then puts it in the role's skills in `team.json`, for
that harness's teams only. The key is the harness's name, not the
folder's: a skill in `plain/skills/` would be listed under `command` and
again under `none`. A skill name is used once: not in two harness
folders, and not here and in the kit's `skills/`.

The two skills were in the kit's `skills/` before. A studio already on
OpenBot moves over once: render the studio roles again
(`py -3 render_roles.py --studio-only --out <a folder>`), copy the Game
Manager's new `AGENTS.md` out to it, and reinstall
`install-kit-skills-on-agents` from the folder the new `team.json` gives.
Until then its installed copy looks for every skill in `skills/`, and an
older `team.json` names folders that are gone. `spin-up-game` moved with
no change to its text.

## Adding a harness

A harness with a folder here gets that folder and nothing from `plain/`.
So a new folder needs its own `roles/_common.md` with the section "Ending
a run quietly", and its own `roles/game-manager.md` with the section
"Building a team". `render_roles.py` stops if a role points at one of
those sections and the folder does not have it.

The folder is the small part. The harness's name also has to be in
`HARNESSES` in `kit_config.py`, and the gate
(`scaffold/common/tools/studio/studio_task.py`) and the inbox
(`inbox/inbox_server.py`) each have to learn how to wake a role on it.
Both refuse a name they do not know.

Settings that only the new harness has go in `routines.json` under a key
with its name: on a role, on a routine, and under `defaults` as `agent` and
`routine` for the starting values. `render_roles.py` puts them in
`team.json` for that harness's teams and leaves them out for the others.
It only knows to do that for a name in `HARNESSES`.
