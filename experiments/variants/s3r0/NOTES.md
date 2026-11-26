# s3r0 = R0: the stacked prompt baseline (ladder session 3)

- Parent: v8r2b (heredoc edits, one clean submit) + v8v (verify command with PYTEST_EXIT) + v8r5 (show the bug in /tmp
  first, before/after diff), merged with no new wording, plus one line: re-read at most 40 lines right before each
  edit (C7). Carries s3a, C5, C6, C7 (`experiments/session3_notebook.md`).
- Tools: run_command, read_file, edit_file, submit_patch. No skills. Eval: 40 calls, 15 min ladder ceiling, 240 s.
- Why: the three session 2 keeps were never run together; this is the in-session control for R1c-R3.
- Pass bar (s3mix8): repeat submits per task ~0; tested after the last edit >= 5/8; solves >= 3/8 (guard).
- Design: `experiments/reports/Session 3 implementation design.md` §7.
