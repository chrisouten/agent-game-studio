"""One decision for the AI playtest player (the game's AiPolicy; docs/playtest_hooks.md).

    python ask_model.py <request.json> <response.json>

The request carries {system, prompt, schema} and may carry {backend, model,
effort, timeout_s}. Whatever it leaves out comes from ai_player.json beside
this script, so a game changes its playtest model in one place. The response
file gets:

    {"ok": bool, "answer": {...} | null, "error": str, "attempts": int,
     "duration_ms": int, "cost_usd": float, "model": str, "usage": {...}}

`answer` is one JSON object that fits the request's schema. One retry on a
failed or unparseable call. Standard library only.

Backends (the "backend" key):

  claude-cli   The local Claude Code install (`claude -p`). Uses the logged-in
               account rather than an API key. No tools, no project context
               (--safe-mode skips the project's instruction files, hooks,
               plugins and MCP), nothing saved to the session list.
               "claude" in the request or ai_player.json names the executable
               if it is not on PATH.

  openai-compatible
               Any server that speaks the OpenAI chat completions API with
               JSON-schema structured output: OpenAI, a gateway, or a local
               model server such as Ollama or LM Studio. "base_url" in
               ai_player.json (or STUDIO_AI_BASE_URL) is the address that
               /chat/completions is added to. For most servers it ends in /v1.
               The key is read from the environment variable
               named by "api_key_env" (default STUDIO_AI_API_KEY) and is never
               written anywhere; a local server needs none. "effort" is sent
               as reasoning_effort only when "send_effort" is true, because
               not every server accepts it. cost_usd is 0: these servers do
               not report a price.

Every call also adds one line to the game's record of its playtest model
calls, <the repo's .git folder>/studio/playtest-calls.jsonl. A playtest runs
from its own checkout, and every checkout of a repo shares that one folder,
so the record is in one place and can never be committed. A line holds the
time, the name `studio_task.py lock-run` gave the run, the backend, the
model, whether an answer came back, the attempts, the seconds, the cost
where the model reported one, and the tokens where it reported those. It
holds nothing of the prompt or the answer. The model's name is the server's
own word for it, cut to its last part in case that is a file's path. The
kit's inbox page and tools/runner/usage.py add the lines up. A line that
cannot be written never fails a call.
"""
import errno
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:  # for the turns writers of the record take. A Python with neither writes without taking one.
    import msvcrt
except ImportError:
    msvcrt = None
    try:
        import fcntl
    except ImportError:
        fcntl = None

HERE = Path(__file__).resolve().parent
DEFAULTS_FILE = HERE / "ai_player.json"
BUILT_IN = {"backend": "claude-cli", "model": "sonnet", "effort": "medium", "timeout_s": 300}
RECORD = Path("studio") / "playtest-calls.jsonl"


