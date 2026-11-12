# v3a = v2 + A (mirror the closest existing feature) + B (required behaviour check)

- Parent: v2 (`submission/` at tag `v2`). Only `prompts/system.md` and the agent name change.
- A, in Locate: find the most similar existing option/parameter/setting/message with `git grep -n` and implement the
  new one in the same place and way.
- B, in Verify: the /tmp behaviour script is now required ("existing tests only show you broke nothing"); fix the code
  if it does not show the expected result.
- Hypothesis: fewer "right file, wrong meaning/place" failures (rich_3675 TTY_COMPATIBLE went into no_color instead of
  is_terminal next to FORCE_COLOR) and fewer "verified" but wrong patches.
- Target behaviour metrics: tasks with a /tmp check (v2: 0/24 expected), files ok / wrong-file count; solve rate
  counts only at >= +3 net on dev24.
- Risk: one or two extra calls per task (budget 28; v2 E4B mean ~10).
