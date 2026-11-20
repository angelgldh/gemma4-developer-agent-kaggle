# v6 = two candidate fixes and a test-based pick (K Prize 1st place / Agentless pipeline, declarative)

- Parent: v5 (tests-first routine; budgets of v4c: thinking 2048, 40 calls, 6 min, temperature 0.2; NO_REPRO = fallback).
- Structure (root `SequentialAgent`):
  1. `analyst`: read, reproduce (`/tmp/repro_test.py`, gate before), locate every place, save the P2P baseline;
     edits nothing; `output_key: analysis` (REPRO / TEST / TARGETS / BASELINE / PLAN). Skips itself if `{analysis?}`
     is set (a harness nudge re-runs the whole pipeline).
  2. `fixers` (`ParallelAgent`): `fixer_minimal` (smallest change) and `fixer_broad` (every call site / twin) write
     SEARCH/REPLACE candidates to `/tmp/cand_<name>.sr`; read-only tools, `include_contents: none`.
  3. `selector`: `candidates.py try minimal broad` (apply in /workspace, repro + P2P, reset), `pick`, fallback edit if
     none applies, `check_patch.py`, always `submit_patch`.
- Mirrors the winner: tests that reproduce first; candidates selected by "fixes the repro, breaks no P2P"; Agentless's
  multi-sample repair reduced to 2 candidates (vLLM batches the parallel fixers on Kaggle; local Ollama serialises).
- NO_REPRO: candidates are still proposed; the pick falls back to P2P and diff size.
- Target metrics (E4B dev24 vs v4c and v5; later 31B): resolved; pick statistics (which candidate wins, how often
  `broad` beats `minimal`, how often none applies); `fix_incomplete` labels; mean time per task.
- Risks: handoff loss between agents; time (three stages in 6 min); SEARCH blocks that do not match.
