---
name: install-kit-skills-on-agents
description: Installs a skill from the Agent Game Studio kit on one or more OpenBot agents through
  the skill library, and brings an agent's existing skill back in line with the
  kit when OpenBot shows it as modified. Use when asked to add, reinstall, or
  sync a kit skill on an agent.
---

## Procedure

1. **Locate the kit skill.** Each skill is one folder with a `SKILL.md`. Most are in the kit's `skills` directory. The ones only OpenBot can use are in `harnesses\openbot\skills`. A team's `team.json` gives every skill's folder under `skill_paths`. Read `SKILL.md` to confirm the name and that the text is the version to install. Do not edit it.

2. **Check the target agent's current state in OpenBot.** Look at the agent's installed skills and their status.
   - If the skill is not installed, go to step 3.
   - If it shows as "modified", go to step 4.
   - If it shows as current, no action is needed. Go to step 6.

3. **Add the skill to the OpenBot skill library, then install it.**
   - Add the skill from the kit folder as a new library entry, using its `SKILL.md` text.
   - Install that library entry on the agent.
   - Do this even for a brand-new skill, so the library and the agent's files share one record.

4. **Fix a "modified" skill by adding a new version, not by copying files.**
   - Add the kit's `SKILL.md` text to the library entry for that skill as a new version.
   - Install the new version on the agent.
   - Do not copy files into the agent's folder by hand. A hand copy leaves OpenBot showing "modified" even when the text is identical, because its records don't match the files.
   - Adding a new version does not change the files, which is the goal when they already match the kit.

5. **Repeat for each agent and skill in the request.** Process each agent separately, and keep track of which skills were installed, which were reinstalled, and which were already current.

6. **Check the result.**
   - Confirm each agent's skill shows as current (not "modified") in OpenBot.
   - Confirm the agent's skill files match the kit text exactly.
   - Confirm any scripts the skill calls exist in the kit's tools folder.

## Pitfalls

- **Do not copy skill files into agent folders by hand.** OpenBot's records then disagree with the files, and the skill shows as modified even when the text is correct.
- **Adding a skill to the library also installs it on the agent-manager agent** (the one doing the work). Mention this in the report, because that agent then has the skill as well.
- **Expect the new version to change behaviour when the kit text differs from the old one.** Read the kit text before installing and report any behavioural change, such as added run-ending or timeout rules.
- **Staging copies may remain in the workspace** after adding to the library. Mention them in the report so the user knows they exist.
- **Git line-ending warnings** (Unix to Windows conversion) during commits of kit files are harmless if the diff is only the intended lines. Check the diff before reporting that the change is clean.
- **Check model and effort settings against the kit.** Before reporting, compare each agent's model and effort with the kit's `routines.json`. If they differ, report it and leave them unchanged unless the user asks; the user may have set them on purpose.
- **Do not change the kit's role files for other teams** when fixing one agent. A studio-wide agent's rules file is separate from per-game files.

## How the user wants the result

Report a table with one row per agent and skill:
- agent,
- skill,
- version before and after,
- status now.

Then list side effects (for example, the agent-manager now has the skill, and staging copies exist), and any setting mismatches found but not changed. Do not claim a skill is current unless OpenBot shows it as current and the files match the kit.
