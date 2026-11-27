# s3r0s
- Parent: s3r0 (ladder session 3 control).
- Change: `max_time_minutes` 15 (ladder ceiling) -> 5, the cap v8 (v8r5s) scored with (0.15). Name swe_agent_s3r0s.
- Hypothesis: s3r0 behaves at least as well as v8r5 at the same cap: in the session 3 ladder it passed its bars,
  was the fastest bundle and kept every mechanism that reached the model (heredoc edits, show-bug repro, visible
  pytest exit code), with only 4 tools (no graph tools, no write_file).
- Target metric: Kaggle score vs v8's 0.15 at the same time cap (no timeout expected: same 5-min, 40-call caps).
- Evidence limit: no direct s3r0 vs v8r5 comparison on the same tasks; this submission is that comparison.
