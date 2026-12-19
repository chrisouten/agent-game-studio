# Playtest hooks: how a bot and an AI get to play {{GAME_NAME}}

An AI player works because of how the game is built, more than because of the
player script. This file is the contract a new game builds to. The harness
itself is built by tasks, in this order.

## 1. Rules that run headless, by seed (AGENTS.md rule 2)

The harness drives the rules classes directly and never loads a presentation
scene. A run is `(seed, the decisions made)` and nothing else.

## 2. One policy interface for every player decision (AGENTS.md rule 3)

List the decisions a player makes. Each becomes one method on a policy class:

    class_name PlayPolicy extends RefCounted
    ## One method per player decision. `view` is what a player can see at that
    ## moment, `options` the legal choices. Returns the chosen option's id.
    func choose_<decision>(view: Dictionary, options: Array) -> String

- `BotPolicy extends PlayPolicy` is the scripted bot. Write it first. It is the
  balance instrument, and the fallback when the AI's answer is unusable.
- `AiPolicy extends BotPolicy` overrides the decisions worth asking a model
  about, and calls `super` for the rest and on any failure.

The rules ask the policy. For a human, the UI answers the same questions.

## 3. The harness: `run.cmd playtest`

`tools/playtest/Playtest.tscn`, run headless. Arguments after `--`:

    --seed N | --seeds A-B     which runs
    --player bot|ai            which policy
    --model <id> --effort <level>
                               only to override tools/ai_player/ai_player.json
    --ai-feedback fun          ask for notes on decisions and an end-of-run debrief
    --out <dir>                default playtest_reports/<date>_<label>/

Writes, per batch:

- `run_<seed>.json`: outcome, every decision with the options offered, the
  choice and the reason, and an `ai` block (below)
- `ai_work/progress.json`: the AI player's state, saved after every decision,
  so a run that is cut off still has a record
- `summary.md`: one table across the batch

The `ai` block: `model`, `effort`, `calls`, `fallbacks`, `seconds`, `cost_usd`,
`fun_notes` (list of `{where, kind, note}`) and `debrief`
(`overall`, `fun_moments`, `flat_moments`, `meaningful_choices`,
`automatic_choices`, `suggestions` as `{idea, why, size, where}`).
`tools/ai_player/fun_report.py <dir>` renders these as `fun_feedback.md`.

## 4. The bridge to the model: `tools/ai_player/ask_model.py`

One decision per call: `ask_model.py <request.json> <response.json>`, where
the request carries `{system, prompt, schema}` and the answer comes back as one
JSON object that fits the schema. Which model answers, and how it is reached,
is in `tools/ai_player/ai_player.json`: the local Claude Code install
(`claude -p` with no tools, safe mode and no session saved), or any server
with the OpenAI chat completions API, which covers hosted models from other
providers and local ones. The harness passes `model` and `effort` in the
request only when the command line overrides them.

Per decision the game supplies:

- a **prompt** built from what the player can see
- a **schema** for the answer (the option id and a short reason)
- a **legality check**. An illegal or missing answer is asked once more, then
  the bot answers and `fallbacks` goes up by one.

## 5. The AI sees what a player sees

- The system prompt (the "briefing") is generated from the game's data files,
  so it never goes stale. Never hand-write rules text for the AI.
- Never give the AI information or moves a person would not have.

## 6. Reading a batch

A run where `fallbacks` is more than a small share of `calls` describes the
bot, not the AI (a usage limit or a harness bug answered for it). Throw it away.

## If the game is real-time

An AI cannot answer a prompt every frame. Let it make the slow decisions
(loadout, route, plan, a rule list) and have a bot carry them out. If the fun
is mostly moment-to-moment control, the AI playtester will say less, and
`run.cmd shot` screenshots are the fallback.
