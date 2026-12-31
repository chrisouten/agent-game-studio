# Paddle Rally roadmap

Maintained by the Producer. The designer sets the order and the Producer
keeps this file true to it. Committed with `studio_task.py commit`.

## 0. Standing rules

See `AGENTS.md`. Nothing here overrides it.

## 1. Foundations (the order every new game follows)

1. Core rules, headless and seeded, with tests.
2. `run.cmd playtest` with a scripted bot and run records. This already gives
   balance numbers.
3. The AI player on top: briefing, decision prompts, schemas, fallback
   counting, the fun debrief (docs/playtest_hooks.md).
4. A first playable screen for the designer.

## 2. Next

1. A test for a hit by the right paddle (brief `125-test-right-paddle-hit`,
   queued). It closes a test gap that the report of task 120 names. It needs
   no decision from the designer.
2. How the opponent moves when it is level with the ball. This waits on the
   designer (question set `playtest-opponent`). Nothing is queued for it
   until the answer is in.

## 3. Done

- First to 7 (task `120-first-to-seven`). A match is first to 7 points, and
  the score line shows the target.
