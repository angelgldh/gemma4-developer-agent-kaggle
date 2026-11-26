# s3r3 = R3: R2 + contract and examples (ladder session 3)

- Parent: s3r2.
- Change (one, "fix guidance"): a CONTRACT block (NAMES, CASES incl. empty/None/boundary, OUT OF SCOPE, PROPOSED FIX)
  appended to /tmp/notes.md in the same call as the cases; rules: read the closest test before the edit, start from
  the issue's proposed fix, `git show` one similar commit, narrow instead of delete; worked examples E1-E3 (made-up
  repos); fixloop PLAYBOOK=True (one hint matched to the failure). Carries C1, C2, C8, C11.
- Why: judge labels on 108 failed runs: fix too narrow / too broad / invented names; the closest test was read before
  the edit in 9/218 runs; git history used in 4/218.
- Pass bar (vs s3r2): judge fix-quality labels (fix_incomplete, fix_broke_existing, invented names) down by >= 2;
  contract written in >= 6/8 tasks; solves >= s3r2 - 1. System prompt <= 3.5k tokens.
