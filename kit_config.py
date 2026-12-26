#!/usr/bin/env python3
"""This computer's settings for the kit.

They live in kit.local.json beside this file. That file is gitignored: it holds
paths and choices that belong to one machine, so they never reach the repo.
Copy kit.local.example.json to kit.local.json and edit it. Every key is
optional; a missing file means every default.

    projects_dir   where game repos are created and looked for
                   (default: the folder that holds the kit)
    harness        what runs the agents: "openbot", "command" or "none"
                   (default: "openbot"; see README, "Harnesses")
    shared_dir     scratch and handoff folders, one per game, and the studio's
                   list of games and shared quota, outside any repo
                   (default: ~/OpenBot/Shared for the openbot harness,
                   otherwise <projects_dir>/_studio-shared)
    provider       which column of models.json the roles' model tiers come from
                   (default: models.json's default_provider)
    models         tier -> model id, overriding models.json for this machine,
                   e.g. {"standard": "some-cheaper-model"}
    schedule       how often the timed runs happen: a name under "schedules"
                   in routines.json. "active" is every hour, "quiet" every
                   four. One name for every game, or an object of game slug
                   to name, with "default" for the rest, e.g.
                   {"default": "active", "my-game": "quiet"}. It takes effect
                   when the team's files are made again (README, "What it
                   costs"). A game whose slug is "default" gets the default.
                   (default: "active")
    paid_image_limit   the paid images tools/art/gen_image.py makes in 24
                   hours before the designer must approve more (default: 25)

A relative projects_dir or shared_dir starts at the folder the settings file
is in, whatever folder a command is started from: "../shared" is a folder
next to the kit. (A path with a drive letter and no slash, "D:games", is the
one exception. Windows reads it from that drive's current folder.)

For running roles on a command-line coding agent (tools/runner/run_role.py;
see README, "Without OpenBot"):

    agents         name -> the command line that starts one run of that agent.
                   A list of arguments, never one string, so nothing passes
                   through a shell. Or an object: {"command": [...], "models":
                   {tier: model id}, "timeout_minutes": n}, where "models" is
                   this agent's own ids for the tiers.
                   These are filled in, in any argument: {prompt} {prompt_file}
                   {model} {effort} {workspace} {repo} {worktrees} {shared}
                   {kit} {role} {agent_name} {game} {slug}. With neither
                   {prompt} nor {prompt_file} in the command, the prompt is
                   written to the agent's standard input.
    agent          which of "agents" every role runs on
                   (default: the only one, when there is only one)
    role_agents    role -> agent name, for roles that run on another one,
                   e.g. {"qa": "codex"}
    max_runs_per_day   the runs one role of one game may have made in the
                   last 24 hours before a new one is refused. One number for
                   every role, or an object of role to
                   number, with "default" for the rest, e.g.
                   {"default": 0, "coder": 40}. 0 is no cap. Past it a timed
                   or woken run is refused, and a woken one is kept for the
                   role's next run. A run by hand with --message always
                   starts. A role name routines.json does not have is
                   refused. (default: 0)

The file is kit.local.json unless the STUDIO_KIT_CONFIG environment variable
names another one (the tests do this, so they never read yours). The
variable's older name, STUDIOKIT_CONFIG, is read when the new one is not set.

    py -3 kit_config.py        print the settings in effect
"""
import json
import os
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
LOCAL = Path(os.environ.get("STUDIO_KIT_CONFIG") or os.environ.get("STUDIOKIT_CONFIG") or KIT / "kit.local.json")
HARNESSES = ("openbot", "command", "none")
PAID_IMAGE_LIMIT = 25


def _path(value):
    """A folder from the settings file. A relative one is read from the folder
    the settings file is in, never from the folder a command was started in:
    the gate starts the runner from the home folder, and a path that moved
    with it would point each program at a different place."""
    given = Path(os.path.expandvars(os.path.expanduser(str(value))))
    return (given if given.is_absolute() else LOCAL.resolve().parent / given).resolve()


