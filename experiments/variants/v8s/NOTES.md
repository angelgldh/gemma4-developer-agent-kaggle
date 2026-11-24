# v8s = v8 with the real 8-minute cap (leaderboard submission, 2026-11-24)

- Parent: v8 (ladder R0; best of ladder session 1 at 3/8 on probe8).
- Change: `max_time_minutes` 30 -> 8 in eval_config.yaml. Nothing else (time still not told to the model, no get_status).
- Why: session 1 snapshots show every v8 solve in the patch by minute 8, none after; the 30-min ceiling only adds
  timeout risk on ~120 tasks in 12 h (v4 and v6 timed out). The public recipe it comes from uses 8 min.
- Hypothesis: scores in the 0.15-0.22 band (LB noise about +-2 tasks) and finishes inside 12 h.
- Target metric: leaderboard score; anchor for the ladder (does our copy of the recipe match the public 0.22?).
- Credit: see experiments/variants/v8/NOTES.md (bliverrigpdoge; verracodeguacas / Wilmer E. Henao).
