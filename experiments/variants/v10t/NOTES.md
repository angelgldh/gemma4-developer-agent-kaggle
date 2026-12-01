# v10t: teacher bundle for LoRA self-distillation (never submitted)
- Parent: v8r5c (submission v10, 0.15). Files identical except the agent name.
- Difference at run time only: the ladder (`build_ladder.py --hint-bundles v10t`) sets each task's hints_text to the
  task's public hint plus a privileged one (`utils/teacher_hints.py`: files the reference fix changes, test functions
  the hidden test patch adds). The harness shows it as `## Hints:` and in `{hints?}`.
- Use: solved trajectories are rebuilt without the hint by `build_sft_data.py` (and dropped if they cite it), then
  used to train the v10 LoRA adapter. Task set: experiments/task_sets/lora_teacher40.txt (never-run and
  never-solved calibrated public tasks, excluding the held-out lora_heldout10).
- Plan: ~/.claude/plans (LoRA last dance, approved 2026-11-30).
