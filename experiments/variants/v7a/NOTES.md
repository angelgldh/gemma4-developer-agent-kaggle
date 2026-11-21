# v7a = v4c made time- and parser-safe (baseline for v7)

- Parent: v4c (single agent, five-step routine with step skills; 40 calls; thinking 2048; temperature 0.2).
- Changes (safety only, no new behaviour):
  1. `max_time_minutes` 6 -> 5: worst case 120 x (5 min + ~40 s setup) = 11.3 h < 12 h (v4c: exactly 12 h at the cap).
  2. Script arguments as an object of plain strings (`args={"path": "..."}` -> `--path ...`), never a list: the gold
     write-up "What Moves a Gemma 4 Coding Agent?" measured vLLM gemma4 parser hangs on list arguments (21.5% of
     perturbed skill calls), one hang stalls the whole submission. Our 31B traces show no stall (24 list calls of
     1,772), so this is insurance. Scripts accept `--path` (positional kept). One prompt line on the call shape.
  3. Prompt time line adjusted to the 5-min cap.
- Hypothesis: same solves as v4c (within noise), guaranteed to fit 12 h.
- Target metric: 31B dev24 mean <= ~250 s/task and solves >= v4c - 2 (11/24); it is the control for v7.