def settings(req):
    """The request's own fields, then ai_player.json, then the built-in defaults."""
    try:
        file = json.loads(DEFAULTS_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        file = {}
    out = dict(BUILT_IN)
    out.update({k: v for k, v in file.items() if not k.startswith("_") and v not in ("", None)})
    out.update({k: v for k, v in req.items() if v not in ("", None)})
    return out


# ------------------------------------------------------------------ claude-cli
def _claude_command(req):
    exe = req.get("claude") or shutil.which("claude") or "claude"
    cmd = [exe, "-p",
           "--model", req["model"],
           "--tools", "",
           "--safe-mode",
           "--no-session-persistence",
           "--output-format", "json",
           "--json-schema", json.dumps(req["schema"]),
           "--system-prompt", req.get("system", "")]
    if req.get("effort"):
        cmd += ["--effort", req["effort"]]
    return cmd


def call_claude_cli(req):
    started = time.time()
    proc = subprocess.run(_claude_command(req), input=req["prompt"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          timeout=float(req["timeout_s"]))
    out = {"duration_ms": int((time.time() - started) * 1000)}
    if proc.returncode != 0:
        out["error"] = "claude exited %d: %s" % (proc.returncode, (proc.stderr or proc.stdout)[-400:])
        return out
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        out["error"] = "unparseable claude output: " + proc.stdout[-400:]
        return out
    cost = data.get("total_cost_usd")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost > 0:
        # Left out when Claude Code names no cost, so the record can say "not known". A cost of 0 is read as
        # no cost too, because no call is free. Nobody has seen Claude Code report a 0.
        out["cost_usd"] = float(cost)
    out["usage"] = data.get("usage", {})
    models = list((data.get("modelUsage") or {}).keys())
    out["model"] = models[0] if models else ""
    answer = data.get("structured_output")
    if data.get("is_error") or not isinstance(answer, dict):
        out["error"] = "no structured answer: " + str(data.get("result", ""))[-400:]
        return out
    out["answer"] = answer
    return out


# ----------------------------------------------------------- openai-compatible
def call_openai_compatible(req):
    base = str(req.get("base_url") or os.environ.get("STUDIO_AI_BASE_URL", "")).rstrip("/")
    if not base:
        return {"error": 'no server address: set "base_url" in ai_player.json or STUDIO_AI_BASE_URL'}
    key = os.environ.get(str(req.get("api_key_env") or "STUDIO_AI_API_KEY"), "").strip()
    body = {
        "model": req["model"],
        "messages": [{"role": "system", "content": req.get("system", "")},
                     {"role": "user", "content": req["prompt"]}],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "answer", "schema": req["schema"], "strict": True}},
    }
    if req.get("effort") and req.get("send_effort"):
        body["reasoning_effort"] = req["effort"]
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    started = time.time()
    out = {}
    try:
        http = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode("utf-8"),
                                      headers=headers)
        with urllib.request.urlopen(http, timeout=float(req["timeout_s"])) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        out["error"] = "the model server answered %d: %s" % (e.code, e.read().decode("utf-8", "replace")[-400:])
    except (urllib.error.URLError, OSError) as e:
        out["error"] = "could not reach the model server: %s" % e
    except ValueError:
        out["error"] = "the model server's reply was not JSON"
    out["duration_ms"] = int((time.time() - started) * 1000)
    if "error" in out:
        return out
    out["usage"] = data.get("usage") or {}
    out["model"] = str(data.get("model") or req["model"])
    try:
        text = data["choices"][0]["message"]["content"]
        answer = json.loads(text)
    except (KeyError, IndexError, TypeError, ValueError):
        out["error"] = "no structured answer: " + json.dumps(data)[-400:]
        return out
    if not isinstance(answer, dict):
        out["error"] = "the answer was not a JSON object: " + str(text)[-400:]
        return out
    out["answer"] = answer
    return out


BACKENDS = {"claude-cli": call_claude_cli, "openai-compatible": call_openai_compatible}


# ------------------------------------------------------------------ the record
def git_folder(repo):
    """The .git folder that every checkout of the repo shares, or None when
    `repo` is not the top of a checkout. In a worktree .git is a file that
    names the worktree's own folder, and "commondir" in there names the one
    they share. tools/runner/usage.py in the kit finds it the same way."""
    dot = Path(repo) / ".git"
    if dot.is_dir():
        return dot
    try:
        text = dot.read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return None
    if not text.startswith("gitdir:"):
        return None
    own = Path(repo) / text[len("gitdir:"):].strip()  # an absolute path stands on its own here
    try:
        return (own / (own / "commondir").read_text(encoding="utf-8").strip()).resolve()
    except (OSError, ValueError):
        return own if own.is_dir() else None


def calls_log():
    """Where this game's record is, or None when this script is not at
    tools/ai_player/ of a checkout, as it is not in the kit's own scaffold."""
    folder = git_folder(HERE.parent.parent)
    return folder / RECORD if folder else None


def tokens(usage):
    """(tokens in, tokens out) from one reply's usage, in the words of either
    backend. None for a side the reply did not count."""
    if not isinstance(usage, dict):
        return None, None

    def count(*keys):
        found = [usage[k] for k in keys if isinstance(usage.get(k), int) and not isinstance(usage[k], bool) and usage[k] >= 0]
        return sum(found) if found else None
    if "prompt_tokens" in usage or "completion_tokens" in usage:
        return count("prompt_tokens"), count("completion_tokens")
    return count("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"), count("output_tokens")


