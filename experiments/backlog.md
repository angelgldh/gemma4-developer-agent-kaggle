# Backlog

2026-11-12: the refactor below was done first (Phase 1 of the approved plan), before the experiment phases.

## Refactor / maintainability (from the r/ClaudeAI "messy architecture" thread)

Context: the code is still small (~1,600 lines, 10 scripts), so rules now are cheaper than cleanup later.

- [x] **Architecture rules in `.claude/CLAUDE.md`** (specific, checkable):
  - `src/utils/` = plain Python for `.venv`, never imports swegemma/Docker; `src/local_eval/` = anything touching the
    harness, run with `data/local_eval/venv`.
  - Harness monkeypatches live only in `sandbox_patches.py`, numbered and explained.
  - One entry-point script per job; code used by two scripts goes in one shared module, never copied.
  - Outputs only under `data/`; every run writes `run_info.json`.
  - Every new script has a usage docstring and a README line; extend an existing script before adding one.
  - Experiments: one change per version; every version gets a tracker entry and a git tag.
- [x] **Automated guardrails** (rules that fail instead of prose that decays):
  - pre-commit hook that rejects anything under `data/` and things that look like keys/tokens;
  - `src/check.sh`: `ruff`, `package.py --check-only`, and a self-check that every swegemma function
    `sandbox_patches.py` wraps still exists (a harness upgrade must fail loudly, not grade wrong silently).
- [x] **Cleanup pass**: move the `EvalConfig`/`Evaluator` setup duplicated in `run_local.py`, `calibrate.py` and
  `grade_patches.py` into one shared helper; then run `/simplify` over `src/`.
- [x] **One job per document**: README = how to use; `.claude/CLAUDE.md` = rules + pointers;
  `.claude/competition-notes.md` = competition facts; `local_eval_harness.md` = harness design + status;
  `submissions_tracker.md` = results + learnings per version. Remove the duplicated learnings between the tracker
  and the harness plan.

Habits to keep meanwhile (no work needed): plan mode with an approved file list for anything bigger than one
script (e.g. OOD-45 source); focused reviews (fidelity, leakage) instead of "review everything".

## Agent / evaluation (2026-11-14)

- [ ] **Stray files end up in the patch.** `submit_patch` includes untracked files in `/workspace`: in
  `v2_e4b_ood45_r1`, a pytest segfault left a `core` dump, the patch hit 10 MB and `git apply` failed
  (great_tables_872/873). The crash is local (ARM Docker; 31B on Kaggle ran the same tests fine), but any stray
  scratch file would do the same on the scorer. Candidate v3c step: `git status --short` before `submit_patch` and
  delete untracked files the task did not ask for.
- [ ] **Local great_tables crashes.** pytest segfaults in the local (ARM) container, which probably explains 9/12
  great_tables tasks failing OOD-45 calibration. Try an x86 image (`--platform linux/amd64`) before trusting local
  great_tables results.
- [ ] **OOD-45 is near the 31B ceiling.** v2 31B resolves 28/31 calibrated OOD-45 tasks (Kaggle grading) vs 0.15 on
  the leaderboard; it can catch regressions but barely separates variants at 31B. Look for a harder held-out cut
  (bare-title statements, like the public set) before relying on it for 31B decisions.

- Ladder notebook: health-check the model server between task runs and restart it when it stops answering (session 3
  lost 7 of 40 task runs to a hang, each burning the 15-minute ceiling).
- Skill-script interface (if scripts return): strip quotes inside the script, accept a missing or wrong subcommand,
  grep each word of a phrase; show the call as a copy-ready line without quoted placeholders. 31B quoted every
  argument on its first call in session 3.
