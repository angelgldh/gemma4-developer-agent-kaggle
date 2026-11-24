# v8 = R0 of the ladder: the public 0.22 recipe, without telling the model its time

- Source: "LB 0.22 | 3 tweaks, 40 tool calls, no training" (bliverrigpdoge, Kaggle), built on "Budget-Fit Single Agent"
  (verracodeguacas / Wilmer E. Henao). Prompt, sampling and tools copied from that notebook; credit to both authors.
- Changes vs that bundle (ladder design, see experiments/local_eval_harness.md "v8 ladder"):
  1. The time cap is not told: "and 8 minutes" removed from the prompt (budget section) and `get_status` removed
     (it would show the real remaining time). Calls stay announced (40) and the harness countdown is unchanged.
  2. `max_time_minutes` 8 -> 30: a generous ceiling; the notebook snapshots the patch every 30 s, so solves at
     4/6/8/10 min are graded afterwards (the real cap is chosen at the end).
- Kept from the recipe: 40 calls, fast exit ("reply with the single word Done"), issue pinned at the end of the prompt,
  temperature 0.2, thinking 4096, max output 8192, 240 s command timeout, graph tools + write_file attached.
- Role: baseline of every behaviour measure (malformed calls, wasted calls, repeat submits, time per task, first edit).
