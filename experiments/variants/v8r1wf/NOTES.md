# v8r1wf = R1b: side test, write_file kept with a strict rule

- Parent: v8r1. Change: `write_file` back, with "NEVER USE write_file UNLESS THE FIX NEEDS A NEW SOURCE FILE INSIDE
  /workspace"; scratch scripts via heredoc.
- Run only on experiments/task_sets/wf4.txt: 2 tasks whose reference fix adds a file (fastapi_15280, fastapi_14978)
  + 2 that do not (rich_3905, requests_7328).
- Question: does the model use write_file only where a new file is needed, and does it succeed there? If yes on the
  2 new-file tasks and no use on the other 2, write_file can come back in the final bundle; otherwise keep v8r1.
