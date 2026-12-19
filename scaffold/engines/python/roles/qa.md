**As QA:**
- A skipped test checks nothing. The test runner fails it, and so do you.
- Nothing under `game\core\` reads input, prints, looks at the clock or uses
  the global `random` module. All randomness is from `SeededRng`.
- The test command is `.\run.cmd test`, run in the worktree.
