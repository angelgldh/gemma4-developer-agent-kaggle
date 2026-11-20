# v5-skip = v5 with a literal skip when nothing reproduces (single change)

- Parent: v5. Only the NO_REPRO rule changes: v5 makes one budgeted best-effort edit; v5-skip submits immediately
  (empty patch), like the K Prize winner's "no test reproduced the issue -> SKIP".
- Why: here a skipped task scores 0 (no penalty for wrong patches, unlike the K Prize), so skipping only pays if the
  time it saves matters (lower mean time per task -> room for a larger time cap) and if v5's fallback rarely solves
  NO_REPRO tasks anyway.
- Decision metric (E4B dev24, paired with v5): resolved among NO_REPRO tasks in v5 (if ~0, skipping is free) and the
  mean time per task saved.
