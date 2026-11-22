# v7 = v7a + a forced first step that runs the issue's own examples (experiment results shown, not asked for)

- Parent: v7a (v4c + flat object script arguments + 5-min cap).
- Change (one): new skill `step1-run-the-issue-examples` (`scripts/issue_probe.py`). The first tool call passes the
  problem statement verbatim; the script runs up to 3 Python examples from it on the unchanged code (fenced python /
  pycon / unlabeled Python, >>> sessions), compares each with the output block the issue shows after it (expected or
  reported), turns repo traceback frames into locations, and lists where the names the issue uses are defined. No
  example: it still locates and offers one model-written experiment (`args={"code": ...}`). After an edit,
  `args={"after": "yes"}` re-runs every stored experiment (BEFORE vs AFTER). State in `.git/v7_probe/` (never in the patch).
- Source: Moving Failures Around (gold write-up): Gemma solved 3.4% of hard tasks alone vs 35% when handed a strong
  model's experiment results; an opt-in probe tool was used 2/46, so the experiment is run by the script, judgement-free.
- Coverage: runnable examples in 14/129 public statements (dev24: 3), 30/45 OOD-45 statements (format count only).
- Hypothesis: more solves on tasks whose issue has a runnable example (the bug and its location are shown at call 1);
  neutral elsewhere (one extra call).
- Pre-registered pass bar (probe session v7a vs v7 on experiments/task_sets/issue_examples14.txt, 31B):
  v7 solves >= v7a + 2, the step fires (ISSUE_PROBE marker) on >= 12/14 tasks, no extra timeouts. Otherwise: drop or
  rework. Use check: tasks where the first call is issue_probe; ISSUE_PROBE_AFTER after an edit.
- Risks: the long `issue` string argument (delimiter slips, rejected calls: measure); issue code that hangs (15 s per
  example, 40 s total).
- Deviation after the E4B smoke (2026-11-21, planned fallback): passing the whole statement as `issue` failed (E4B
  passed only the title once and could not emit the call at all on a long PR-template statement). The first call now
  passes the issue's Python code (`code`, copied) and optionally `expected` (the output the task says it should give);
  no code -> one short model-written script. The script keeps `issue` for offline scoring (check_probe).
- Result (probe session 2026-11-22, 31B, issue_examples14): v7 10/14 vs v7a 9/14; step fired 8/14 (5 malformed
  calls: long code in nested args loses file_path/skill_name). Pass bar not met -> rework (v7b: example written to
  /tmp via run_command, probe called with a short file argument).
