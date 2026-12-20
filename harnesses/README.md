# Harness notes

A harness is whatever runs the agents. The role files in `roles/` and the
skills in `skills/` name no harness. What a role needs to know about one
harness is here, and `render_roles.py` appends it to the role file after
the common block.

| Folder | Used when `harness` is |
|---|---|
| `openbot/` | `openbot` |
| `plain/` | anything else (`command`, `none`) |

In each folder, `roles/_common.md` goes to every per-game role and
`roles/<role>.md` to that one role, studio roles included.

To add a harness, add its name to `HARNESSES` in `kit_config.py` and, if
its agents need to be told anything `plain/` does not say, a folder here
with the same name.
