# v8r2 = R2: safe edits

- Parent: v8r1 (R1).
- Change (one): every source edit through `run_command` + a quoted-heredoc Python replace that asserts the old text
  occurs once (example in the prompt); never resend a failed call unchanged. `edit_file` stays attached (fallback).
- Why: 187 of 495 `edit_file` calls (38%) were malformed in our 31B traces (a long string swallows the next parameter:
  `new_string: "...\n`,old_string:"`), 3.0 per task in v3b / v4c; 0 of 1,544 `run_command` calls slipped (one parameter).
- Pass bar (probe8, vs v8r1): malformed edit calls per task <= 0.3; wasted-call share lower; solves >= v8r1 - 1.
  Use check: share of edits made with the heredoc; assert failures (wrong old text) reported separately.
