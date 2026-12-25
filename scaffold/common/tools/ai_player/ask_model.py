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
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULTS_FILE = HERE / "ai_player.json"
BUILT_IN = {"backend": "claude-cli", "model": "sonnet", "effort": "medium", "timeout_s": 300}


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
    out["cost_usd"] = float(data.get("total_cost_usd") or 0.0)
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


def main():
    req_path, resp_path = sys.argv[1], sys.argv[2]
    with open(req_path, encoding="utf-8") as f:
        req = settings(json.load(f))
    resp = {"ok": False, "answer": None, "error": "", "attempts": 0,
            "duration_ms": 0, "cost_usd": 0.0, "model": "", "usage": {}}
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
        if "answer" in out:
            resp["ok"] = True
            resp["answer"] = out["answer"]
            resp["error"] = ""
            break
        resp["error"] = out.get("error", "unknown error")
    with open(resp_path, "w", encoding="utf-8") as f:
        json.dump(resp, f)


if __name__ == "__main__":
    main()
