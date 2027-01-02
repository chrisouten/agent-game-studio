#!/usr/bin/env python3
"""The designer's inbox: one local page for the questions from every game made from this kit.

Agents file questions with `studio_task.py ask` (or a coding task archives its
TASK_QUESTIONS.json); they land in <game>/tasks/completed/<slug>/questions.json.
This server shows them on one page and writes the designer's answers to
<game>/tasks/.inbox/<slug>.answers.json. It never touches git: the game's
Producer records the answers with `studio_task.py answers`.

Telling the Producer at once, and starting the Coder on Resume, go through the
game's harness ("harness" in its tools/studio/studio.config.json): OpenBot's
Local scripts API, the studio's own wake command, or nothing, in which case
the Producer's own schedule picks the answers up.

    py -3 inbox_server.py [--open] [--port 8765] [--projects <folder>]

It listens on 127.0.0.1 only. Standard library only.
"""

import argparse
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
PAGE = HERE / "index.html"
DEFAULT_PORT = 8765
MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ogg", ".wav", ".mp3", ".mp4", ".webm"}
TEXT_EXTS = {".md", ".txt", ".json", ".gd", ".cfg", ".csv"}
sys.path.insert(0, str(HERE.parent))
sys.path.insert(1, str(HERE.parent / "tools" / "runner"))  # usage.py, for the Queue tab's runs and playtests
try:
    import kit_config
    PROJECTS = kit_config.load()["projects_dir"]  # kit.local.json, else beside the kit
except Exception:
    PROJECTS = HERE.parent.parent
# The "openbot" harness: OpenBot's Local scripts API writes its address and
# token here while at least one agent has "Local scripts" turned on.
AUTOMATION = Path(os.environ.get("OPENBOT_AUTOMATION_DIR")
                  or Path(os.environ.get("APPDATA", str(Path.home()))) / "OpenBot" / "automation")


NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
STATUS_TTL = 10  # seconds a game's gate status is reused
BODY_MAX = 1_000_000      # bytes of a post's body this server takes
BODY_WAIT = 15            # seconds it waits for the next piece of a post's body
DISCARD_MAX = 16_000_000  # the most it reads of a body that is too large, only to drop it
_status = {}
# Sends are answered at once; the Producer is told a little later, in one
# message for everything sent in that time. OpenBot allows 30 requests an hour
# per agent, and one Producer turn records every sent set anyway.
NOTIFY_QUIET = 20  # seconds without another send before the message goes
NOTIFY_MAX = 60    # the longest a send waits for its message
_notify_lock = threading.Lock()
_pending = {}      # repo path -> {"game", "slugs", "first", "timer"}
_sending = set()   # (repo path, slug) whose message is on its way right now
_told = {}         # (repo path, slug) -> (told, why_not), until this server stops


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def games():
    """Every game made from the kit: a folder with tools/studio/studio.config.json."""
    out = {}
    for cfg_path in sorted(PROJECTS.glob("*/tools/studio/studio.config.json")):
        repo = cfg_path.parent.parent.parent
        if repo == HERE.parent or "-worktrees" in repo.name:
            continue
        cfg = read_json(cfg_path) or {}
        out[repo.name] = {"id": repo.name, "name": cfg.get("project_name") or repo.name, "repo": repo,
                          "harness": str(cfg.get("harness") or "openbot").strip().lower(),
                          "wake_command": str(cfg.get("wake_command") or "").strip(),
                          "wake_off": cfg.get("wake") is False}
    return out


def other_harness(game, role, event, reason, routine):
    """Wake a role in a game that does not use OpenBot. Returns None for an
    OpenBot game (the caller carries on), else (woke, why_not)."""
    if game.get("wake_off") or game.get("harness") == "none":
        return False, "this game wakes nobody (its harness setting); the role's own schedule will pick it up"
    if game.get("harness") == "openbot":
        return None
    if game.get("harness") != "command":
        return False, f"unknown harness \"{game.get('harness')}\" in the game's studio.config.json"
    if not game.get("wake_command"):
        return False, "the game's harness is \"command\" but its wake_command is empty"
    titles = {"coder": "Coder", "qa": "QA", "producer": "Producer"}
    env = dict(os.environ, STUDIO_WAKE_ROLE=role, STUDIO_WAKE_EVENT=event, STUDIO_WAKE_REASON=reason,
               STUDIO_WAKE_AGENT=f"{game['name']} {titles[role]}", STUDIO_WAKE_ROUTINE=routine,
               STUDIO_GAME=game["name"], STUDIO_REPO=str(game["repo"]))
    env.pop("STUDIO_TASK", None)
    try:
        subprocess.Popen(game["wake_command"], shell=True, cwd=str(Path.home()), env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=NO_WINDOW)
    except OSError as e:
        return False, f"the wake command did not start ({e})"
    return True, ""


