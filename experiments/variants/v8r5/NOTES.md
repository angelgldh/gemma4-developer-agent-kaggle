# v8r5 = show the bug first + before/after diff (ladder session 2, R5)

- Parent: v8 (R0).
- Change (one, "experiment outputs in context"): (a) when the statement has code / a command / an error / a traceback,
  copy it to /tmp/repro.py with one heredoc and run it (`timeout 20`) before the first edit, at most 2 calls; read the
  innermost /workspace frame of a traceback first; (b) after the edit, one command runs the script on the original
  code (`git stash`) and on the patched code and prints `diff before after | head -30`.
- Why: lspecian's handoff study: Gemma solved 3.4% of its hardest tasks alone and 35% when continuing from a strong
  model's experiments (4.4 experiments before the first edit vs Gemma's 1.7); Gemma follows concrete commands it is
  handed far more than instructions to gather facts. ORACLE-SWE: reproduction +26%, stack traces +14% (GPT-4o).
  Our v7 forced probe fired 8/14, showed the bug in 3, 10 vs 9 of 14. The before/after diff is a judgement-free
  experiment output (template, 1 call). Only `run_command` (no run_skill_script array args: parser-hang risk).
- Tasks: issue_examples14 (statements with code examples). Control: v7a's run on the same 14 tasks (Kaggle debug_run
  v9, 2026-11-22: 9/14); weaker than a same-session v8 control (different bundle), chosen to save ~2.5 quota h.
- Pass bar: tasks with a /tmp run before the first edit >= 7/14; tasks with a before/after diff >= 7/14; first
  successful edit not later than v8 on probe8 + 3 calls; new files in patches = 0; solves >= v7a - 1 (8/14).
