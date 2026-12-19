**As QA:**
- `min_checks` in each test's `TestUtil.begin` matches the checks the suite runs.
- Rules classes have no scene or node dependencies, and all randomness is
  from `SeededRng`.
- The test command is `.\run.cmd test`, run in the worktree.
