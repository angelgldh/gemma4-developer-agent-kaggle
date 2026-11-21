# Git History as a Gym (M. Idris bin Yacoob, Kaggle paper track, Oct 20 2026)

Primary source: the write-up text pasted by the user into `data/write_ups/raw/writeup2.md`, cited below as [WU]. The Kaggle URL in its citation block is https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319. WebFetch of Kaggle pages returns only the title (the pages are rendered with JS), so every number below comes from the paste. Author: MUHAMMED IDRIS BIN YACOOB (Kaggle `muhammedidris28`). Licence of the write-up: CC BY 4.0. Code and data: Apache 2.0, and each snapshot keeps its project's licence [WU].

Note on the paste: three figures are unrendered placeholders ("UPLOAD IMAGE HERE: paper/figures/figb1_plateau.png", "figb3_practice.png" and "figb2_training.png"). So the per-project mining funnel (Figure 2) and the per-task plateau grid (Figure 1) are **missing**. Only their captions and the in-text numbers are available.

[WU]: https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319

## Q1. Task construction: sources, mining, verification, offline environment, survival counts

### Takeaway
The author mined first-parent commit histories of 8 projects whose packages ship preinstalled in the sandbox. That gave 909 candidates and 784 that were run. Validation used the official verifier: the reference fix must pass and the empty patch must fail. 366 tasks survived (47%), from 7 projects, because Requests yielded none. Each surviving task is a history-free `git archive` snapshot, and its issue was written by Gemma 4 12B without access to the fix.