def _plain(text, last_part=False):
    """Text fit for one field of the record: printable, and 100 characters at
    most. `last_part` keeps what follows the last slash: a local server may
    name a model by its file's path, and a path can name a person."""
    text = "".join(c for c in str(text or "") if c.isprintable())
    if last_part:
        text = text.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return text[:100]


def _append(path, text):
    """Add one line to the record. Two calls can write at the same moment,
    and on Windows one append can then land on top of another. So the
    writers take turns on a lock file beside the record. A turn takes about
    a thousandth of a second. One that gets none within a quarter of a
    second writes anyway, and so does one on a drive that has no locks: a
    line that may be lost is better than a decision that waits."""
    lock = None
    try:
        if msvcrt or fcntl:
            lock = os.open(str(path) + ".lock", os.O_RDWR | os.O_CREAT, 0o644)
        for _ in range(25 if lock is not None else 0):
            try:
                if msvcrt:
                    os.lseek(lock, 0, os.SEEK_SET)
                    msvcrt.locking(lock, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as e:
                if e.errno not in (errno.EACCES, errno.EAGAIN):  # not "another writer has it": waiting will not help
                    break
                time.sleep(0.01)
    except OSError:
        pass
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
    finally:
        if lock is not None:
            os.close(lock)  # closing it gives the turn up


def record(req, resp, spent, seconds):
    """Add this call's line to the game's record. It never raises: a record
    that cannot be written is no reason to fail a decision."""
    try:
        path = calls_log()
        if path is None or not resp["attempts"]:
            return
        line = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "run": _plain(os.environ.get("STUDIO_LOCK_RUN")), "backend": _plain(req.get("backend")),
                "model": _plain(resp["model"] or req.get("model"), last_part=True), "ok": bool(resp["ok"]),
                "attempts": resp["attempts"], "seconds": round(seconds, 1),
                "cost_usd": None if spent["cost"] is None else round(spent["cost"], 6),
                "tokens_in": spent["in"], "tokens_out": spent["out"]}
        path.parent.mkdir(parents=True, exist_ok=True)
        _append(path, json.dumps(line) + "\n")
    except Exception:
        pass


def main():
    req_path, resp_path = sys.argv[1], sys.argv[2]
    with open(req_path, encoding="utf-8") as f:
        req = settings(json.load(f))
    resp = {"ok": False, "answer": None, "error": "", "attempts": 0,
            "duration_ms": 0, "cost_usd": 0.0, "model": "", "usage": {}}
    started = time.time()
    spent = {"cost": None, "in": None, "out": None}  # None until an attempt reports one
    call = BACKENDS.get(req["backend"])
    for attempt in (1, 2):
        if call is None:
            resp["error"] = 'unknown backend "%s"; it must be one of: %s' % (req["backend"], ", ".join(BACKENDS))
            break
        resp["attempts"] = attempt
        try:
            out = call(req)
        except subprocess.TimeoutExpired:
            out = {"error": "timed out after %ss" % req["timeout_s"]}
        except OSError as e:
            out = {"error": "could not start the model: %s" % e}
        resp["duration_ms"] += int(out.get("duration_ms", 0))
        resp["cost_usd"] += float(out.get("cost_usd", 0.0))
        resp["model"] = out.get("model", resp["model"])
        resp["usage"] = out.get("usage", resp["usage"])
        for key, said in zip(("cost", "in", "out"), (out.get("cost_usd"),) + tokens(out.get("usage"))):
            if said is not None:
                spent[key] = (spent[key] or 0) + said
        if "answer" in out:
            resp["ok"] = True
            resp["answer"] = out["answer"]
            resp["error"] = ""
            break
        resp["error"] = out.get("error", "unknown error")
    with open(resp_path, "w", encoding="utf-8") as f:
        json.dump(resp, f)
    record(req, resp, spent, time.time() - started)


if __name__ == "__main__":
    main()
