# v6b = v6 with a 4-minute task cap (time-safe fallback)

- Parent: v6 (analyst -> 2 parallel fixers -> selector; 40 calls, thinking 2048, temperature 0.2).
- Change (one): `eval_config.yaml` `max_time_minutes` 6 -> 4. Nothing else (root agent renamed `swe_pipeline_v6b`).
- Why: the scorer's limit is 12 h for ~120 tasks. With a 6-min cap the worst case (every task at the cap, ~40 s setup
  each) is ~13.3 h; with 4 min it is ~9.3 h, so the run cannot time out even if every task uses its full budget.
  The prompts' time rules are fractions of the budget read from `get_status`, so they scale with the cap.
- Hypothesis: a score at all (v4 and possibly v4c timed out); likely fewer solves than an unbounded v6 on hard tasks.
- Target metric: completes within 12 h on the leaderboard; public score vs v3 (0.13) / v2 (0.15).
- Built 2026-11-21 as the overnight fallback: submitted only if the pending v4c submission timed out.
