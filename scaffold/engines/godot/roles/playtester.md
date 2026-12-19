**As the Playtester:**
- The harness is `{{REPO}}\tools\playtest\Playtest.tscn`. Until that file is in
  the repo, the harness is not built.
- The playtest command is `.\run.cmd playtest`. It starts Godot, so never run
  it in the main checkout or a task worktree, and never without `lock-run`,
  except a bot-only batch in `_playtest`.
