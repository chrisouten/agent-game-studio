#!/usr/bin/env python3
"""Fill in the role files for one game, ready to copy into each agent's workspace.

    py -3 render_roles.py --name "Game Name" --slug game-slug --repo <repo path> --out <folder>
                          [--studio] [--provider <name>] [--engine <name>] [--harness <name>]
                          [--platform windows|posix] [--schedule <name>]
    py -3 render_roles.py --studio-only --out <folder> [--provider <name>] [--harness <name>]

Writes <out>/<role>/AGENTS.md for each per-game role: the role file from roles/,
then roles/_common.md, then the notes for the harness, then the notes the
game's engine template has for that role, with {{GAME_NAME}}, {{GAME_SLUG}},
{{REPO}}, {{WORKTREES}}, {{SHARED}}, {{SHARED_ROOT}}, {{KIT}}, {{PROJECTS}},
{{ENGINE}}, {{ENGINE_TITLE}} and {{ENGINES}} filled in. Also writes
<out>/team.json: the roles, their models, skills (with the folder to install
each from), workspace files and routines, for whoever builds the team to work
through (the Game Manager agent, or you). Settings that only one harness has
(routines.json keeps them under that harness's name) are in team.json only
when the team is for that harness, filled in from its defaults.

Models: routines.json gives each role a tier. The tier becomes a model id from
models.json for the provider in kit.local.json (or --provider), with any
per-machine overrides from kit.local.json on top. See kit_config.py.

The role files in roles/ name no engine. What a role needs to know about one
engine is in scaffold/engines/<engine>/roles/: _common.md there goes to every
per-game role and <role>.md to that role, after the common block. The engine
is the one the game was made with ("engine" in the repo's
tools/studio/studio.config.json); --engine overrides it. A repo with no engine
recorded was made before there were templates, so it is a godot one.

What a role is told about one harness is in harnesses/<harness>/roles/, or
harnesses/plain/roles/ for a harness with no folder of its own: _common.md
there goes to every per-game role and <role>.md to that role. So far that is
how a run with nothing to report ends ("Ending a run quietly") and how the
Game Manager builds a team ("Building a team"). A role file that names one
of those sections must get it: if one does not, the render stops and writes
no file at all. A skill that only one harness uses is in
harnesses/<harness>/skills/, and routines.json lists it for a role under that
harness's name. It goes in the role's skills in team.json only when the team
is for that harness.
The harness is the one in
kit.local.json. --harness picks the notes, which harness's settings and
skills go in team.json and what team.json records, and nothing else: the
shared folder still comes from kit.local.json.

A game's own additions live in games/<slug>/ (see game.json there):
roles/<role>.md is appended after the engine notes, skills_extra are added to
the role's skills from games/<slug>/skills/, and files under
workspace/<role>/ are listed for copying into that agent's workspace.

The studio-level roles (game-manager, design-partner-studio) belong to no game.
With --studio they are written too; with --studio-only they are all that is
written, which is how the studio is set up before its first game.

Schedules: --schedule names one of the "schedules" in routines.json, and the
default is the one kit.local.json gives this game ("schedule"), else "active".
A schedule with "interval_minutes" replaces the interval of every routine
that runs on one, and of every fallback_schedule, in what team.json records.
team.json says which schedule it was made for.

The Art and Audio role file is filled in with "paid_image_limit" from
kit.local.json, where roles/art-audio.md has {{PAID_IMAGE_LIMIT}}.

macOS and Linux: the role files and skills in the kit are written the Windows
way (`py -3`, `run.cmd`, paths with backslashes). Rendered on macOS or Linux,
the kit's own text is changed to that system's commands (posix_text below),
each role gets a short note on reading text that is still Windows-worded,
and the kit's skills are written out the same way under <out>/skills/, which
is where team.json then says to install them from. <out>/skills/ also gets a
list of the skills written there (SKILLS_LIST). The render changes and
removes only folders on that list, and stops if a skill it has to write is
already there and is not on it. A game's own additions are left as they were
written. On Windows nothing is changed: the files are byte for byte
what they were before this existed. --platform renders for the other kind of
computer. It is there for tests and for reading what the other one gets: the
paths filled in are still this computer's.
"""
import argparse
import json
import os
import re
import shutil
import stat
import sys
from pathlib import Path

import engines
import kit_config

