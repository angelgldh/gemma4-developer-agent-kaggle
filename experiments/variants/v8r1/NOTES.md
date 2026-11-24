# v8r1 = R1: tool trim

- Parent: v8 (R0).
- Change (one): remove the 3 graph tools and `write_file`; one prompt line: files and scratch scripts via a
  `run_command` heredoc. The graph-tools "do not use" line goes too.
- Why (31B traces, 124 runs / 4,016 calls): graph tools used 1 time in 4,016 (~360 tokens of descriptions in every
  call); `write_file` failed 97 of 99 calls (writes to /tmp are blocked: "path traversal"), 0.4-1.0 wasted calls and
  7-22 s per task; the 2 successes were a stripped test file and a stray file in the repo.
- Pass bar (pre-registered, probe8, vs v8): 0 write_file / graph calls; mean s/task and wasted calls not higher;
  solves >= v8 - 1. Use check: scratch scripts written with the heredoc.