### Cited Findings
- **Projects mined (8):** Click, Jinja, MarkupSafe, Rich, FastAPI, Typer, SQLModel, Requests. All are "projects whose packages are preinstalled in the sandbox." The walk follows the **first-parent history** [WU].
- **Qualifying commit:** changes 1–4 source files (at most 200 lines) and at least one test file. Excluded: documentation and infrastructure commits, and "any commit that fixes a public competition task" (a decontamination step) [WU].
- **Candidates:** 909 [WU].
- **Snapshots:** each base commit is exported with `git archive` into a fresh repo with a single commit, "so the agent cannot read the future fix from history." Documentation and image folders are dropped [WU].
- **Sandbox repairs** (taken from the author's first write-up [15]): "stand-ins for two test-only libraries missing from the sandbox, a stand-in for one early runtime dependency of Rich, and a root symlink for projects with a src/ layout, without which the tests import the preinstalled release instead of the repository's code" [WU].
- **Validation:** runs on Kaggle's **free CPU machines**. The official verifier runs each task twice: with the reference fix (must pass) and with an empty patch (must fail). FastAPI fixes from before 2022 are skipped because their tests need the Pydantic v1 API [WU].
- **Funnel:** 909 candidates, then 784 run (the gap is presumably mostly the pre-2022 FastAPI skips; the paste does not break it down). **366 valid (47%)**. "The reference fix fails in 333, mostly because older code meets the sandbox's newer libraries, and the empty patch passes in 85, where the added tests do not detect the bug." Requests contributes none [WU]. (333 + 85 + 366 = 784, consistent.)
- **Issue writing:** Gemma 4 12B runs on a 24 GB laptop "through an exact conversion of the competition's 4-bit weights to MLX." It writes each issue from the commit subject, the failing test output and the test changes, covering the wrong behaviour, the expected behaviour and a minimal reproduction. It "never sees the source fix." A filter rejects issues that mention tests, commits or the changed files. 11 tasks keep their commit message instead [WU].
- **Final composition:** Click 158, Rich 117, Typer 34, Jinja 32, FastAPI 16, SQLModel 7, MarkupSafe 2. Dated 2018–2026, 54 of them from 2026. The median fix changes 1 file and 18 lines (90th percentile 70). 113 tasks change 2–4 files. Issues have a median of 164 words [WU].
- **Format:** "Tasks use the harness's own format, so an evaluation notebook runs them by pointing at the dataset." Every commit is public, and the Rich and FastAPI tasks "match the GitHub commits file for file outside the dropped folders" [WU].
- **Limitation stated by the author:** "Two projects supply 75% of the practice tasks, and all are libraries whose packages the sandbox ships, while the hidden tasks come from private repositories. Issues are written by a model from tests, not by users" [WU].

### Inferences
- The overlap with our dev data matters. Rich (117 tasks) and FastAPI (16) are two of our 4 public repos, although public-task fixes were excluded. Click, Jinja, Typer, SQLModel and MarkupSafe are new repos for us, so they are closer to an out-of-distribution signal than our 129 tasks are.
- The issue-from-tests approach can leak hints (failing test output goes into the issue writer). The filter removes explicit mentions of tests and files, but the issues may still be more precise than real user issues.

### Gaps
- Time per task (mining, validation or issue writing) is not given. The only figure is "free CPU machines."
- The per-project funnel from Figure 2 is missing from the paste (image placeholder).
- The prompt for the 12B issue writer and the MLX conversion details are not in the paste.

## Q2. What the author measured with the tasks and the dev sets

### Takeaway
The author used a solvable-only paired protocol (McNemar's exact test) on 46 solvable dev tasks and on 66 held-out practice tasks (Jinja + Typer). Very different designs land on one plateau (17–20 of 46). On 66 held-out tasks only differences of about 4 or more tasks count as signal. The leaderboard ordered the bundles differently from the held-out set.

### Cited Findings
- **Splits:** of 129 public tasks (FastAPI, Rich, Requests, HTTPX), the official verifier passes the reference fix for 71 in the participants' sandbox. These are split into dev (23), dev2 (23) and a held-out set (25). All runs use the official harness on Kaggle 4×L4, one task at a time unless stated. Paired comparisons use McNemar's exact test [WU].
- **Plateau:** v17 (localization-first solver) resolves 20 of 46 and v19 (strongest public recipe) 19, with 18 in common (p = 1.0). v18 (solver in an isolated sub-agent) resolves 18. "Planners, tool restrictions and review panels never beat a single solver." In Figure 1, 14 tasks fall to every design and 22 to none [WU].
- **Table 1** (dev 23 / dev2 23 / leaderboard): v11 locator+coder, thinking 1,024: 6 / – / 0.12. v14 one solver, locate first, thinking 256: 8 / – / –. v15 thinking off: 4. v17: 7 / 13 / 0.17, 0.13. v18: 8 / 10 / 0.15. v18b (4 tasks at once): 7 / 10. v19: 8 / 11 / 0.18. v24 (temp 1.0, top-k 64): – / – / 0.24. v25 (40-call cap, 4 at once): 7 / 12 / 0.15 [WU].
- **Run-to-run variance:** "Three runs of near-identical agents resolved 20, 18 and 17 of the 46; picking the best of three would gain about 25%" [WU].
- **Agreement predicts correctness:** "A patch that overlaps at least 80% with another run's patch for the same task resolves 75% of the time, a dissimilar one 24%" [WU].
- **Sample size:** "A 46-task set therefore cannot separate designs that differ by two or three tasks." The 95% CI of a resolve rate narrows "from about ±14 points on 46 development tasks to ±5" on 366 tasks. On the 66 held-out tasks, "differences of fewer than about four tasks are noise" [WU].
- **Practice baseline:** one v25 attempt per task resolved 173 of 366 (47%): Click 75/158, Rich 56/117, Jinja 19/32, Typer 14/34, FastAPI 5/16, SQLModel 3/7, MarkupSafe 1/2. Failure taxonomy of the 193 failures: 68 changed the right file but incorrectly, 55 changed other files, 43 changed only some of the needed files, 27 returned no patch. One-file fixes resolve 57%, multi-file 26% [WU].
- **Table 3** (66 held-out Jinja + Typer tasks, 4 at a time, 12-min cap; v25 = 33; columns: resolved, only-v25 / only-run, p, leaderboard):
  - v24 (call cap 28 instead of 40): 23, 12/2, p = 0.013, LB 0.24
  - v27 (self-trained adapter 1): 23, 10/0, p = 0.002, LB 0.15
  - v29 (self-trained adapter 2): 27, 10/4, p = 0.18, LB time limit
  - v30 (prompt: name every file to change, check `git diff --stat`): 33, 5/5, p = 1.0, LB 0.17
  - v31 (thinking budget 2,048, 120 s command limit): 33, 5/5, p = 1.0
  - v32 (prompt: think briefly; 60-call cap): 31, 7/5, p = 0.77
  - v35 (no native write_file tool): 25, 10/2, p = 0.039, LB 0.17
  - v37 (existing-test context helper and probe): 28, 8/3, p = 0.23, LB time limit [WU]
- "No change beat v25, and three were worse. The leaderboard ordered the same bundles differently: its best score (v24) belongs to a bundle that resolves 10 fewer held-out tasks" [WU].

### Inferences
- Their dev numbers are bimodal too (14 always solved, 22 never, out of 46). That matches what we see, so small prompt deltas are unmeasurable on dev-sized sets.
- 12-minute cap, 4-at-once runs on the held-out set differ from scorer conditions (6 min/task budget). Rankings could shift under the real budget. The author's own v29 and v37 bundles hit the scorer's time limit even though they ran fine on the held-out set.

### Gaps
- The author reports no direct correlation coefficient between practice-task resolution and leaderboard score, only the qualitative "ordered differently."
- Each held-out comparison is one run per bundle. The run-to-run variance on the 66-task set itself is not measured.

## Q3. "Why the leaderboard cannot rank agents": statistics and numbers

### Takeaway
The leaderboard has 58 public tasks (1 task = 0.017). Identical bundles vary by up to 6 tasks. Kaggle shows each team's best run. 58 of the 129 public-style tasks are unsolvable in the sandbox, which dilutes differences by 45%.

### Cited Findings
- The displayed scores imply **58 public leaderboard tasks**, "so one task moves the score by 0.017." This comes from ref [7], D. Gluzdov's notebook "Gemma 4: Public Agent Ideas and Evidence", after D. Hafshar's leaderboard analysis [WU].
- **Repeat runs:** identical files solved 8–11 tasks in seven runs of one public bundle and 7–13 in five runs of another [7]. The author's own unchanged archive scored 10, then 8 [WU].
- "Kaggle shows each team's best run, so a top score of 0.24 (14 tasks) is consistent with agents whose mean is near 10" [WU].
- **Unsolvable dilution:** "On all 129 public tasks, a difference between agents shrinks by 45%, because no agent can resolve the 58 tasks whose reference fix fails or passes unpatched. In 410 attempts by 15 agent runs, none of them was ever resolved" [15] [WU].
- **Public ablation** (ref [8], A. Thakur, Kaggle discussion 746250): about 30 settings on all 129 tasks. Temperature, top-p, thinking budgets of 2,048–6,144 and an empty system prompt "moved results by at most three tasks." Thinking off: 23 vs 48 of 129. 25 instead of 50 calls cost 14 of 129 tasks [WU].
- **Leaderboard vs held-out inversions:** v25 scored 9/58 on the leaderboard against 14 for v24 (28-call cap), yet on 66 held-out tasks v25 resolved 33 against 23 (12 only v25, 2 only v24) [WU].
- Google's recommended sampling (temp 1.0, top-k 64 vs 0.2) scored 14 vs 11 of 58 on the leaderboard "though in a single run" [WU].

### Inferences
- This lines up with our own estimate of noise (about 1–2 tasks between identical submissions). The author's data suggests the spread can be larger (up to 6). With 2 final submissions, choosing them by leaderboard score is close to random among plateau designs.

### Gaps
- The paste does not say whether 58 is exactly half of the about 120 hidden tasks, or how the private split behaves. Both are inferred from displayed scores.

## Q4. What limits the agent (harness findings relevant to our bundle)

### Takeaway
The binding constraints are the time and call budget and a silent ADK compaction at 14,336 tokens that drops the issue text and all tool results. Agent structure does not matter much.

### Cited Findings
- **Silent compaction:** "once a prompt exceeds 14,336 tokens, the model summarizes all events except the last five ... The summarizer receives only text parts, so the verbatim issue and every tool result (all code read so far) are dropped." In one 40-task run, 38 tasks were compacted, first at a median of 114 s, and each compaction cost 19 s (10% of the run) [WU].
- Avoiding compaction via a sub-agent wrapped as an ADK AgentTool cut compactions from 65 to 0 and mean task time from 263 s to 252 s. But it resolved 18 vs 20 and "overflowed the 32k context in five tasks" [WU].
- **Cost model:** a model step costs "0.29 s plus 3.04 s per 100 output tokens; prompt length is nearly free thanks to prefix caching" [WU].
- The public recipe (28 calls, 8 min) averages 296 s/task, against the 360 s that 120 tasks in 12 h allow. In 21 of 46 tasks it ran out of budget and only 2 of those were resolved. 12 hit the call cap (7 within 5 min) and 9 the time cap. "Reading and searching take two thirds of the counted calls." In call-capped failures the first edit came at step 18–30 [WU].
- **Hidden call cap trick:** the hard call cap is raised to 40 while the prompt still announces 28, so "only the cut-off tasks get more room" (v25) [WU].
- **Thinking:** off halves resolution (4 vs 8 of 23) [WU].
- **Instruction hierarchy:** the harness task message ("fix the issue") outranks the system instruction. A locator told to search once and stop went on to fix the issue in 16–35 of 40 tasks. "Instructions that add a step are followed; instructions that withhold the goal are not, so pipelines of specialized agents collapse into one solver" [WU].
- Gemma 4 12B (allowed since Oct 11, twice as fast) resolved 9 of 46 against 19 [WU].

### Inferences
- If our bundle relies on sub-agent hand-offs (for example a locator that must stop), this predicts they collapse into a single solver. The compaction finding means anything important (the issue, located file paths) must be restated in text parts or kept in the last 5 events.

### Gaps
- Which ADK config knob enables the compaction, and whether a submission can change it, is not stated beyond "the scorer enables ADK's event compaction."

## Q5. Training on its own fixes (and on teacher trajectories): method, data, compute, results

### Takeaway
LoRA on layers 30–59, trained from the unquantized QAT checkpoint on a free Kaggle TPU v5e-8 (open JAX trainer, gemma4-swe-kit). Teacher distillation (2,461 trajectories) cut dev resolution from 18 to 13 (or 9 with actions-only loss). Rejection-sampling self-training on 140 of Gemma's own successes (211 windows) cut held-out resolution from 33 to 23 or 27, even though validation loss went down.

### Cited Findings
- **Hardware:** the 4-bit serving model cannot be trained on free 24 GB GPUs ("the quantized layers decompress to dense bf16 and leave no room for activations"). Kaggle's free **TPU v5e-8** can train "from the unquantized QAT checkpoint with an open JAX trainer [9]". [9] is github.com/damsolanke/gemma4-swe-kit [WU].
- All adapters are **LoRA on layers 30–59**, trained on windows "rendered exactly as the scorer's requests" [WU].
- **Teacher distillation:** 2,461 successful SWE-smith trajectories by Claude and GPT-4o teachers [10, 11], replayed through this harness's tools. Two epochs took 2.4 h. Validation loss went 0.73 to 0.18. Resolved 13 vs control 18 of 46 (control = same prompt, no adapter). Output fell from 7,986 to 4,791 tokens/task, the median first edit moved from 89 s to 27 s, the model wrote `reproduce.py` at the repo root like the teachers, and 20 tasks exhausted the 28-call budget [WU].
- **Actions-only loss** (thoughts kept as context, unmasked from loss): 1,800 tokens/task, no edit in 23 tasks, 9 resolved (p = 0.01). "Every trained token rewards acting at once, and nothing anchors the thinking. Students that reason before acting learn best from traces in their own words [13, 14]" [WU].
- **Self-training (rejection-sampling fine-tuning, as in SWE-Gym [5]):** v25 ran once on every practice task, 4 at a time with a 12-min cap, with a recorder saving each model request and response. Gemma 4's chat template keeps the reasoning of assistant turns after the last user message, so "each uncompacted stretch of a conversation is one window" with all assistant turns (thoughts + tool calls) trained [WU].
- **Data:** Jinja and Typer (66 tasks) held out entirely. The other 5 projects gave **140 resolved attempts** and **211 training windows** of up to 12,288 tokens [WU].
- **Adapter 1:** rank 32 on query and output projections, 2 epochs, 26 min TPU, val loss 0.262 to 0.221 [WU].
- **Adapter 2:** rank 16 adding the down projection, 8,192-token windows, 1 epoch, LR 5e-5, 22 min TPU, val loss 0.338 to 0.274 [WU].
- **Results (66 held-out):** v25 33. Adapter 1: 23 (lost 10, gained 0, exact McNemar p = 0.002). Adapter 2: 27 (lost 10, gained 4, p = 0.18). "Traces stayed fluent, with slightly less work per task (28.6 calls against 30.5)." Leaderboard: adapter 1 scored 0.15 (same as v25), and adapter 2 "exceeded the scorer's time limit and received no score" [WU].
- SWE-Gym reports the same failure: a 32B model went from 15.3% to 8.7% on SWE-bench Lite under self-improvement [5] [WU].
- **Stated limitation:** "140 successes are a small training set, and we could not test whether an adapter trained on unquantized weights loses accuracy when served on the 4-bit model" [WU].
- **Table 2** (46 dev, resolved / output tokens): v19 19 / 8,329; control 18 / 7,986; teacher distill (all output) 13 / 4,791; actions only 9 / 1,800; Gemma 4 12B 9 / 14,037 [WU].

### Inferences
- This is strong independent evidence for our "no LoRA for now" recommendation. Two distillation recipes and two self-training recipes all hurt or failed to help, and adapter 2 also broke the time limit. The untested QAT-to-4-bit serving mismatch is an extra unquantified risk.
- Compute is small (22–26 min of TPU per adapter, plus one practice pass at 12 min cap × 366 / 4 parallel), so the barrier is not quota. It is that the result was negative.

### Gaps
- Learning rate for adapter 1, LoRA alpha, dropout and batch size are not given in the paste.
- The GPU time for collecting the self-training trajectories (366 tasks, 4-way parallel) is not stated.

## Q6. Availability of tasks, data and code; offline usability for us

### Takeaway
Everything is released as public Kaggle datasets plus a reproduce notebook, under Apache 2.0. The tasks are "in the harness's own format, so an evaluation notebook runs them by pointing at the dataset." That makes them directly attachable to a Kaggle notebook (offline) and likely usable with our local harness.

### Cited Findings
- Release items listed in the paste: **Git History Gym** ("practice tasks with snapshots, issues, validation outcomes and the build pipeline"), **gemma4-agent-runs** ("Per-task outcomes of every run, the agent configurations and training logs"), **LocBench-129** ("public-task census") and a public notebook, **"Git History as a Gym: reproduce every number"**, which "checks 79 values against the text" [WU].
- Kaggle titles shown in the project links: "Gemma 4 agent runs" (Usability 6.9), "Git History Gym: 366 Verified Coding Tasks" (Usability 5.6), "LocBench-129 Issue Localization Labels" (Usability 6.9), all public [WU].
- The dataset slugs resolve (only the page title was retrievable, because the page content is rendered with JS):
  - [Git History Gym: 366 Verified Coding Tasks](https://www.kaggle.com/datasets/muhammedidris28/git-history-gym)
  - [Gemma 4 agent runs](https://www.kaggle.com/datasets/muhammedidris28/gemma4-agent-runs)
  - [LocBench-129 Issue Localization Labels](https://www.kaggle.com/datasets/muhammedidris28/locbench-129)
- **gemma4-swe-kit** (Apache 2.0) provides local scorer-parity tools: a vLLM-like proxy over Ollama/MLX with the Gemma 4 chat template, tool-call parsing, context limits and thinking budgets (`g4kit-proxy`), a GPU-free harness smoke test (`g4kit-fake-llm`), a scorer wall-time estimator, a log replay tool and LoRA tooling (`g4kit-render-distill`, `g4kit-train-mlx`, `g4kit-mlx-to-peft`, `g4kit-check-peft`, `g4kit-canary`). It also has a Tunix/Qwix LoRA trainer for the free TPU v5e-8 in `examples/tpu/`. The README does not mention Git History Gym — [gemma4-swe-kit](https://github.com/damsolanke/gemma4-swe-kit)
- A web search for "Git History Gym" found no indexed pages beyond Kaggle — [WebSearch, 2026-11-20]

### Inferences
- Because the tasks are in harness format and were validated in the competition sandbox, our `local_eval` task-source layer could probably ingest them as a new source with its own `WheelPolicy`. That is unverified: we have not seen the file layout.
- **Leakage and contamination caution for us:** Rich (117) and FastAPI (16) overlap with our public dev repos, and our OOD-45 set could share repos with these tasks. Before using them, check the repo overlap with OOD-45 so we do not tune on our held-out sources. Their Jinja + Typer split is a ready-made held-out set.

### Gaps
- The file layout, size, schema and exact licence metadata of the datasets could not be read (the Kaggle pages render with JS and the Kaggle API was intentionally not used). Next step: `kaggle datasets files muhammedidris28/git-history-gym` (public CLI) or open the page in a browser. The slugs above were confirmed only by page title.
- Whether the "build pipeline" inside the dataset can run offline was not verified.

## Q7. Ideas portable to our process or bundle (ranked)

### Takeaway
The most valuable ideas are about evaluation: a larger verified task set and a paired solvable-only protocol. A few bundle tweaks are cheap and backed by data. Training is a documented negative result.

### Cited Findings (basis for each idea, all from [WU])
1. **Use Git History Gym as a large local eval set** (366 tasks, ±5 pt CI vs ±14 on 46). Use the Jinja + Typer 66 split as a held-out set and the 5 other projects as a dev set. Compare with paired McNemar tests and treat a difference of 4 or fewer tasks as noise on 66 tasks.
2. **Evaluate on solvable tasks only** (a 45% dilution otherwise). Report paired only-A / only-B counts.
3. **Don't select final submissions from the leaderboard** (identical bundles vary 7–13 of 58, and the leaderboard order disagreed with the held-out set).
4. **Hidden call cap above the announced one** (prompt says 28, hard cap 40). This was +10 held-out tasks vs a cap of 28 (33 vs 23, p = 0.013), though the leaderboard went the other way (9 vs 14).
5. **Design for compaction at 14,336 tokens:** the issue and tool outputs are dropped after compaction, so keep critical facts in the model's text. Isolating the agent in an AgentTool avoids compaction but overflows the 32k context.
6. **Don't build pipelines that withhold the goal** (a locator told to stop still fixes the issue). Prefer one solver with added steps.
7. **Keep thinking on.** Turning it off halved resolution.
8. **Patch agreement as a signal:** a ≥80% overlap with another run's patch gives a 75% resolve rate vs 24% otherwise (a possible offline diagnostic, or a basis for a self-consistency check).
9. **The mining pipeline itself** (first-parent walk, 1–4 source files ≤200 lines + test file, `git archive` snapshots, reference-pass / empty-fail validation, an issue writer blind to the fix with a leakage filter) could be applied to other preinstalled packages to build more OOD tasks.
10. **LoRA: avoid.** All four trained variants were equal or worse, and one broke the time limit.

### Inferences
- Ranking (by value per effort for us): 1 > 3 > 2 > 5 > 4 > 6 > 8 > 9 > 7 (already standard) > 10 (confirms the current stance). Idea 4 is a budget-config experiment that our own bench can test cheaply. Its evidence is mixed: the held-out set was positive and the leaderboard negative.
- Their failure taxonomy (wrong change in the right file 68, other files 55, partial multi-file 43, no patch 27) maps onto our judge codebook. Multi-file tasks (26% vs 57%) look like the clearest headroom.

### Gaps
- None of the paired results were replicated across seeds, so the "no change beats v25" claim carries the stated ±4-task noise.