KIT = Path(__file__).resolve().parent
GAME_ROLES = ["design-partner", "producer", "coder", "qa", "playtester", "art-audio"]
STUDIO_ROLES = ["game-manager", "design-partner-studio"]


POSIX_NOTE = """## On macOS and Linux

This computer runs macOS or Linux, and the commands above are written for it.
Anything below this section, and files you read in a game's repo (`AGENTS.md`,
`docs/`, a brief) or in the kit, may still give a command or a path the
Windows way. Here:

- where one says `run.cmd`, run `./run.sh` with the same words after it;
- where one says `py -3`, run `python3`;
- where a path has `\\` in it, read `/`, and write paths with `/`.
"""
SKILLS_LIST = ".written-by-render.json"  # in <out>/skills/: the skill folders the render wrote there


def plain_name(name):
    """True for a name that is one folder's name and nothing more: not ".",
    not "..", and with no "/", "\\" or ":" in it, so it cannot lead out of the
    folder it is looked for in."""
    return bool(name) and name not in (".", "..") and not re.search(r'[/\\:\x00]', name)


def posix_text(text):
    """The kit's role and skill text, with its Windows commands changed to
    the ones macOS and Linux use: python3 for the py launcher, run.sh and the
    other .sh files for the .cmd ones, / in paths. Every backslash in that
    text is taken for a path separator and changed. That is true of the kit's
    text today, and AGENTS.md asks contributors to keep it so: no test can
    tell a path from anything else. Not for text a person wrote for one game."""
    # skills/run-playtest: how a batch is started at low priority.
    text = re.sub(r"^[ \t]*\(From PowerShell, wrap it:[^\n]*\)\n", "", text, flags=re.M)
    text = text.replace("`_playtest`, in cmd:", "`_playtest`:").replace('start "" /belownormal /wait /b ', "nice -n 10 ")
    text = re.sub(r"\bpyw? -3\b", "python3", text)
    text = text.replace("\\", "/")
    text = re.sub(r"(?<![\w./])run\.cmd\b", "./run.sh", text)
    return re.sub(r"\b(run|timers|remove-timers|inbox)\.cmd\b", r"\1.sh", text)


