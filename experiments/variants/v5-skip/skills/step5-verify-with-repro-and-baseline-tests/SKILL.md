---
name: step5-verify-with-repro-and-baseline-tests
description: "Use at step 5, after your edit and before submitting. Verify with evidence: the step-2 reproduction test must now pass and the existing tests that passed before the edit must still pass. At most 2 repair rounds."
---

# Step 5: verify the change with evidence

Two checks, both decisive. A passing test that never ran your changed code proves nothing.

## 1. The reproduction test must pass now
`run_skill_script(skill_name="step2-reproduce-issue-with-failing-test", file_path="scripts/repro_gate.py", args=["after"])`
- `status=FIXED`: good.
- `status=STILL_FAILS`: read the assertion output; your change is incomplete or wrong. Fix the **code**, never the
  test (it was confirmed to capture the bug in step 2).
- `reproduced=no` (NO_REPRO task): this check proves nothing; rely on check 2 and a quick `py_compile`.

## 2. No regressions in existing tests
`run_skill_script(skill_name="step5-verify-with-repro-and-baseline-tests", file_path="scripts/p2p_baseline.py", args=["check"])`
- `P2P_CHECK new_failures=0`: good.
- `new_failures=K`: your change broke tests that passed before. Fix the change, unless the task explicitly changes
  the behaviour those tests check.
- `P2P_UNAVAILABLE` / `P2P_TIMEOUT` / no baseline: rely on check 1.

## 3. Repair, at most 2 rounds
If a check fails: correct the change (back to step 4), then rerun **both** checks. After 2 rounds, or when 85% of
your time is used, stop: keep the best state you reached (repro FIXED beats no regressions beats neither; if your
last change made things worse, undo it with `git checkout -- path`) and go to step 6.

## Other tests
If the baseline script found no related test, `run_skill_script(... file_path="scripts/find_related_tests.py",
args=["path/you/edited.py"])` lists candidates; run one with
`python -m pytest tests/test_x.py -x -q > /tmp/out.txt 2>&1; echo "PYTEST_EXIT=$?"; tail -n 40 /tmp/out.txt`.

## Done when
Repro FIXED and no new failures (or the time rule says stop). Call `get_status`, then load
`step6-review-patch-and-submit`.
