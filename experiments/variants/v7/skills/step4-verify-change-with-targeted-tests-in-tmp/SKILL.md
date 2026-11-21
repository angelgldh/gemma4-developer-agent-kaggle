---
name: step4-verify-change-with-targeted-tests-in-tmp
description: Use at step 4, after your edit and before submitting. How to check the change really works with a small script in /tmp and the existing tests that exercise the edited file, and what to do when a test fails.
---

# Step 4: verify the change

A test that passes but never runs your changed code proves nothing. Verify the **behaviour the task asks for**.

## 1. Check the new behaviour with a script in /tmp
Write it with `run_command` (file tools cannot write outside the repo), then run it:
```
cat > /tmp/check.py << 'EOF'
from package.module import thing      # the code you changed
result = thing(...)                   # the case described in the task
print("RESULT:", repr(result))
assert result == expected, result     # what the task says should happen
print("CHECK_OK")
EOF
python /tmp/check.py
```
Use the exact inputs, names and expected values from the task. `CHECK_OK` must print.

## 2. Run the existing tests that exercise the edited file
Find them (one call; they are ranked by how directly they test your file):
`run_skill_script(skill_name="step4-verify-change-with-targeted-tests-in-tmp", file_path="scripts/find_related_tests.py", args={"path": "path/you/edited.py"})`
Run the command it prints, or this template with the best files:
`python -m pytest tests/test_x.py -x -q > /tmp/out.txt 2>&1; echo "PYTEST_EXIT=$?"; tail -n 40 /tmp/out.txt`
- `PYTEST_EXIT=0`: all passed. Any other value: something failed or could not run.
- `PYTEST_EXIT=5`: no tests were collected: your command tested nothing.
- `PYTEST_EXIT=2` or `4`: tests could not run (collection or usage error): read the error, fix the command.
- One test: `python -m pytest "tests/test_x.py::test_name" -x -q`.
- Async tests need the repo's own markers and fixtures: copy how nearby tests are written. Reuse the repo's fixtures
  instead of building your own client or server. Never run the whole suite, never `pip install`.

## 3. If anything is red
- Read the failure: `grep -E "FAILED|ERROR|Error|assert" /tmp/out.txt | head -20`.
- If your change caused it: fix the change (back to step 3), or revert it (`git checkout -- path`) and try the
  next most likely fix. **Never submit while a test fails because of your change**, unless the task explicitly
  changes the behaviour that test checks.
- Unsure whether it failed before your change? `git stash; <same pytest command>; git stash pop`.

## Done when
The /tmp check prints `CHECK_OK` and the related tests pass (or the only failures existed before your change). Call
`get_status` (free), then load `step5-review-patch-and-submit`.
