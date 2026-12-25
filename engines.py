#!/usr/bin/env python3
"""The engine templates a game can be started from.

A game repo is scaffold/common/ plus one folder under scaffold/engines/.
scaffold/engines/README.md says what a template holds and how to add one.

    py -3 engines.py        list the templates, and anything wrong with one

new_game.py and render_roles.py use load() and sections() from here.
"""
import json
import re
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
COMMON = KIT / "scaffold" / "common"
ENGINES = KIT / "scaffold" / "engines"
DEFAULT = "godot"
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SECTION_RE = re.compile(r"^<!-- section: ([a-z0-9_]+) -->[ \t]*$", re.MULTILINE)
SLOT_RE = re.compile(r"\{\{ENGINE:([a-z0-9_]+)\}\}")
REQUIRED = ("title", "summary", "stack", "playtest_cmd", "verify_cmd")


def names():
    """Every template that has an engine.json, in name order."""
    if not ENGINES.is_dir():
        return []
    return sorted(d.name for d in ENGINES.iterdir() if (d / "engine.json").is_file())


def load(name):
    """One template's engine.json with defaults filled in. Raises ValueError with a
    message for the person at the keyboard."""
    have = names()
    if name not in have:
        raise ValueError(f'There is no engine template "{name}". The kit has: {", ".join(have) or "none"}.')
    folder = ENGINES / name
    try:
        spec = json.loads((folder / "engine.json").read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{folder / 'engine.json'} is not valid JSON: {e}")
    if not isinstance(spec, dict):
        raise ValueError(f"{folder / 'engine.json'} must hold one JSON object.")
    missing = [k for k in REQUIRED if not str(spec.get(k) or "").strip()]
    if missing:
        raise ValueError(f"{folder / 'engine.json'} is missing: {', '.join(missing)}.")
    if not NAME_RE.match(name):
        raise ValueError(f'The engine folder "{name}" must be lowercase words joined by hyphens.')
    if not (folder / "files").is_dir():
        raise ValueError(f"{folder} has no files/ folder to copy into a game.")
    check = spec.get("check") or {}
    if not isinstance(check, dict):
        raise ValueError(f'"check" in {folder / "engine.json"} must be an object.')
    return {
        "name": name,
        "dir": folder,
        "files": folder / "files",
        "title": str(spec["title"]),
        "summary": str(spec["summary"]),
        "needs": str(spec.get("needs") or ""),
        "stack": str(spec["stack"]),
        "playtest_cmd": str(spec["playtest_cmd"]),
        "worktree_init_cmd": str(spec.get("worktree_init_cmd") or ""),
        "verify_cmd": str(spec["verify_cmd"]),
        "check_cmd": str(check.get("cmd") or spec["verify_cmd"]),
        # The same three for macOS and Linux, where a template has them. Empty
        # means the command above is used there too.
        "worktree_init_cmd_posix": str(spec.get("worktree_init_cmd_posix") or ""),
        "verify_cmd_posix": str(spec.get("verify_cmd_posix") or ""),
        "check_cmd_posix": str(check.get("cmd_posix") or spec.get("verify_cmd_posix") or ""),
        "check_timeout_minutes": int(check.get("timeout_minutes") or 15),
        "check_commit_new_files": str(check.get("commit_new_files") or ""),
        "text_suffixes": [str(s).lower() for s in spec.get("text_suffixes") or []],
        "copy_ignore": [str(s) for s in spec.get("copy_ignore") or []],
    }


def sections(engine):
    """{name: text} from the template's sections.md. Text before the first
    marker is a note to whoever edits the file, and is left out."""
    path = engine["dir"] / "sections.md"
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    found = {}
    marks = list(SECTION_RE.finditer(text))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        if m.group(1) in found:
            raise ValueError(f"{path} has the section {m.group(1)} twice.")
        found[m.group(1)] = text[m.end():end].strip("\n")
    return found


def slots():
    """{slot name: [shared files that use it]}: what a template's sections.md must supply."""
    used = {}
    for f in sorted(COMMON.rglob("*")):
        if not f.is_file():
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for name in SLOT_RE.findall(text):
            rel = f.relative_to(COMMON).as_posix()
            if rel not in used.setdefault(name, []):
                used[name].append(rel)
    return used


def problems(name):
    """What is wrong with one template, as a list of sentences. Empty means it is ready."""
    try:
        engine = load(name)
        have = sections(engine)
    except ValueError as e:
        return [str(e)]
    out = []
    need = slots()
    for slot in sorted(set(need) - set(have)):
        out.append(f"sections.md has no section {slot} (used by {', '.join(need[slot])}).")
    for extra in sorted(set(have) - set(need)):
        out.append(f"sections.md has a section {extra} that no shared file uses.")
    for f in sorted(engine["files"].rglob("*")):
        rel = f.relative_to(engine["files"])
        if f.is_file() and (COMMON / rel).exists():
            out.append(f"files/{rel.as_posix()} is also in scaffold/common. A template adds files; it does not replace shared ones.")
    for part in ("gitignore", "gitattributes"):
        if (engine["files"] / f".{part}").exists():
            out.append(f"files/.{part} is not used. Put the template's rules in {part} beside engine.json.")
    return out


def listing():
    """One line per template, for role files and messages: `name` (title)."""
    parts = []
    for n in names():
        try:
            parts.append(f"`{n}` ({load(n)['title']})")
        except ValueError:
            parts.append(f"`{n}`")
    return ", ".join(parts)


if __name__ == "__main__":
    report = []
    for n in names():
        bad = problems(n)
        try:
            e = load(n)
            row = {"engine": n, "title": e["title"], "summary": e["summary"], "needs": e["needs"],
                   "verify_cmd": e["verify_cmd"], "worktree_init_cmd": e["worktree_init_cmd"],
                   "verify_cmd_posix": e["verify_cmd_posix"], "worktree_init_cmd_posix": e["worktree_init_cmd_posix"]}
        except ValueError:
            row = {"engine": n}
        row["problems"] = bad
        report.append(row)
    ok = bool(report) and not any(r["problems"] for r in report)
    print(json.dumps({"ok": ok, "default": DEFAULT, "engines": report}, indent=2))
    sys.exit(0 if ok else 1)