def set_paths(repo, slug):
    done = repo / "tasks" / "completed" / slug
    inbox = repo / "tasks" / ".inbox"
    return {"questions": done / "questions.json", "recorded": done / "answers.json",
            "sent": inbox / f"{slug}.answers.json", "draft": inbox / f"{slug}.draft.json"}


def describe_set(repo, folder):
    q = read_json(folder / "questions.json")
    if not isinstance(q, dict) or not isinstance(q.get("questions"), list):
        return None
    p = set_paths(repo, folder.name)
    out = {"slug": folder.name, "title": q.get("title") or folder.name, "summary": q.get("summary") or "",
           "from": q.get("from") or "", "links": q.get("links") or [], "questions": q["questions"],
           "filed": datetime.fromtimestamp(p["questions"].stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
           "is_task": (folder / "report.md").exists(), "answers": {}, "when": None}
    recorded = read_json(p["recorded"]) if p["recorded"].exists() else None
    sent = read_json(p["sent"]) if p["sent"].exists() else None
    draft = read_json(p["draft"]) if p["draft"].exists() else None
    if recorded:
        out["state"] = "recorded"
        out["when"] = recorded.get("answered")
        out["via"] = recorded.get("via")
        out["answers"] = {a["id"]: {"choice": a.get("choice") or [], "note": a.get("note") or ""}
                          for a in recorded.get("answers") or [] if isinstance(a, dict) and "id" in a}
    elif sent:
        out["state"] = "sent"
        out["when"] = sent.get("sent")
        told = _told.get((str(repo), folder.name))
        with _notify_lock:
            waiting = (folder.name in (_pending.get(str(repo)) or {}).get("slugs", [])
                       or (str(repo), folder.name) in _sending)
        out["notify"] = "pending" if waiting else "" if told is None else "told" if told[0] else "failed"
        out["not_told_because"] = told[1] if told and not waiting else ""
        out["answers"] = sent.get("answers") or {}
    else:
        out["state"] = "open"
        out["answers"] = (draft or {}).get("answers") or {}
    return out


def state():
    out = []
    for g in games().values():
        done = g["repo"] / "tasks" / "completed"
        sets = []
        if done.exists():
            for folder in done.iterdir():
                if (folder / "questions.json").is_file():
                    s = describe_set(g["repo"], folder)
                    if s:
                        sets.append(s)
        sets.sort(key=lambda s: s["filed"])
        out.append({"id": g["id"], "name": g["name"], "repo": str(g["repo"]), "sets": sets,
                    "work": queue_view(g["repo"]), "runs": runs_view(g), "playtests": playtests_view(g)})
    return {"games": out, "generated": now()}


def playtests_view(game):
    """What the game's AI playtests used in the last 24 hours and the last
    seven days, with the rows the page prints (tools/runner/usage.py). It
    reads the record the game's own ask_model.py keeps, so it works on any
    harness. None for a game with no model call on record in those days."""
    try:
        import usage
        return usage.playtest_view(game["repo"])
    except Exception:
        return None


def runs_view(game):
    """Runs per role for a game whose roles have run on the kit's runner in
    the last seven days: the last 24 hours, each role's cap, and each of
    those days (tools/runner/usage.py), with the schedule the team was made
    for. None for a game with no such runs, which is every game on OpenBot.

    A game's shared folder is named by its slug, and its repo folder is not.
    The team.json that names this repo says which shared folder is its."""
    try:
        import usage
        cfg = kit_config.load()
        mine = os.path.normcase(str(Path(game["repo"]).resolve()))
        teams = sorted(cfg["shared_dir"].glob("*/team/team.json"))
    except Exception:
        return None
    for team_path in teams:  # one team file that cannot be used hides no other game's runs
        try:
            team = read_json(team_path)
            if (not isinstance(team, dict) or not isinstance(team.get("repo"), str) or not team["repo"]
                    or os.path.normcase(str(Path(team["repo"]).resolve())) != mine):
                continue
            roles = usage.summary(team_path.parent.parent / "workspaces", cfg)
            if any(day["runs"] for role in roles.values() for day in role["days"]):
                return {"roles": roles, "schedule": str(team.get("schedule") or "active")}
        except Exception:
            continue
    return None


def tell_soon(game, slug):
    """Queue a message to the game's Producer about a set that was just sent."""
    key = str(game["repo"])
    with _notify_lock:
        b = _pending.setdefault(key, {"game": game, "slugs": [], "first": time.time(), "timer": None})
        if slug not in b["slugs"]:
            b["slugs"].append(slug)
        if b["timer"]:
            b["timer"].cancel()
        wait = max(0.0, min(NOTIFY_QUIET, b["first"] + NOTIFY_MAX - time.time()))
        b["timer"] = threading.Timer(wait, flush, [key])
        b["timer"].daemon = True
        b["timer"].start()


def forget(game, slug):
    """A set was taken back: don't tell the Producer about it."""
    key = str(game["repo"])
    with _notify_lock:
        b = _pending.get(key)
        if b and slug in b["slugs"]:
            b["slugs"].remove(slug)
        _told.pop((key, slug), None)


def flush(key=None):
    """Send the queued message for one game, or for every game."""
    with _notify_lock:
        batches = [_pending.pop(k) for k in ([key] if key else list(_pending)) if k in _pending]
        for b in batches:
            _sending.update((str(b["game"]["repo"]), s) for s in b["slugs"])
    for b in batches:
        if b["timer"]:
            b["timer"].cancel()
        repo = b["game"]["repo"]
        slugs = [s for s in b["slugs"] if set_paths(repo, s)["sent"].exists()]
        # Nothing to say if they were taken back or the Producer already recorded them.
        result = tell_producer(b["game"], slugs, f"inbox-{b['game']['id']}-{now()}") if slugs else None
        with _notify_lock:
            for s in slugs:
                _told[(str(repo), s)] = result
            _sending.difference_update((str(repo), s) for s in b["slugs"])


def tell_producer(game, slugs, key):
    """Message the game's Producer so it picks the answers up now.
    Returns (told, why_not). Never raises: the answers are saved either way."""
    names = ", ".join(f"`{s}`" for s in slugs)
    other = other_harness(game, "producer", "answers",
                          f"The designer sent answers from the inbox page for {len(slugs)} question set(s): "
                          f"{names}. Run `studio_task.py answers` now and act on what it prints.", "after a task")
    if other is not None:
        return other
    try:
        base = (AUTOMATION / "url").read_text(encoding="utf-8").strip()
        token = (AUTOMATION / "token").read_text(encoding="utf-8").strip()
    except OSError:
        return False, "no agent in OpenBot has Local scripts turned on, or OpenBot is not running"
    if urlparse(base).hostname != "127.0.0.1":
        return False, "OpenBot's script address is not on this computer"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    want = f"{game['name']} Producer".lower()
    try:
        with urllib.request.urlopen(urllib.request.Request(base + "/v1/agents", headers=headers), timeout=5) as r:
            agents = json.loads(r.read().decode("utf-8"))
        agent = next((a for a in agents if str(a.get("name", "")).lower() == want), None)
        if not agent:
            return False, f"Local scripts is not turned on for the agent '{game['name']} Producer'"
        text = (f"The designer sent answers from the inbox page for {len(slugs)} question set(s): {names}. "
                "Run `studio_task.py answers` now and act on what it prints, as your AGENTS.md describes. "
                "Then post one short message in the game's channel saying which answers came in and "
                "what you queued because of them.")
        body = json.dumps({"text": text, "clientMessageId": key[:128]}).encode("utf-8")
        req = urllib.request.Request(f"{base}/v1/agents/{agent['id']}/messages", data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=10):
            return True, ""
    except Exception as e:
        return False, f"OpenBot did not take the message ({e})"


def wake_coder(game):
    """Start the game's Coder routine. Returns (woke, why_not)."""
    other = other_harness(game, "coder", "resumed", "The designer resumed the queue from the inbox page.",
                          "work the queue")
    if other is not None:
        return other
    try:
        base = (AUTOMATION / "url").read_text(encoding="utf-8").strip()
        token = (AUTOMATION / "token").read_text(encoding="utf-8").strip()
    except OSError:
        return False, "OpenBot is not running, or no agent has Local scripts turned on"
    if urlparse(base).hostname != "127.0.0.1":
        return False, "OpenBot's script address is not on this computer"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    name = f"{game['name']} Coder"
    try:
        with urllib.request.urlopen(urllib.request.Request(base + "/v1/agents", headers=headers), timeout=5) as r:
            agents = json.loads(r.read().decode("utf-8"))
        agent = next((a for a in agents if str(a.get("name", "")).lower() == name.lower()), None)
        if not agent:
            return False, f"Local scripts is not turned on for the agent '{name}'"
        routine = next((x for x in agent.get("routines") or [] if "work the queue" in str(x.get("name", "")).lower()), None)
        if not routine:
            return False, f"'{name}' has no routine named 'work the queue'"
        body = json.dumps({"payload": "The designer resumed the queue from the inbox page."}).encode("utf-8")
        req = urllib.request.Request(f"{base}/v1/agents/{agent['id']}/routines/{routine['id']}/run", data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=10):
            return True, ""
    except Exception as e:
        return False, f"OpenBot did not take the request ({e})"


def pause(body):
    """Create or remove tasks/STOP. While it exists the gate starts no new task;
    the one in progress still finishes. Resuming starts the Coder if work is ready."""
    g = games().get(str(body.get("game")))
    if not g:
        raise Problem("Unknown game.", 404)
    stop = g["repo"] / "tasks" / "STOP"
    paused = bool(body.get("paused"))
    if paused:
        stop.write_text(f"Paused from the inbox page, {now()}. Delete this file to resume.\n", encoding="utf-8")
    else:
        stop.unlink(missing_ok=True)
    _status.pop(g["repo"], None)
    out = {"ok": True, "paused": paused}
    if not paused:
        st = gate_status(g["repo"])
        task = st.get("task")
        ready = (task.get("phase") in ("changes", "approved") if task
                 else not st.get("lock") and any(not q.get("waiting_on") for q in st.get("queue") or []))
        if ready:
            out["woke"], out["why"] = wake_coder(g)
        else:
            out["woke"], out["why"] = False, ("the task in progress is not waiting for the Coder" if task
                                              else "no task is ready to start")
    return out


def gate_status(repo):
    """The game's own `studio_task.py status`, so the page shows the queue in
    the order the gate will run it. Read-only."""
    hit = _status.get(repo)
    if hit and time.time() - hit[0] < STATUS_TTL:
        return hit[1]
    try:
        r = subprocess.run([sys.executable, str(repo / "tools" / "studio" / "studio_task.py"), "status"],
                           cwd=str(repo), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30, creationflags=NO_WINDOW)
        data = json.loads(r.stdout)
    except Exception as e:
        data = {"ok": False, "message": f"The task gate did not answer: {e}"}
    _status[repo] = (time.time(), data)
    return data


def brief_title(path):
    """A brief's first heading, without its frontmatter."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")[:6000]
    except OSError:
        return ""
    if text.startswith("---"):
        text = text.split("---", 2)[-1]
    m = re.search(r"^#\s+(.+)$", text, re.M)
    return m.group(1).strip() if m else ""


def queue_view(repo):
    st = gate_status(repo)
    tasks = repo / "tasks"
    if not st.get("ok"):
        return {"ok": False, "message": st.get("message") or "The task gate did not answer."}
    task = st.get("task")
    if task:
        task = dict(task, title=brief_title(tasks / "inprogress" / f"{task['slug']}.md"))
    queue = [{"slug": Path(q["name"]).stem, "priority": q.get("priority"), "waiting_on": q.get("waiting_on"),
              "title": brief_title(tasks / "new" / q["name"])} for q in st.get("queue") or []]
    failed = []
    for slug in st.get("failed") or []:
        reason = ""
        try:
            reason = (tasks / "failed" / slug / "error.log").read_text(encoding="utf-8", errors="replace")
            reason = reason.splitlines()[0].replace("Reason:", "").strip()[:300] if reason else ""
        except OSError:
            pass
        failed.append({"slug": slug, "reason": reason, "title": brief_title(tasks / "failed" / slug / f"{slug}.md")})
    recent = []
    try:
        for line in (tasks / "completed" / "INDEX.md").read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^- \*\*(.+?)\*\* \((.+?)\) - (.*)$", line)
            if m:
                recent.append({"slug": m.group(1), "date": m.group(2), "summary": m.group(3)})
    except OSError:
        pass
    backlog = sorted((tasks / "backlog").glob("*.md")) if (tasks / "backlog").exists() else []
    lock = st.get("lock")
    if lock:
        lock = {"game": Path(str(lock.get("repo") or "")).name, "task": lock.get("task"), "ours": bool(lock.get("ours"))}
    return {"ok": True, "task": task, "queue": queue, "failed": failed, "done": len(recent),
            "recent": recent[-8:][::-1], "lock": lock, "stop_file": bool(st.get("stop_file")),
            "backlog": [{"slug": b.stem, "title": brief_title(b)} for b in backlog]}


def clean_answers(questions, answers, complete):
    """Keep only what the questions allow. With `complete`, every question
    needs a choice or a note."""
    out, missing = {}, []
    answers = answers if isinstance(answers, dict) else {}
    for q in questions:
        qid = str(q.get("id"))
        a = answers.get(qid) if isinstance(answers.get(qid), dict) else {}
        n = len(q.get("options") or [])
        choice = []
        for c in a.get("choice") if isinstance(a.get("choice"), list) else []:
            if isinstance(c, int) and not isinstance(c, bool) and 0 <= c < n and c not in choice:
                choice.append(c)
        if not q.get("multi"):
            choice = choice[:1]
        note = str(a.get("note") or "").strip()[:4000]
        if choice or note:
            out[qid] = {"choice": choice, "note": note}
        else:
            missing.append(qid)
    if complete and missing:
        raise Problem("Not answered yet: " + ", ".join(missing))
    return out


def find_set(body, want_game=False):
    g = games().get(str(body.get("game")))
    slug = str(body.get("slug") or "")
    if not g or not slug or "/" in slug or "\\" in slug or slug.startswith("."):
        raise Problem("Unknown game or question set.", 404)
    p = set_paths(g["repo"], slug)
    q = read_json(p["questions"]) if p["questions"].is_file() else None
    if not q:
        raise Problem("Those questions are no longer there.", 404)
    if p["recorded"].exists():
        raise Problem("The Producer has already picked these answers up, so they can't be changed here. "
                      "Tell the Producer if you've changed your mind.", 409)
    return (p, q, g) if want_game else (p, q)


def save(body):
    p, q, g = find_set(body, want_game=True)
    send = bool(body.get("send"))
    answers = clean_answers(q["questions"], body.get("answers"), complete=send)
    if send:
        write_json(p["sent"], {"slug": str(body["slug"]), "sent": now(), "answers": answers})
        p["draft"].unlink(missing_ok=True)
        tell_soon(g, str(body["slug"]))
    else:
        if p["sent"].exists():
            raise Problem("These answers are already sent. Take them back to change them.", 409)
        write_json(p["draft"], {"slug": str(body["slug"]), "saved": now(), "answers": answers})
    return {"ok": True}


def unsend(body):
    p, _, g = find_set(body, want_game=True)
    forget(g, str(body.get("slug")))
    if p["sent"].exists():
        sent = read_json(p["sent"]) or {}
        write_json(p["draft"], {"slug": str(body["slug"]), "saved": now(), "answers": sent.get("answers") or {}})
        p["sent"].unlink(missing_ok=True)
    return {"ok": True}


def repo_file(game_id, rel):
    g = games().get(game_id)
    if not g:
        raise Problem("Unknown game.", 404)
    path = (g["repo"] / rel).resolve()
    if g["repo"].resolve() not in path.parents or not path.is_file() or ".git" in path.parts:
        raise Problem("No such file.", 404)
    return path


def always_answered(handle):
    """Wrap do_GET or do_POST so the request is answered when the handler
    raises an error it did not expect. Such an error closed the connection
    with no answer, and the page could only say the inbox was not answering.
    A file on disk with a shape the gate never writes is enough to cause one.
    So is an error raised while one of the handler's own refusals is being
    sent. It is answered with a 500 that says what was raised and where."""
    def answered(self):
        try:
            handle(self)
        except Exception as e:
            try:
                if sys.stderr:
                    traceback.print_exc()
            except Exception:  # a log that can't be written must not cost the answer
                pass
            if self.answer_started:  # send has begun an answer, and a second one can't follow it
                return
            at = traceback.extract_tb(e.__traceback__)[-1]
            message = (f"The inbox hit an error it did not expect ({type(e).__name__}: {str(e)[:300]}, at "
                       f"{Path(at.filename).name} line {at.lineno}, in {at.name}). "
                       "Either a file in a game's folder is damaged or this is a bug in the kit.")
            # Plain json.dumps writes ASCII only, so this answer can always be encoded.
            self.send(500, json.dumps({"ok": False, "message": message}), "application/json; charset=utf-8")
    return answered


class Handler(BaseHTTPRequestHandler):
    server_version = "StudioInbox/1"
    answer_started = False  # true once send has begun this request's answer

    def log_message(self, *args):
        pass

    def local_only(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            raise Problem("This page is only served on this computer.", 403)

    def send(self, status, body, ctype, extra=None):
        body = body if isinstance(body, bytes) else body.encode("utf-8")
        self.answer_started = True
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data, status=200):
        self.send(status, json.dumps(data, ensure_ascii=False), "application/json; charset=utf-8")

    @always_answered
    def do_GET(self):
        try:
            self.local_only()
            path = unquote(urlparse(self.path).path)
            if path == "/":
                self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/ping":
                self.send_json({"studio_inbox": True})
            elif path == "/api/state":
                self.send_json(state())
            elif path.startswith(("/media/", "/file/")):
                kind, game_id, rel = path.strip("/").split("/", 2)
                f = repo_file(game_id, rel)
                ext = f.suffix.lower()
                # Repo files are written by agents. Never let one run script on this origin.
                locked = {"Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data:; "
                                                     "media-src 'self'; style-src 'unsafe-inline'"}
                if ext in MEDIA_EXTS:
                    self.send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream", locked)
                elif kind == "file" and ext in TEXT_EXTS:
                    self.send(200, f.read_bytes(), "text/plain; charset=utf-8", locked)
                elif kind == "file" and ext in (".html", ".htm"):
                    self.send(200, f.read_bytes(), "text/html; charset=utf-8", locked)
                else:
                    raise Problem("That kind of file isn't shown here. Open it from the repo.", 415)
            else:
                raise Problem("Not found.", 404)
        except Problem as e:
            self.send_json({"ok": False, "message": str(e)}, e.status)
        except (ValueError, OSError) as e:
            self.send_json({"ok": False, "message": str(e)}, 400)

    def read_body(self):
        """The post's body, read whole before anything is refused. A connection
        closed with part of the request unread is reset on Windows, and so is
        one whose body arrives after the answer. The client then gets the reset
        where it was owed the answer."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0:
            raise Problem("Bad Content-Length.", 400)
        self.connection.settimeout(BODY_WAIT)  # a body that never comes must not hold this thread for good
        try:
            if length > BODY_MAX:
                left = min(length, DISCARD_MAX)
                while left > 0:
                    chunk = self.rfile.read(min(left, 65536))
                    if not chunk:
                        break
                    left -= len(chunk)
                raise Problem("Too large.", 413)
            return self.rfile.read(length)
        except TimeoutError:
            raise Problem("The rest of the request did not arrive.", 408)
        finally:
            self.connection.settimeout(None)

    @always_answered
    def do_POST(self):
        try:
            raw = self.read_body()
            self.local_only()
            # A custom header and a JSON body: a page on another site can't send these.
            origin = self.headers.get("Origin")
            if self.headers.get("X-Studio-Inbox") != "1" or (
                    origin and urlparse(origin).hostname not in ("127.0.0.1", "localhost")):
                raise Problem("Refused.", 403)
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except RecursionError:
                raise Problem("The body is nested too deep.", 400)
            if not isinstance(body, dict):
                raise Problem("The body must be a JSON object.", 400)
            path = urlparse(self.path).path
            if path == "/api/save":
                self.send_json(save(body))
            elif path == "/api/unsend":
                self.send_json(unsend(body))
            elif path == "/api/pause":
                self.send_json(pause(body))
            elif path == "/api/quit":
                flush()  # don't stop with a message to the Producer still waiting
                self.send_json({"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            else:
                raise Problem("Not found.", 404)
        except Problem as e:
            self.send_json({"ok": False, "message": str(e)}, e.status)
        except (ValueError, OSError) as e:
            self.send_json({"ok": False, "message": str(e)}, 400)


def already_running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
            return bool(json.loads(r.read().decode("utf-8")).get("studio_inbox"))
    except Exception:
        return False


def main():
    global PROJECTS
    ap = argparse.ArgumentParser(description="The designer's inbox for games made from Agent Game Studio.")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--open", action="store_true", help="open the page in the browser")
    ap.add_argument("--projects", default="", help="folder that holds the game repos")
    args = ap.parse_args()
    if args.projects:
        PROJECTS = Path(args.projects).resolve()
    url = f"http://127.0.0.1:{args.port}/"
    if already_running(args.port):
        if args.open:
            webbrowser.open(url)
        return 0
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as e:
        if sys.stdout:
            print(f"Could not start on port {args.port}: {e}")
        return 1
    if sys.stdout:
        print(f"Studio inbox at {url}  (games under {PROJECTS})")
    if args.open:
        webbrowser.open(url)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
