# v4a = v3b + 60-call cap + staged routine carried by skills + graph tools

- Parent: v3b (`experiments/variants/v3b`, = `submission/` at tag `v3`). A bundle of four changes (user's choice);
  each has its own metric below, so the judge and the behaviour metrics give partial attribution.

## Changes
1. **Budget:** `eval_config.yaml` `max_tool_calls: 28 -> 60` (time stays 7 min, turns 80, command timeout 240 s).
   Why: 31B runs out of calls, not time: 18 of 67 31B tasks hit the 28-call cap after a mean of 322 s of 420 s;
   5 of those still resolved; `budget_call_cap` is the top secondary label for v3b 31B (7/13 failures).
2. **Prompt:** `prompts/system.md` rewritten as a five-step routine (2.8k chars, v3b 4.3k): step 1 (read the task,
   3-line checklist) inline; steps 2-5 each say "load skill `<exact name>`"; every reply is a tool call; time rule
   (`get_status` at each step change; at ~70% of the time stop exploring); `git status --short` before submit.
3. **Skills** (`skills/`, one per step, names start with the step so the model can match them):
   - `step2-locate-code-with-grep-and-graph-tools` + `scripts/outline_file.py` (classes and functions with line
     ranges, one call instead of paging a file)
   - `step3-make-minimal-safe-edit` (edit mechanics against failed/malformed calls; "keep contracts")
   - `step4-verify-change-with-targeted-tests-in-tmp` + `scripts/find_related_tests.py` (ranks the test files that
     import or use the edited module; on rich_2943 it ranks the hidden test's file first)
   - `step5-review-patch-and-submit` + `scripts/check_patch.py` (stray/binary/test/config files, syntax, empty)
4. **Tools:** `get_code_neighbors`, `search_similar_code`, `get_code_subgraph` added (output capped at 5k chars in
   swegemma 0.2.11). Second in the locate order, after `git grep`; no graph data for OOD-45 (fallback in the skill).

## Hypotheses and target metrics (vs `v3b_31b_dev24`, 31B dev24, 11/24 local re-grade)
- Solve rate counts at >= +3 net (14/24 or more).
- Budget: cap hits 9/24 -> near 0; timeouts may rise. Projected 120-task total must stay under ~10 h.
- Routine adherence: tasks that loaded each skill; first edit time; `run_skill_script` use.
- Verification: fewer `verify_irrelevant_tests` / `verify_ignored_failure` labels (judge).
- Edit mechanics: fewer `edit_tool_mismatch` / `flow_malformed_call` labels; patch flags (stray files) at 0.
- Graph tools: how often used, and whether they appear in resolved tasks' locate steps.

## Risks
- On-demand skills may not be loaded (skill-usage metrics show it). If rare, move the most useful content into the
  prompt.
- Skill scripts run in the sandbox from a temp dir; they find the repo via `$PWD` (tested both ways, plus a local
  smoke run). Whether `run_skill_script` counts against the 60 calls is measured in the smoke run.
