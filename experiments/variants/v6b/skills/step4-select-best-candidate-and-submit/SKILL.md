---
name: step4-select-best-candidate-and-submit
description: Selector, last. Test each candidate fix against the reproduction test and the existing-test baseline, apply the one the evidence supports, review the patch and always call submit_patch.
---

# Select the best candidate, review, submit

## 1. Try the candidates (one call)
`run_skill_script(skill_name="step4-select-best-candidate-and-submit", file_path="scripts/candidates.py", args=["try", "minimal", "broad"])`
One line per candidate: `applied` (did its SEARCH text match), `repro` (FIXED = the reproduction test passes),
`p2p_new` (existing tests it breaks; `-` = unknown). /workspace is reset after each try.

## 2. Apply the best (one call)
`... file_path="scripts/candidates.py", args=["pick"]`
Order: applies > repro FIXED > fewest new failures > smallest change.
- `PICKED name=none`: no candidate applies. Make the minimal edit yourself with `edit_file` (re-read the exact lines
  first; copy `old_string` verbatim), then `python -m py_compile path/file.py`.
- If the picked candidate does not show `repro FIXED` and time allows (more than 30% left), one repair round: read the
  reproduction output (`python /tmp/repro_test.py`), correct the code with `edit_file`, rerun it once.

## 3. Review the patch (one call)
`... file_path="scripts/check_patch.py"` and fix what it flags: delete stray untracked files (`rm path`), revert edits
to tests or test configuration (`git checkout -- path`), fix syntax errors.

## 4. Submit
Call `submit_patch`, then reply with one line. Always submit, even if the evidence is weak: a sensible fix that you
submit beats none.
