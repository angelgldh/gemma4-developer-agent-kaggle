# v8r5c
- Parent: v8r5s6 (submission v9, 6-minute cap, 0.15; v8 at 5 min also 0.15).
- Change (one): the "show the bug first" step uses the s3r1c cases template: each case states the expected value
  and prints `CASE label: expected .., got .. -> PASS/FAIL` (exceptions with the line they were raised at); one added
  sentence makes the expected value mandatory. The before/after `git stash` diff runs the cases instead of repro.py.
  Everything else (prompt, tools incl. graph tools and write_file, 40 calls, 6 min, sampling) is v9.
- Evidence (ladder session 3, 31B): cases with an expected value printed FAIL before the edit and the next edit turned
  them to PASS (fastapi_9425 in s3r1c and s3r2, fastapi_14616 in s3r1c; all solved). Repros that only print values
  were rewritten 4-12 times before the first edit. 31B wrote the template in 5 of 7 s3r1c tasks.
- Risk: s3r1c as a whole scored 2/6 on the ladder (it also carried other changes); variance is large on 8 tasks.
- Target metric: Kaggle score vs 0.15 (v8, v9). Time: same caps as v9, which finished.
