# v8r2b = R2b: R2 + patch hygiene (ladder session 2)

- Parent: v8r2 (R2: heredoc Python edits; session 1: malformed calls 0.62 -> 0.12, but 4.38 repeat submits per task).
- Change (one, "hygiene"): scratch scripts only in /tmp and nothing created in /workspace except source files the fix
  needs; before submitting `git status --short`, delete stray files, undo test edits; submit once, then "Done" and no
  more tools. R2's "never send a tool call again unchanged" line is removed (review: that rule raised repeats
  0.50 -> 1.87 per run elsewhere).
- Why: in session 1 the model wrote reproduce_*.py into the repo, saw files_changed > 1, deleted and resubmitted
  (up to 25 submits on rich_3905). SWE-agent's review_on_submit and public bundles (honghanhhh v6, davis v19) do this.
- Pass bar (probe8, vs v8r2 and v8): repeat submits per task <= 0.5; new files in patches = 0 on probe8; malformed
  calls per task <= 0.2; solves >= 2 (v8 3 - 1).
