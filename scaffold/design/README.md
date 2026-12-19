# Design

Everything here is the designer's. Agents draft and the designer decides.

- `pitch.md`: the one-page pitch the game was started from.
- One folder per design area (for example `combat/`, `economy/`, `art/`), each with:
  - working documents and HTML pages, which are **proposals** until settled
  - `DECISIONS.md`: what the designer has settled, newest last, one entry per
    decision with the date, the choice, and the reason in the designer's words

Only the Design Partner writes here, in a session with the designer, and commits
with `tools/studio/studio_task.py commit -m "..." design/<path>`. The Producer
reads `DECISIONS.md` files to write briefs. Nobody turns a proposal into a task.
