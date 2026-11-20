# v4c = v4b fitted to the 12 h time budget

- Parent: v4b (`experiments/variants/v4b`: v4a routine + skills, temperature 0.2). Purpose: a candidate that keeps
  v4's behaviour wins (0 empty patches, patch check, skills used in 20-22/24 tasks) without timing out.
- Why: v4 (= v4a) timed out on the scorer at ~321 s/task on our 31B bench (10.7 h projected); v3 at ~252 s/task
  (8.4 h) finished. v4b runs ~311 s/task. Rule: bench mean <= ~250 s/task.
- Changes (all aimed at time):
  - `configs/sampling.yaml`: `thinking_budget 4096 -> 2048` (forum ablation: timeouts 10 -> 2 at equal solves;
    removing thinking entirely halved solves, so not lower).
  - `eval_config.yaml`: `max_tool_calls 60 -> 40`, `max_time_minutes 7 -> 6` (caps the tail; v4a median 370 s).
  - Graph tools removed (used in 1/48 v4a/v4b runs; declaring them adds a help section to every turn's prompt). Step-2
    skill renamed `step2-locate-code-with-grep-and-outline`, graph text removed.
  - Agent name `swe_agent_v4c`. Prompt, other skills and scripts unchanged.
- Target metric (31B dev24, Kaggle, paired with `v4b_31b_dev24` 13/24 and `v3b_31b_dev24` 11/24):
  1. **Bench mean <= ~250 s/task** (projected <= ~8.4 h / 120 tasks). This is the pass/fail gate for submitting.
  2. Resolved not below ~11/24 (v3b level); timeouts and cap hits; skill use; judge failure modes.
- Risk: less thinking and a shorter cap can cost the long multi-step tasks (borderline httpx_3672, rich_4070).
