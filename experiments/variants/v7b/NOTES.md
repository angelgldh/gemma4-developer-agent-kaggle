# v7b = v7 with a safe call shape for the experiment step

- Parent: v7 (v7a + forced first step that runs the issue's example; 5-min cap, 40 calls).
- Change (one): the example is written with `run_command` (heredoc to /tmp/issue_example.py, one flat string) and the
  probe is called with a short `args={"file": "/tmp/issue_example.py", "expected": ...}`. v7 put the copied code
  inside `args`: 5/14 first calls came out malformed on 31B (file_path / skill_name lost), so the step fired on 8/14.
- Hypothesis: the step fires on >= 12/14 tasks; then its effect on solves can be read.
- Pass bar (probe session on issue_examples14, 31B, vs v7a's 9/14 from 2026-11-22): step fires >= 12/14 and
  solves >= 11/14 (v7a + 2), no extra timeouts. Cross-session comparison: noisier than a paired A/B.
