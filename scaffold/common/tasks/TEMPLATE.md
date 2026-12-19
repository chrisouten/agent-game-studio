---
priority: 100         # lower runs first
# depends_on: 100, 105        # task names or number prefixes that must be completed first
# not_before: 2026-11-20T08:20:00Z  # optional: hold the task until this UTC time (e.g. a quota reset)
# timeout_minutes: 120        # art and asset tasks often need more
---

# Task title

The Coder sees ONLY this file plus the repo (including AGENTS.md and
tasks/ROADMAP.md), so include everything it needs.

## Goal
What should exist or work when this task is done.

## Context
Relevant files, systems and conventions, and which earlier tasks this builds on.
Name the designer decision this task carries out (the inbox card or the
`DECISIONS.md` entry), if there is one.

## Requirements
- Specific, testable requirements
- Edge cases to handle

## Out of scope
What the Coder should NOT touch.

## Verification
{{ENGINE:brief_verification}}

## Designer checks
What the designer should try by hand, if anything (copied into the report).
