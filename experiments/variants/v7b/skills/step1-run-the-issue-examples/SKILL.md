---
name: step1-run-the-issue-examples
description: "Use first, before searching or editing: runs the task's Python example (or one short script you write) on the unchanged code, shows what it prints next to the output the task expects, and lists where the names it uses are defined. Call it again after editing to see the same example on the new code."
---

# Step 1: run the issue's examples

The script runs the experiment for you. First write the task's Python code, copied exactly, to a file:

```
cat > /tmp/issue_example.py << 'EOF'
<the Python code from the task>
EOF
```
Then run it (keep `args` short; never put code inside it):

`run_skill_script(skill_name="step1-run-the-issue-examples", file_path="scripts/issue_probe.py", args={"file": "/tmp/issue_example.py", "expected": "<the expected output, only if the task states it>"})`

It prints:
- **EXPERIMENTS**: the example, run on the current code, with its output or exception and a comparison with
  `expected` (`DIFFERS from the expected output`, `MATCHES ...`).
  `repo frames` are the repository lines a traceback went through: start reading there.
- **LOCATE**: where the names the issue and its examples use are defined (`path:start-end  signature`).
- **MEMO / NEXT**: a one-line summary and the next read.

If the task has no Python code, write ONE short script that shows the behaviour (imports, the call the task
describes, `print(...)` of the result) to the same file and run it the same way, once.

After every edit, re-run all stored experiments on the new code:
`run_skill_script(skill_name="step1-run-the-issue-examples", file_path="scripts/issue_probe.py", args={"after": "yes"})`
It prints BEFORE and AFTER for each one. `now MATCHES the expected output` means your change produces what the issue
asks for; `unchanged` means the edit does not touch what the examples exercise.
