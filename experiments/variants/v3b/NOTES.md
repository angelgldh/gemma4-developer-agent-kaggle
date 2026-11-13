# v3b = v2 + C (tool call every turn) + D (narrow reads) + E (small edits) + syntax check

- Parent: v2 (`submission/` at tag `v2`). v3a was neutral (see tracker), so it is not stacked in.
  Only `prompts/system.md` and the agent name change.
- C, at the top: every reply must be a tool call until `submit_patch`; no text-only plans or summaries.
- D, in Locate: read ~30 lines before to ~60 after a `git grep -n` match; never page through a file; do not re-read a
  range or repeat a command (re-`git grep` the name instead when lost after compaction).
- E, in Edit: first edit by call 10 (was 12); each `edit_file` changes one small block.
- Research addition, in Verify: `python -m py_compile <edited files> &&` in front of the pytest command (no extra call).
- Hypothesis: the v2 E4B time sinks were text-only turns (37 on dev24), long single turns and re-reading after events
  compaction (rich_3061); the 31B sink was over-exploration (5/12 hit the 28-call cap, first edit at calls 15-29).
  Literature (SWE-agent ACI, SWE-Gym) says small models do better with narrow windows and a constrained workflow.
- Target behaviour metrics (vs v2 dev24 = `v2_e4b_dev12_r1` + `v2_e4b_dev24new_r1`): text-only turns (37),
  timeouts (5/24), mean calls before first edit (4.8), empty patches (4). Solve rate counts only at >= +3 net.
- Risk: narrow windows can hide the context an edit needs (more read calls); forcing a tool call every turn can turn
  thinking into pointless `get_status` calls.
