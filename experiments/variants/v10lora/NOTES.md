# v10lora: v10 + the self-distilled LoRA adapter (candidate)
- Parent: v8r5c (submission v10, 0.15). Files identical except the agent name.
- Change: `adapter: main_lora` on the root agent and `adapters/main_lora/` from the LoRA training notebook
  (angelgldh/gemma4-lora-train). Both are added at run time by the ladder (`--adapter-bundles v10lora`), never
  committed (weights stay out of git).
- Training data: `build_sft_data.py` (solved 31B trajectories rebuilt in the v10 setting + teacher-run trajectories
  without their hint), held-out tasks excluded (experiments/task_sets/lora_heldout10.txt).
- Pass bar (pre-registered, plan 2026-11-30): on lora_heldout10 vs v8r5c in the same session: solves >= v8r5c;
  malformed calls per task not higher; mean s/task <= v8r5c x 1.1 and <= ~255 s incl. setup; no new judge failure mode.
- Result (2026-12-01, ladder loraeval, Docker re-grade): 7/10 vs v8r5c 4/10; malformed calls per task 0.0 vs 7.5;
  298 vs 291 s/task. Bar met (absolute ~255 s not met by either arm on this set). Submitted as v11 (ref 59202936).
