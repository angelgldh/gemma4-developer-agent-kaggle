# v8t2 = thinking 2048 (ladder session 2)

- Parent: v8 (R0).
- Change (one): `thinking_budget` 4096 -> 2048 in configs/sampling.yaml. Prompt, tools and limits unchanged.
- Why: four independent studies on 31B: equal solves with less thinking (mobassir 2048: timeouts 10 -> 2 per run,
  8% faster; Zavdi 1024: 48 vs 48, long thoughts 63 -> 3; Same Tasks 384 vs 1024: 11 vs 10; lspecian's late
  leaderboard agents used 1024 or 512). Shorter turns also slow context growth.
- Pass bar (probe8, vs v8): mean seconds per task -10% or more; long turns per task lower; solves >= 2.
