# v8r5s6
- Parent: v8r5s (submission v8, 5-minute cap, scored 0.15 on 2026-11-26).
- Change: `max_time_minutes` 5 -> 6. Name swe_agent_v8r5s6. Prompt, tools, 40 calls and sampling unchanged.
- Hypothesis: one more minute per task converts tasks that solve between minute 5 and 6 (session 3 ladder: solves
  kept landing after minute 4) without running out of the 12 h budget.
- Time projection for 120 tasks (session 2 durations capped at 6 min, incl. setup): about 6.6 h on v8r5's own tasks,
  9.6-10.2 h on probe8-like tasks. Scored: v3b 8.4 h, v4c 8.7 h; timed out: v8s 10.2-10.9 h, v4a 10.7 h. Real
  timeout risk, chosen by the user on 2026-11-27 over s3r0s at 5 min.
- Target metric: Kaggle score vs v8's 0.15.
