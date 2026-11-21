---
name: step5-review-patch-and-submit
description: Use at step 5, last, right before submit_patch. Runs one check script that lists what your patch changes and flags stray files, test or config edits, binary files, syntax errors and empty patches, then submit.
---

# Step 5: review the patch, then submit

## 1. Check the patch (one call)
`run_skill_script(skill_name="step5-review-patch-and-submit", file_path="scripts/check_patch.py")`

Everything in the repo's working tree is your patch, including new untracked files. The script prints the changed
files and flags:
- **UNTRACKED**: a new file (scratch script, output, core dump). Delete it with `rm path` unless the task needs it.
- **BINARY**: a binary file in the patch can make it fail to apply. Restore or delete it.
- **TEST FILE** / **RUNNER CONFIG**: these edits are discarded before grading. Revert them
  (`git checkout -- path`); your fix must work without them.
- **SYNTAX**: fix the file before submitting.
- **EMPTY**: you have not changed any source file yet. Make your best minimal edit first.
- **LARGE**: look for reformatting or files you did not mean to change.

## 2. Fix what it flags, then submit
After fixing, run the script once more if you have time. Then call `submit_patch` and reply with one line saying
what you changed.

If time is nearly out (check `get_status`), skip the second check: run `git status --short`, delete files you
created by mistake, and call `submit_patch`. Submitting a sensible partial fix is better than running out of time.
