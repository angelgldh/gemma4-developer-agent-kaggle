# v8v = visible test exit code, one verify command (ladder session 2, R4': v2 revived)

- Parent: v8 (R0).
- Change (one): step 3's "run only targeted tests" bullet becomes one copy-paste verify command: ast syntax check of
  the edited files && the nearest test file under `timeout 150`, then `PYTEST_EXIT=$?`, the FAILED/ERROR lines and
  the last 5 lines; a soft rule per exit code (1 = fix your change once, pre-existing check with git stash;
  2/4/5 or env errors = could not run, move on). No gate: submitting while red is allowed.
- Why: v2's visible exit code (v1's `; tail` always showed exit 0) stopped patches breaking 12-63 existing tests on
  E4B and scored 0.15 vs 0.13 (noise-level). v8 inherited "ignore existing tests" from the public recipe and ran a
  test before submitting in only 1/8 probe8 tasks, never syntax-checked. The scorer fails any patch breaking
  PASS_TO_PASS. Most red runs on public tasks are environment failures, hence no hard gate.
- Pass bar (probe8, vs v8): tasks tested after the last edit >= 5/8 (v8: 1/8); mean seconds per task <= 316 * 1.15;
  solves >= 2.