def load():
    """The settings in effect, with defaults filled in. Raises ValueError on a bad file."""
    raw = {}
    if LOCAL.exists():
        try:
            raw = json.loads(LOCAL.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            raise ValueError(f"{LOCAL} is not valid JSON: {e}")
        if not isinstance(raw, dict):
            raise ValueError(f"{LOCAL} must hold one JSON object.")
    harness = str(raw.get("harness") or "openbot").lower()
    if harness not in HARNESSES:
        raise ValueError(f'"harness" in {LOCAL.name} must be one of: {", ".join(HARNESSES)}.')
    projects = _path(raw.get("projects_dir") or KIT.parent)
    if raw.get("shared_dir"):
        shared = _path(raw["shared_dir"])
    elif harness == "openbot":
        shared = Path.home() / "OpenBot" / "Shared"
    else:
        shared = projects / "_studio-shared"
    models = raw.get("models") or {}
    if not isinstance(models, dict):
        raise ValueError(f'"models" in {LOCAL.name} must be an object of tier to model id.')
    agents = _agents(raw.get("agents") or {})
    agent = str(raw.get("agent") or (next(iter(agents)) if len(agents) == 1 else ""))
    role_agents = raw.get("role_agents") or {}
    if not isinstance(role_agents, dict):
        raise ValueError(f'"role_agents" in {LOCAL.name} must be an object of role to agent name.')
    for where, name in [("agent", agent)] + [(f'role_agents["{r}"]', str(n)) for r, n in role_agents.items()]:
        if name and name not in agents:
            raise ValueError(f'{where} in {LOCAL.name} names "{name}", which is not under "agents". '
                             + (f'It has: {", ".join(sorted(agents))}.' if agents else '"agents" is empty.'))
    schedule = raw.get("schedule") or "active"
    schedule = {"default": schedule} if isinstance(schedule, str) else schedule
    if not isinstance(schedule, dict) or not all(isinstance(v, str) and v for v in schedule.values()):
        raise ValueError(f'"schedule" in {LOCAL.name} must be the name of a schedule, such as "quiet", or an object '
                         'of game slug to name with "default" for the rest.')
    caps = raw.get("max_runs_per_day") or 0
    caps = caps if isinstance(caps, dict) else {"default": caps}
    if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in caps.values()):
        raise ValueError(f'"max_runs_per_day" in {LOCAL.name} must be a whole number, 0 for no cap, or an object of '
                         'role to such a number with "default" for the rest.')
    try:
        roles = set(json.loads((KIT / "routines.json").read_text(encoding="utf-8"))["roles"])
    except Exception:
        roles = set()  # routines.json has its own check, in render_roles.py
    unknown = sorted(str(k) for k in caps if roles and k != "default" and k not in roles)
    if unknown:
        raise ValueError(f'"max_runs_per_day" in {LOCAL.name} names {", ".join(unknown)}, and the roles are: '
                         f'{", ".join(sorted(roles))}.')
    limit = raw.get("paid_image_limit")
    limit = PAID_IMAGE_LIMIT if limit is None else limit
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise ValueError(f'"paid_image_limit" in {LOCAL.name} must be a whole number, 0 or more.')
    return {"projects_dir": projects, "harness": harness, "shared_dir": shared,
            "provider": str(raw.get("provider") or ""), "models": models,
            "agents": agents, "agent": agent,
            "role_agents": {str(r): str(n) for r, n in role_agents.items()},
            "schedule": {"default": "active", **{str(k): v for k, v in schedule.items()}},
            "max_runs_per_day": {"default": 0, **{str(k): v for k, v in caps.items()}},
            "paid_image_limit": limit}


def schedule_for(cfg, slug):
    """The name of the schedule a game's timed runs follow."""
    return cfg["schedule"].get(slug) or cfg["schedule"]["default"]


def run_cap(cfg, role):
    """The most runs a role makes in 24 hours, or 0 for no cap."""
    return cfg["max_runs_per_day"].get(role, cfg["max_runs_per_day"]["default"])


def _agents(raw):
    """name -> {"command": [...], "models": {...}, "timeout_minutes": n or None}, checked."""
    if not isinstance(raw, dict):
        raise ValueError(f'"agents" in {LOCAL.name} must be an object of name to command.')
    agents = {}
    for name, spec in raw.items():
        if str(name).startswith("_"):
            continue  # a note to the reader, like "_about"
        spec = {"command": spec} if isinstance(spec, list) else spec
        if not isinstance(spec, dict):
            raise ValueError(f'The agent "{name}" in {LOCAL.name} must be a list of arguments, or an object '
                             'with "command". One string is not accepted: nothing passes through a shell.')
        command = spec.get("command")
        if not isinstance(command, list) or not command or not all(isinstance(x, str) and x for x in command):
            raise ValueError(f'The agent "{name}" in {LOCAL.name} needs "command": a list of arguments, '
                             'the program first, e.g. ["claude", "-p", "{prompt}"].')
        models = spec.get("models") or {}
        if not isinstance(models, dict):
            raise ValueError(f'"models" of the agent "{name}" in {LOCAL.name} must be an object of tier to model id.')
        timeout = spec.get("timeout_minutes")
        if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0):
            raise ValueError(f'"timeout_minutes" of the agent "{name}" in {LOCAL.name} must be a number above 0.')
        agents[str(name)] = {"command": list(command), "models": {str(k): str(v) for k, v in models.items() if v},
                             "timeout_minutes": timeout}
    return agents


def resolve_models(cfg, provider=""):
    """(provider, {tier: model id}) from models.json, with this machine's overrides on top."""
    spec = json.loads((KIT / "models.json").read_text(encoding="utf-8"))
    provider = provider or cfg["provider"] or spec.get("default_provider", "")
    if provider not in spec.get("providers", {}):
        raise ValueError(f'models.json has no provider "{provider}". It has: '
                         + ", ".join(sorted(spec.get("providers", {}))) + ".")
    tiers = dict(spec["providers"][provider])
    tiers.update({k: v for k, v in cfg["models"].items() if v})
    return provider, tiers


if __name__ == "__main__":
    try:
        c = load()
        provider, tiers = resolve_models(c)
    except ValueError as e:
        print(json.dumps({"ok": False, "message": str(e)}, indent=2))
        sys.exit(1)
    print(json.dumps({"ok": True, "local_file": str(LOCAL) if LOCAL.exists() else None,
                      "projects_dir": str(c["projects_dir"]), "harness": c["harness"],
                      "shared_dir": str(c["shared_dir"]), "provider": provider, "models": tiers,
                      "agent": c["agent"] or None, "agents": {k: v["command"] for k, v in c["agents"].items()},
                      "role_agents": c["role_agents"], "schedule": c["schedule"],
                      "max_runs_per_day": c["max_runs_per_day"], "paid_image_limit": c["paid_image_limit"]}, indent=2))
