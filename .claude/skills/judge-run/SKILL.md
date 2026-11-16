---
name: judge-run
description: Label why each task of an agent run failed, with Claude as the judge (failure-mode codebook), and summarise the result. Use when the user asks to judge, label or categorise the failures of a run (local E4B run or Kaggle 31B debug run), or runs /judge-run <run> [options].
---

# /judge-run <run> [options]

Runs `src/llm_judge/judge_traces.py` on one or more run folders, then summarises `analysis/failure_modes.md`.

## Steps

1. **Check the run folder.** It must contain `summary.csv` (local runs) or `debug_out/summary.csv` (Kaggle debug runs)
   and `results/traces/`. For a Kaggle run, check that `<run>/regraded/summary.csv` exists. If it doesn't, tell the
   user the grades will come from Kaggle's own grading (which under-counts public tasks), and suggest
   `grade_patches.py` first.
2. **Never set or pass `ANTHROPIC_API_KEY`.** The script refuses to start if it is set. If it refuses, stop and tell
   the user; do not work around it.
3. **Run the judge** (from the repo root, `.venv`):
   ```bash
   .venv/bin/python src/llm_judge/judge_traces.py <run> [--tasks id1,id2] [--escalate] [--force] [--dry-run]
   ```
   - Pass through any options the user gave. Cached judgements are reused; `--force` re-judges.
   - Several runs can be given at once. Run in the background when there are more than ~15 tasks.
4. **Summarise** `<run>/analysis/failure_modes.md` for the user:
   - resolved / judged counts;
   - the top primary labels and phases among unresolved tasks;
   - the `fixable_by` split (which lever: prompt, skill, sub_agent, budget, lora, not_fixable);
   - any errors or fact conflicts, with the affected task ids.
   Keep it short and plain. Name tasks only as examples.
5. **Comparing two runs:** when the user names a baseline, also run
   `.venv/bin/python src/llm_judge/judge_traces.py --compare <baseline> <run>`, then report the label deltas. With
   temperature 1.0, one or two tasks moving is noise.

## Rules

- OOD-45 runs (`--source ood45` tasks, e.g. `*_ood45*`) are held out: report their labels, but never use them to design
  agent changes.
- The judge sees reference patches and hidden tests. Use its labels for general changes only (prompt, skills,
  budgets), never for task-specific hints.
- Outputs stay under `data/`; nothing to commit.
