---
name: step1-run-the-issue-examples
description: "Use first, before searching or editing: runs the Python examples written in the issue on the unchanged code, shows what they print next to what the issue says, and lists where the names they use are defined. Call it again after editing to see the same examples on the new code."
---

# Step 1: run the issue's examples

The script does the experiment for you. Pass it the problem statement exactly as written (copy it; do not summarise):

`run_skill_script(skill_name="step1-run-the-issue-examples", file_path="scripts/issue_probe.py", args={"issue": "<the problem statement, verbatim>"})`

It prints:
- **EXPERIMENTS**: each Python example of the issue, run on the current code, with its output or exception and
  a comparison with the output the issue shows (`DIFFERS from the expected output`, `the problem reproduces`, ...).
  `repo frames` are the repository lines a traceback went through: start reading there.
- **LOCATE**: where the names the issue and its examples use are defined (`path:start-end  signature`).
- **MEMO / NEXT**: a one-line summary and the next read.

If the issue has no runnable example, write ONE small script that shows the behaviour (imports, the call the issue
describes, `print(...)` of the result) and run it once:
`run_skill_script(skill_name="step1-run-the-issue-examples", file_path="scripts/issue_probe.py", args={"code": "<your script>"})`

After every edit, re-run all stored experiments on the new code:
`run_skill_script(skill_name="step1-run-the-issue-examples", file_path="scripts/issue_probe.py", args={"after": "yes"})`
It prints BEFORE and AFTER for each one. `now MATCHES the expected output` means your change produces what the issue
asks for; `unchanged` means the edit does not touch what the examples exercise.
