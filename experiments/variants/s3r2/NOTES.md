# s3r2 = R2: R1 + budget controller (ladder session 3)

- Parent: s3r1.
- Change (one, "computed NEXT"): fixloop flags CLOCK=True, NEXT_RULES=True: every output starts with ELAPSED / SCRIPT
  CALLS and ends with a NEXT line (submit when every case passes and no NEW failure; stop repairing after 2 rounds or
  7 min; low promise after 4 min with no case ever failing); one prompt line "do what NEXT says". Carries C3, C9.
- Why: runs that reach 30+ calls are 45% of runs and solve 33% (vs 60-69% below); v8r5's solves all landed by
  minute 4; the scorer times out on the mean time, not the cap.
- Pass bar (vs s3r1, on tasks where fixloop ran): mean agent seconds <= s3r1 x 0.8; NEXT obeyed >= 70%; seconds after
  the first passing verify down; solves >= s3r1 - 1. Thresholds tuned later offline on the snapshots only.