def sync_skill(src, target):
    """Write the kit skill at `src` to `target` as macOS and Linux need it.
    Left alone when it is already that, so a role mid-run never sees it move."""
    want = {}
    for f in sorted(src.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
            data = f.read_bytes()
            if f.suffix == ".md":
                data = posix_text(data.decode("utf-8").replace("\r\n", "\n")).encode("utf-8")
            want[f.relative_to(src).as_posix()] = data
    have = ({f.relative_to(target).as_posix(): f.read_bytes() for f in target.rglob("*") if f.is_file()}
            if target.is_dir() else None)
    if have == want:
        return
    if target.exists():
        shutil.rmtree(target)
    for rel, data in want.items():
        (target / rel).parent.mkdir(parents=True, exist_ok=True)
        (target / rel).write_bytes(data)
        os.chmod(target / rel, stat.S_IMODE((src / rel).stat().st_mode))  # a script in a skill stays a program


def write_skills(base, copies):
    """Write the kit skills in `copies` ({name: its folder in the kit}) under
    `base`, which is <out>/skills, for macOS and Linux. SKILLS_LIST in `base`
    names the folders an earlier render wrote. Only those are changed or
    removed. A folder of the same name that is not on the list is somebody
    else's (the kit's own skills/, an agent's home folder), and the render
    stops before it writes anything."""
    listed = base / SKILLS_LIST
    try:
        mine = json.loads(listed.read_text(encoding="utf-8")) if listed.is_file() else []
    except (OSError, ValueError):
        mine = []
    mine = {n for n in mine if isinstance(n, str) and plain_name(n)} if isinstance(mine, list) else set()
    theirs = sorted(n for n in copies if n not in mine and os.path.lexists(base / n))
    if theirs:
        raise ValueError(f"{base} already has {', '.join(theirs)}, and this program did not put "
                         f"{'it' if len(theirs) == 1 else 'them'} there. On macOS and Linux the kit's skills are written "
                         f"out under --out. Give --out a folder of its own. If an earlier run of this program did "
                         f"write {base} and its list ({SKILLS_LIST}) was lost or damaged, delete {base} and run this "
                         f"again. Nothing was written.")
    if not copies and not mine:
        return
    base.mkdir(parents=True, exist_ok=True)

    def keep_list(names):  # left alone when it already says so
        text = json.dumps(sorted(names)) + "\n"
        if not listed.is_file() or listed.read_bytes() != text.encode("utf-8"):
            listed.write_text(text, encoding="utf-8", newline="\n")
    # The list is written first, with the new names on it: a render that stops halfway can be run again.
    keep_list(mine | set(copies))
    for name, folder in copies.items():
        sync_skill(folder, base / name)
    for name in sorted(mine - set(copies)):
        if (base / name).is_dir() and not (base / name).is_symlink():
            shutil.rmtree(base / name)
    keep_list(copies)


def skill_path(name, game_dir, harness=""):
    """The folder a skill is installed from: the game's own, else one that only
    this harness has, else the kit's."""
    bases = [game_dir / "skills"] if game_dir else []
    if harness:
        bases.append(notes_folder(harness).parent / "skills")
    for base in bases + [KIT / "skills"]:
        if (base / name / "SKILL.md").exists():
            return base / name
    return None


def skills_for(role, r, harness, game_dir, extra=()):
    """(names, {name: folder}) of the skills one role gets: its own, the ones
    routines.json lists for it under this harness's name, and the game's
    extras. harness_settings has already left only this harness's settings on
    r. The list comes out of them here, so team.json has one list of skills."""
    own, block = r.get("skills"), r.get(harness) or {}
    theirs = block.pop("skills", None)
    own, theirs = [] if own is None else own, [] if theirs is None else theirs
    if harness in r and not block:
        del r[harness]
    for where, value in (("routines.json: skills", own), (f'routines.json: "skills" under "{harness}"', theirs),
                         ("game.json: skills_extra", [] if extra is None else extra)):
        if not isinstance(value, (list, tuple)) or not all(isinstance(s, str) and s for s in value):
            raise ValueError(f"{where} on {role} must be a list of skill names.")
    extra = extra or ()
    names = list(dict.fromkeys([*own, *theirs, *extra]))
    paths = {}
    for s in names:
        if not plain_name(s):
            raise ValueError(f'skill "{s}" for {role}: a skill is named by its folder, so the name cannot be "." or '
                             f'"..", or have "/", "\\" or ":" in it.')
        p = skill_path(s, game_dir, harness)
        if p is None:
            only = sorted(d.name for d in (KIT / "harnesses").iterdir() if (d / "skills" / s / "SKILL.md").is_file())
            if only:  # asked for on this harness, and another one's folder has it
                raise ValueError(f'skill {s} for {role} has no SKILL.md in the kit for the harness "{harness}": it is in '
                                 f'harnesses/{only[0]}/skills/. A role gets a skill from there when routines.json '
                                 f'lists it under that harness\'s name.')
            raise ValueError(f"skill {s} for {role} has no SKILL.md in the kit")
        paths[s] = str(p)
    return names, paths


def schedule_named(spec, name):
    """The schedule `name` from routines.json's "schedules": {} for the
    routines as written, or {"interval_minutes": n}. ValueError, with the
    names there are, for one that is not there or is anything else: a
    misspelt key would render an hourly team under the name of a quiet one."""
    schedules = spec.get("schedules") or {}
    if not isinstance(schedules, dict):
        raise ValueError('"schedules" in routines.json must be an object of schedule name to its settings.')
    schedules = {k: v for k, v in schedules.items() if not k.startswith("_")}
    schedule = schedules.get(name, {} if name == "active" else None)
    minutes = schedule.get("interval_minutes", 60) if isinstance(schedule, dict) else None
    if (not isinstance(schedule, dict) or [k for k in schedule if k != "interval_minutes" and not k.startswith("_")]
            or isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= 1439):
        raise ValueError(f'The schedule "{name}" is not one routines.json has, or it is not {{}} or '
                         f'{{"interval_minutes": a whole number from 1 to 1439}}. It has: '
                         f'{", ".join(sorted(set(schedules) | {"active"}))}. A game\'s '
                         f'schedule is "schedule" in kit.local.json, or --schedule.')
    return schedule


def timed(routine, schedule):
    """A routine as the named schedule has it: with "interval_minutes", every
    interval it runs on, its own or its fallback, is that many minutes."""
    minutes = schedule.get("interval_minutes")
    if minutes is None:
        return routine
    out = dict(routine)
    for key in ("schedule", "fallback_schedule"):
        if isinstance(out.get(key), dict) and out[key].get("kind") == "interval":
            out[key] = dict(out[key], amount=minutes, unit="minutes")
    return out


def engine_of(repo):
    """The engine template a game repo was made from, or "" if it does not say."""
    try:
        cfg = json.loads((repo / "tools" / "studio" / "studio.config.json").read_text(encoding="utf-8-sig"))
        return str(cfg.get("engine") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def engine_notes(engine, role):
    """The engine template's text for one role: its _common.md, then <role>.md."""
    parts = []
    for name in ("_common", role):
        f = engine["dir"] / "roles" / f"{name}.md"
        if f.is_file():
            parts.append(f.read_text(encoding="utf-8").strip())
    return "\n\n".join(parts)


def notes_folder(harness):
    """Where one harness's notes are. A harness with no folder of its own gets plain/."""
    folder = KIT / "harnesses" / harness
    return (folder if folder.is_dir() else KIT / "harnesses" / "plain") / "roles"


def harness_notes(harness, role, common):
    """The text one harness has for one role: its _common.md (per-game roles
    only), then <role>.md."""
    folder = notes_folder(harness)
    parts = []
    for name in (["_common"] if common else []) + [role]:
        f = folder / f"{name}.md"
        if f.is_file():
            parts.append(f.read_text(encoding="utf-8").strip())
    return "\n\n".join(parts)


QUIET_SECTION = "Ending a run quietly"
TEAM_SECTION = "Building a team"
# The sections a role file may point at and the harness notes must bring.
SECTIONS = (QUIET_SECTION, TEAM_SECTION)


def points_nowhere(text, section=QUIET_SECTION):
    """True when a role file names a section the harness notes are meant to
    bring and has no heading for it: the notes did not bring one. A heading
    of any level counts. One inside a code block does not."""
    if section.lower() not in " ".join(text.lower().split()):
        return False
    fenced = False
    for line in text.splitlines():
        mark = line.lstrip()[:3]
        if mark in ("```", "~~~"):
            if line.count(mark) % 2:  # a fence line. Code opened and closed on one line is not one
                fenced = not fenced
        elif not fenced and line.startswith("#") and line.lstrip("#").strip().lower() == section.lower():
            return False
    return True


# Where these sat before they moved under "openbot". A routines.json that still
# has one in the old place would lose it without a word, so the render stops.
MOVED = {"openbot": ("computerUse", "channel_lead", "runIn", "limitPolicy", "missedPolicy")}


def check_spec(spec):
    """Stop (ValueError) on a routines.json that keeps a harness's own settings
    in the old place, or gives them as anything but an object. Every role and
    routine is looked at, whichever of them this render writes."""
    defaults = spec.get("defaults", {})
    if not isinstance(defaults, dict):
        raise ValueError('routines.json: "defaults" must be an object.')
    places = [('"defaults"', defaults)]
    for group in ("roles", "studio_roles"):
        for role, r in (spec.get(group) or {}).items():
            if not isinstance(r, dict):  # a note such as "_about" among the roles
                continue
            places.append((role, r))
            places += [(f'{role}\'s routine "{x.get("name", "")}"', x)
                       for x in r.get("routines") or [] if isinstance(x, dict)]
    for where, node in places:
        for name, keys in MOVED.items():
            old = [k for k in keys if k in node]
            if old:
                raise ValueError(f'routines.json has {" and ".join(old)} on {where}, in the old place. '
                                 f'A setting that only {name} has now goes under a key named "{name}" there. '
                                 f'See "_about" in the file.')
        for name in kit_config.HARNESSES:
            if not isinstance(node.get(name, {}), dict):
                raise ValueError(f'routines.json: "{name}" on {where} must be an object of settings.')
    for name in kit_config.HARNESSES:
        for kind, values in defaults.get(name, {}).items():
            if not isinstance(values, dict):
                raise ValueError(f'routines.json: "{kind}" under "defaults", "{name}" must be an object of settings.')


def harness_settings(spec, harness, kind, own):
    """Take every harness's own settings out of one role or routine from
    routines.json, and put back the ones for this harness, filled in from
    its defaults. kind is "agent" or "routine". A team for another harness
    never sees them. check_spec has already looked at the shapes."""
    theirs = {}
    for name in kit_config.HARNESSES:
        found = own.pop(name, None)
        if name == harness:
            theirs = {**spec.get("defaults", {}).get(name, {}).get(kind, {}), **(found or {})}
    if theirs:
        own[harness] = theirs
    return own


def stop(message):
    print(json.dumps({"ok": False, "message": message}))
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name")
    ap.add_argument("--slug")
    ap.add_argument("--repo")
    ap.add_argument("--out", required=True)
    ap.add_argument("--studio", action="store_true")
    ap.add_argument("--studio-only", action="store_true")
    ap.add_argument("--provider", default="")
    ap.add_argument("--engine", default="")
    ap.add_argument("--harness", default="")
    ap.add_argument("--schedule", default="", help='one of the "schedules" in routines.json. The default is the one '
                                                   "kit.local.json gives this game, else active.")
    ap.add_argument("--platform", choices=("windows", "posix"), default="",
                    help="render for the other kind of computer. The default is this one.")
    a = ap.parse_args()
    if not a.studio_only and not (a.name and a.slug and a.repo):
        return stop("Give --name, --slug and --repo for a game's team, or --studio-only for the studio roles alone.")

    try:
        cfg = kit_config.load()
        provider, tiers = kit_config.resolve_models(cfg, a.provider)
    except ValueError as e:
        return stop(str(e))
    harness = (a.harness or cfg["harness"]).lower()
    if harness not in kit_config.HARNESSES:
        return stop(f'--harness is "{harness}". It must be one of: ' + ", ".join(kit_config.HARNESSES) + ".")

    fills = {"{{KIT}}": str(KIT), "{{PROJECTS}}": str(cfg["projects_dir"]),
             "{{SHARED_ROOT}}": str(cfg["shared_dir"]), "{{ENGINES}}": engines.listing(),
             "{{PAID_IMAGE_LIMIT}}": str(cfg["paid_image_limit"])}
    game_dir, game, engine = None, {}, None
    if not a.studio_only:
        repo = Path(a.repo).resolve()
        try:
            engine = engines.load(a.engine or engine_of(repo) or engines.DEFAULT)
        except ValueError as e:
            return stop(str(e))
        fills.update({"{{ENGINE}}": engine["name"], "{{ENGINE_TITLE}}": engine["title"]})
        fills.update({
            "{{GAME_NAME}}": a.name,
            "{{GAME_SLUG}}": a.slug,
            "{{REPO}}": str(repo),
            "{{WORKTREES}}": str(repo.parent / f"{repo.name}-worktrees"),
            "{{SHARED}}": str(cfg["shared_dir"] / a.slug),
        })
        game_dir = KIT / "games" / a.slug
        game_dir = game_dir if game_dir.is_dir() else None
        if game_dir and (game_dir / "game.json").exists():
            game = json.loads((game_dir / "game.json").read_text(encoding="utf-8"))
    out = Path(a.out)
    posix = (a.platform or ("windows" if os.name == "nt" else "posix")) == "posix"
    kit_text = posix_text if posix else (lambda t: t)  # the kit's own text, for the computer it is rendered for
    common = kit_text((KIT / "roles" / "_common.md").read_text(encoding="utf-8"))
    spec = json.loads((KIT / "routines.json").read_text(encoding="utf-8"))
    schedule_name = a.schedule or kit_config.schedule_for(cfg, a.slug)
    try:
        schedule = schedule_named(spec, schedule_name)
    except ValueError as e:
        return stop(str(e))
    game_roles = [] if a.studio_only else GAME_ROLES
    studio_roles = STUDIO_ROLES if (a.studio or a.studio_only) else []

    def model_for(role, role_spec):
        tier = role_spec.get("tier", "")
        model = tiers.get(tier, "")
        if not model:
            raise ValueError(f'{role} uses the tier "{tier}", which has no model for the provider "{provider}". '
                             f'Fill it in models.json, or under "models" in kit.local.json.')
        return model

    pages = []  # written at the very end, so a stop leaves the folder as it was
    for role in game_roles + studio_roles:
        text = kit_text((KIT / "roles" / f"{role}.md").read_text(encoding="utf-8"))
        if role in GAME_ROLES:
            text = text.rstrip() + "\n\n" + common
        notes = harness_notes(harness, role, role in GAME_ROLES)
        if notes:
            text = text.rstrip() + "\n\n" + kit_text(notes) + "\n"
        if role in GAME_ROLES:
            notes = engine_notes(engine, role)
            if notes:
                text = text.rstrip() + "\n\n" + kit_text(notes) + "\n"
            if posix:
                text = text.rstrip() + "\n\n" + POSIX_NOTE
            extra = game_dir / "roles" / f"{role}.md" if game_dir else None
            if extra and extra.exists():
                text = text.rstrip() + "\n\n" + extra.read_text(encoding="utf-8")
        elif posix:
            text = text.rstrip() + "\n\n" + POSIX_NOTE
        for section in SECTIONS:
            if points_nowhere(text, section):
                where = notes_folder(harness).relative_to(KIT).as_posix()
                return stop(f'{role}.md names the section "{section}", and the notes it gets for the harness '
                            f'"{harness}" ({where}/) have no such section. Nothing was written. '
                            f'See harnesses/README.md.')
        for k, v in fills.items():
            text = text.replace(k, v)
        if "{{" in text:
            return stop(f"unfilled placeholder left in {role}.md")
        pages.append((out / role / "AGENTS.md", text))

    team = {"game": a.name, "slug": a.slug, "engine": engine["name"] if engine else None,
            "repo": fills.get("{{REPO}}"),
            "worktrees": fills.get("{{WORKTREES}}"), "shared": fills.get("{{SHARED}}"),
            "kit": str(KIT), "harness": harness, "provider": provider, "schedule": schedule_name,
            "game_additions": str(game_dir) if game_dir else None, "roles": [], "studio_roles": []}
    try:
        check_spec(spec)
        for role in game_roles:
            r = harness_settings(spec, harness, "agent", dict(spec["roles"][role]))
            r["role"] = role
            r["agent_name"] = f"{a.name} {r['title']}"
            r["agents_md"] = str(out / role / "AGENTS.md")
            r["model"] = model_for(role, r)
            r["skills"], r["skill_paths"] = skills_for(
                role, r, harness, game_dir, game.get("roles", {}).get(role, {}).get("skills_extra", []))
            ws = game_dir / "workspace" / role if game_dir else None
            r["workspace_files"] = [{"from": str(f), "to": f.relative_to(ws).as_posix()}
                                    for f in sorted(ws.rglob("*")) if f.is_file()] if ws and ws.is_dir() else []
            r["routines"] = [timed(harness_settings(spec, harness, "routine",
                                                    dict(x, name=x["name"].replace("{{GAME_SLUG}}", a.slug),
                                                         instruction=x["instruction"].replace("{{GAME_NAME}}", a.name))),
                                   schedule)
                             for x in r.get("routines", [])]
            team["roles"].append(r)
        for role in studio_roles:
            r = harness_settings(spec, harness, "agent", dict(spec["studio_roles"][role]))
            r["role"] = role
            r["agent_name"] = r["title"] if role == "game-manager" else f"Studio {r['title']}"
            r["agents_md"] = str(out / role / "AGENTS.md")
            r["model"] = model_for(role, r)
            r["skills"], r["skill_paths"] = skills_for(role, r, harness, None)
            team["studio_roles"].append(r)
    except ValueError as e:
        return stop(str(e))
    if posix:
        # The kit's skills, written out for macOS and Linux. A game's own are installed from where they are.
        copies = {}
        for r in team["roles"] + team["studio_roles"]:
            for name, folder in r["skill_paths"].items():
                if game_dir is None or game_dir not in Path(folder).parents:
                    copies[name] = Path(folder)
                    r["skill_paths"][name] = os.path.abspath(out / "skills" / name)
        try:
            write_skills(out / "skills", copies)
        except (OSError, ValueError) as e:  # UnicodeDecodeError is a ValueError
            return stop(f"the kit's skills could not be written out for macOS and Linux: {e}")
    for dest, text in pages:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8", newline="\n")
    written = [str(dest) for dest, _ in pages]
    out.mkdir(parents=True, exist_ok=True)
    (out / "team.json").write_text(json.dumps(team, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "written": written, "team": str(out / "team.json"), "provider": provider,
                      "engine": engine["name"] if engine else None, "schedule": schedule_name}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
