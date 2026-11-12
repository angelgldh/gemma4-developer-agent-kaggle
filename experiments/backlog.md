# Backlog

Order agreed on 2026-11-12: **experiments first, then the refactor below.** Do not start these until the user says
the experiment phase is paused.

## Refactor / maintainability (from the r/ClaudeAI "messy architecture" thread)

Context: the code is still small (~1,600 lines, 10 scripts), so rules now are cheaper than cleanup later.

- [ ] **Architecture rules in `.claude/CLAUDE.md`** (specific, checkable):
  - `src/utils/` = plain Python for `.venv`, never imports swegemma/Docker; `src/local_eval/` = anything touching the
    harness, run with `data/local_eval/venv`.
  - Harness monkeypatches live only in `sandbox_patches.py`, numbered and explained.
  - One entry-point script per job; code used by two scripts goes in one shared module, never copied.
  - Outputs only under `data/`; every run writes `run_info.json`.
  - Every new script has a usage docstring and a README line; extend an existing script before adding one.
  - Experiments: one change per version; every version gets a tracker entry and a git tag.
- [ ] **Automated guardrails** (rules that fail instead of prose that decays):
  - pre-commit hook that rejects anything under `data/` and things that look like keys/tokens;
  - `src/check.sh`: `ruff`, `package.py --check-only`, and a self-check that every swegemma function
    `sandbox_patches.py` wraps still exists (a harness upgrade must fail loudly, not grade wrong silently).
- [ ] **Cleanup pass**: move the `EvalConfig`/`Evaluator` setup duplicated in `run_local.py`, `calibrate.py` and
  `grade_patches.py` into one shared helper; then run `/simplify` over `src/`.
- [ ] **One job per document**: README = how to use; `.claude/CLAUDE.md` = rules + pointers;
  `.claude/competition-notes.md` = competition facts; `local_eval_harness.md` = harness design + status;
  `submissions_tracker.md` = results + learnings per version. Remove the duplicated learnings between the tracker
  and the harness plan.

Habits to keep meanwhile (no work needed): plan mode with an approved file list for anything bigger than one
script (e.g. OOD-45 source); focused reviews (fidelity, leakage) instead of "review everything".
