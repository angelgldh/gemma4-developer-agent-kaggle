# v5 = v4c with a tests-first routine (K Prize 1st place / Agentless adapted to one agent)

- Parent: v4c (submission v5: thinking 2048, 40 calls, 6 min, temperature 0.2, step skills). Budgets unchanged.
- Idea (K Prize winner, Agentless 1.5): generate a fail-to-pass test first and keep it only if it fails on the original
  code; keep the existing passing tests (P2P) as a baseline; accept a fix only if the repro passes and no P2P breaks.
- Changes:
  - New step 2 skill `step2-reproduce-issue-with-failing-test` + `scripts/repro_gate.py` (before: must fail with an
    AssertionError; 2 bad attempts -> `decision=NO_REPRO`; after: FIXED / STILL_FAILS).
  - Locate skill (now step 3) ends with `p2p_baseline.py save <target file>` on the unchanged code.
  - Verify skill (now step 5) = repro `after` + `p2p_baseline.py check`, at most 2 repair rounds.
  - Prompt rewritten as 6 steps with time checkpoints as fractions of the budget from `get_status`
    (30% reproduce done, 60% first edit, 85% stop repairing) and the NO_REPRO rule.
  - **NO_REPRO policy: budgeted fallback** (one minimal edit within ~1/4 of the time left, py_compile + baseline
    check if time, then submit). Twin `v5-skip` changes only this to a literal skip.
- Hypothesis: a test that encodes the full requested behaviour turns `fix_incomplete` failures into fixes or into
  visible red tests the agent repairs; P2P catches `fix_broke_existing`.
- Target metrics (E4B dev24 vs v4c E4B; later 31B): resolved; tasks with a valid repro (failed before, fixed after);
  NO_REPRO rate and resolved among NO_REPRO; P2P regressions caught; judge `fix_incomplete`; mean time per task
  (31B bench rule <= ~250 s/task).
