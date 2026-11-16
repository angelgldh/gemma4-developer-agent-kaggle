# v4b = v4a with temperature 0.2 (single change)

- Parent: v4a (`experiments/variants/v4a`, = `submission/` at tag `v4`). Only `configs/sampling.yaml`
  `temperature: 1.0 -> 0.2` (top_p 0.95, top_k 64, thinking unchanged) and the agent name `swe_agent_v4b`.
- Why: the public configs that score 0.22 on the leaderboard (Patchsmith / Budget-Aware lineage, Apache 2.0, read in
  `denpugovkin/gemma-4-repair-lab-compare-before-you-submit`, Nov 16, 2026) run temperature 0.2; we have always run
  1.0. Several of our failure modes look like sampling noise: the same v4a bundle loaded skills in one E4B run and
  none in the next; malformed tool calls; text-only replies.
- Hypothesis: lower temperature makes 31B follow the routine more consistently (skill loads, script use, verification)
  and reduces malformed calls, without losing the solves.
- Target metric (31B dev24, paired with `v4a_31b_dev24`, same 24 tasks): resolved (counts at >= +3 net), plus skill
  loads per task, `flow_malformed_call` / `edit_tool_mismatch` labels, timeouts and cap hits, mean duration.
- Caveat: one run per arm. With temperature 1.0 the v4a arm itself varies by a few tasks between runs; a small gap is
  noise, and a lower temperature also lowers v4b's run-to-run variation, which is part of what we want.
