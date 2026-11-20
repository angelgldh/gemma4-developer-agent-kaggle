---
name: step2-reproduce-issue-with-failing-test
description: Use at step 2, right after reading the task and before searching or editing. Write a small test in /tmp that encodes the behaviour the task asks for and confirm it FAILS on the unchanged code; it becomes the acceptance test for your fix. At most 2 attempts.
---

# Step 2: reproduce the issue with a failing test

A fix is only verified against a test that **fails before** the fix and **passes after** it. Write that test first.

## 1. Write the test (plain asserts, no pytest needed)
Write it with `run_command` and a heredoc exactly as below. Never use `write_file` for it: file tools write inside the
repository, so the test would land in your patch instead of /tmp.
```
cat > /tmp/repro_test.py << 'EOF'
from package.module import thing          # exact import path from the repository (git grep -n "def thing")
result = thing(...)                       # the case the task describes
assert result == expected, result         # what the task says SHOULD happen
result2 = thing(...)                      # one more case beyond the task's own example (edge case / variant)
assert result2 == expected2, result2
print("CHECK_OK")
EOF
```
- Assert the **required behaviour**, with the exact names, values and messages from the task.
- Cover every case the task lists, plus one it implies (another input, the async or sibling variant).
- Keep it short and fast (no network, no servers, no sleeps). Use the repo's own objects, not mocks of them.

## 2. Check that it reproduces the issue
`run_skill_script(skill_name="step2-reproduce-issue-with-failing-test", file_path="scripts/repro_gate.py", args=["before"])`
- `status=FAILS_AS_EXPECTED`: reproduced. Keep the test **unchanged** from now on; go to step 3.
- `status=PASSES_ALREADY`: your test does not capture the bug. Change the assertion to what the task asks for.
- `status=TEST_ERROR`: the test crashed before its assertion (import, setup). Fix the test, not the code.
- `decision=NO_REPRO` (after 2 bad attempts, or when 30% of your time is used): **skip the task**: call `submit_patch`
  right away (the NO_REPRO rule in your instructions).

Never edit source code in this step.
