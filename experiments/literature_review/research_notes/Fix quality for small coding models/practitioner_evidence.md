# Practitioner evidence: improving small open models on SWE-bench-style bug fixing under offline, fixed-budget constraints

Scope and method. This compiles evidence from practitioners, written Nov 17-18, 2026. It extends `.claude/competition-notes.md` and `Coding agents for small models/tools_prompts_pitfalls.md` without repeating them.

Gemma 4 competition material was read with the authenticated Kaggle CLI on Nov 17-18, 2026:
- forum replies, via `kaggle competitions topics show`;
- public notebooks, via `kaggle kernels pull` and reading their markdown and outputs;
- the public leaderboard, via `kaggle competitions leaderboard --show`.

Limitations of that material:
- The CLI returns forum replies but **not the opening posts**. For threads whose finding sits in the opening post, only the title and replies were available.
- Kaggle web pages (discussions, K Prize write-ups) render empty through WebFetch because they need JavaScript. K Prize write-ups were reached only through search-engine snippets.

Unless a line says "verified", every score below is as the author reports it. Kaggle URLs use the pattern `kaggle.com/competitions/gemma-4-developer-agent/discussion/<id>` and `kaggle.com/code/<owner>/<slug>`.

## Q1. Gemma 4 Developer Agent: what top public configs did, top scores, LoRA attempts, and leaderboard noise

### Takeaway
The public leaderboard (58 tasks) cannot tell apart configs that differ by 1-3 tasks. Identical files vary with SD about 1.5 tasks per draw. The most-run public config averages 10/58 (0.17). The famous "0.22" configs regress to about 9-10/58 when re-run.

Every public 0.22-0.24 config is a lean single-agent ADK bundle with these features:
- 31B, temperature 0.2, thinking 4096;
- 28-40 calls and 8 minutes;
- graph tools unregistered;
- a short prompt with an early-edit rule, a finishing reserve and the issue text pinned at the end.

No public evidence shows a LoRA beating the base on the leaderboard. The most careful attempt is on-policy trajectory DPO on 31B. It gave a real but small local gain (+2-3.5 points, p≈0.008) that did not show on the leaderboard (9 and 9 vs 8 tasks). Distilling teacher trajectories into a small LoRA made the agent much worse.

### Cited Findings

**Leaderboard state (verified via CLI, Nov 18, 2026 snapshot)**
- Top public score is 0.29 (team Yurnero, submitted Oct 29). Below it, a block of 14 teams sits at 0.24, then 0.22. — [Kaggle leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)
- Yurnero's comment (Oct 26): "Now we have 14 out of 58 … I think 0.31 is pretty reachable". He also compares the competition to the K Prize winner's 9/120. No public description of Yurnero's 0.29 method was found. — [Discussion 752848](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752848)
- The small-model (E2B/E4B) leaderboard top was 0.06 public as of Oct 20, 2026. — [ryanholbrook small-model leaderboard notebook](https://www.kaggle.com/code/ryanholbrook/gemma-4-developer-agent-small-model-leaderboard)
- A team withdrew after 1,800+ trials of a 4B quantized SWE agent. They report their best custom config at 15/114 against a zero-think baseline at 16/114 (opening post not readable, title only). — [Discussion 760014, Nov 18, 2026](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760014)

**Noise measurements (the strongest practitioner evidence)**
- Dariush Afshar's census (Oct 22, 2026) traced 40 scored public notebook versions to the exact files they submit, and found 6 file sets scored at least twice (29 draws). Results:
  - The pooled SD of one draw is **1.56 tasks**, so 95% of draws fall within about ±3.2 tasks of a config's mean.
  - The most-run file set, Budget-Fit Single Agent V5 (Henao), averages **10.00/58 over 10 draws** (95% CI 8.98-11.02).
  - The 4 file sets with at least 3 draws average 9.25-10.00, so they cannot be ranked.
  - Flexonafft's Budget-Aware v2 V10 scored **13/58 on its first run**. The same files re-ran **7, 7, 8, 9, 10, 10, 10 (mean 8.71)**, 2.7 SD below the first draw.
  - The best single draw averages 2.72 tasks above the mean of the other draws.
  - The 4 teams at 0.24 had a median of 15.5 submissions, against 7.0 for the 555 teams at 0.17.
  - Source: [Most-Run Public Config Averages 10/58](https://www.kaggle.com/code/dariushafshar/gemma-4-most-run-public-config-averages-10-58)
- Expected best-of-k inflation from the same notebook: +0.88 tasks for 2 draws, +1.81 for 5, +2.40 for 10, +2.91 for 20. — [Afshar](https://www.kaggle.com/code/dariushafshar/gemma-4-most-run-public-config-averages-10-58)
- Mobassir (Hiperdyne; paper-track writeup and companion notebook, updated Nov 16):
  - σ ≈ 1.5 tasks per draw.
  - Telling apart two agents that differ by one task (≈1.7 points) at 80% power needs **18-37 draws per arm**.
  - Teams in the 0.22+ band have a median of 21 submissions, against 5 for the field.
  - Local seed discordance predicts the noise: SD ≈ √(n·d/2), where d is the share of tasks that flip between seeds. With a base-rate correction this gives 1.4-1.5 tasks, close to the board's 1.53.
  - Source: [Why Your Leaderboard Can't See a 3-Point Gain](https://www.kaggle.com/code/mobassir/why-your-leaderboard-can-t-see-a-3-point-gain)
- Same bytes, three outcomes (Alex Ust, Nov 3). The honghanhhh "LB 0.24" bundle (28 calls / 8 min) gave:
  - 0.24 for its author;
  - **no score (exceeded runtime)** byte for byte;
  - 0.15 with only the time cap cut to 7 minutes;
  - 0.17 with one added prompt line.
  
  A 40-call / 8-minute variant timed out, and 40 calls / 6 minutes / thinking 1024 scored 0.12 and 0.10. From 101 local timed runs, the author estimates the scorer runs 1.6-1.7x slower than their RTX PRO 6000 setup (three tasks at a time). At that factor, 8 minutes lands near 12 h for 120 tasks, and 7 minutes "costs at most one solved task in 30". — [One Bundle, Three Outcomes](https://www.kaggle.com/code/alexust/one-bundle-three-outcomes-0-24-0-17-no-score)
- Other noise reports from the forum:
  - Byron Galbraith: the whole public score distribution is "explainable entirely by two binomial distributions". — [Discussion 748051](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748051)
  - Sahil Das: one package scored 0.17, 0.15, 0.13 and 0.15. — [Discussion 748051](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748051)
  - "Five LoRA probes with identical scores" at temperature 0.2. One replier saw the same public notebook score 0.13-0.20. — [Discussion 759514](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/759514)
  - Ali Hassan cites a 15% task flip rate between two identical Gemma passes. — [Discussion 747168](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747168)
  - Ayush Thakur: a repeat of the same config went from 55 to 48 of 129 locally. — [Discussion 746250](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746250)
- Local CV vs leaderboard can anti-correlate:
  - One user's 4 configs on 38 rich tasks scored CV 0.211/0.237/0.316/0.289 against LB 0.10/0.08/0.03/0.05.
  - Another user had about 0.20 locally and under 0.12 on the leaderboard.
  - Source: [Discussion 744319](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/744319)
- Kaggle will not average multiple runs on the private leaderboard (participant opinion, no host answer seen). — [Discussion 754295](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/754295)

**What the public 0.22 configs contain (verified by reading notebook source)**
- "LB 0.22 | 3 tweaks, 40 tool calls, no training" (Mikkel Chávez Petersen) is Budget-Fit V5 plus three changes:
  1. 40 tool calls instead of 28, with 8 min, 80 turns, temperature 0.2 and thinking 4096.
  2. A "fast exit": after submit_patch the model answers with one word, and once the call budget is spent it submits immediately.
  3. The full issue text pinned at the end of the system prompt so it survives compaction.
  
  Source: [bliverrigpdoge notebook](https://www.kaggle.com/code/bliverrigpdoge/lb-0-22-3-tweaks-40-tool-calls-no-training)
- Budget-Aware v2 (flexonafft) and Patchsmith (hanifnoerrofiq) both use temperature 0.2, thinking 4096, 8 min and 80 turns. Budget-Aware uses 28 calls. Patchsmith V11 uses 40 calls, 6 tools and a 60 s command timeout; its README says V11 has no measured score. — [flexonafft](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2); [Patchsmith](https://www.kaggle.com/code/hanifnoerrofiq/patchsmith-gemma-4-developer-agent)
- Prompt plan in the Budget-Aware V10 lineage:
  - calls 1-8: locate and read;
  - calls 9-12: edit;
  - calls 13-20: verify and correct;
  - from call 20: check, fix, submit.
  
  The graph tools are declared but forbidden in the prompt. — [Gemma and the Shape of Doubt (prvsiyan)](https://www.kaggle.com/code/prvsiyan/gemma-and-the-shape-of-doubt)
- Hitarth Jain ("What took LB 0.12 → 0.24", Oct 9): the bundles that rose "did less, not more":
  - one agent, no graph tools;
  - a hard tool-call cap plus an early-edit rule;
  - copying the contract (names and signatures) from the issue.
  
  His own log shows near-identical bundles at 0.08 and 0.13, and temperature 0.7 at 0.06. — [Hitarth Jain notebook](https://www.kaggle.com/code/hitarthjain0/gemma-4-agent-what-took-lb-0-12-0-24)
- Evgeny Dvorkin's public experiment register (Nov 17), all single draws:
  - reproduction of the 28-call four-file agent: 0.17;
  - "Hybrid" (interface coverage, patch status checks, stop-after-submit): 0.20;
  - later baseline rerun: 0.17;
  - edit-recovery retry: 0.13;
  - Budget-Aware v2 copy: 0.17, against 0.22 claimed;
  - "Behavior check" (pick one issue-specific check that fails before and passes after, then at most one correction): 0.17.
  
  Read as an ordered sequence, verification-prompt changes produced nothing visible. — [Can Gemma 4 Become a Software Engineer?](https://www.kaggle.com/code/evgendvorkin/can-gemma-4-become-a-software-engineer)
- Dmitrii Gluzdov's catalogue (Nov 3) grouped 74 mechanisms from 187 public notebooks into 9 families. A paired local screen on 31 fresh tasks from 4 unseen repos gave:
  - Budget-Fit and the budget-aware prompt: **9 each**;
  - adding edit-fallback and file-shortlist tools: **8** with either prompt.
  
  He submits unchanged Budget-Fit, based on the repeated-draw means. — [Public Agent Ideas and Evidence](https://www.kaggle.com/code/dmitriigluzdov/gemma-4-public-agent-ideas-and-evidence)
- Boristown V20 forensics (Oct-Nov):
  - The 10.1k-char prompt took about 5k tokens on turn 1, and 52/60 tasks hit the 14,336-token compaction threshold.
  - 30 of 39 failures lost context before their first edit.
  - Pass rate was 66.7% when the first edit came at turn 12 or earlier, against 17.9% otherwise.
  - V20 scored 21/60 locally and 0.13 on the leaderboard. V21 cut the prompt 52% (to 4.8k chars) and moved to 36 calls / 7.5 min / 240 s.
  - The top 0.22-0.24 public prompts are 4.8-6.9 KB.
  - Source: [boristown notebook](https://www.kaggle.com/code/boristown/gemma-4-e2b-lora-fine-tuning-swe-agent-baseline)

**Controlled ablations shared on the forum (Ayush Thakur, 129 local tasks, single runs on faster GPUs; summary via Hitarth Jain)**
- Turning thinking off halved the resolved count (23 vs 48-51).
- Hiding thought summaries (`include_thoughts` false) cost 16 tasks.
- Temperature, top-p and thinking budget moved results by only 0-3 tasks.
- Cutting the tool budget from 50 to 25 calls cost 14 tasks.
- An analyzer sub-agent added +1 task.
- He reached 28.68% at a 6-minute cap on his hardware. Calibration on Kaggle 4×L4 gave 8.68 s per model call with thinking on and about 1,110 tokens/s, and he set 5.5 min/task as the safe Kaggle setting.
- Sources: [Discussion 746250](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746250); [Hitarth Jain notebook](https://www.kaggle.com/code/hitarthjain0/gemma-4-agent-what-took-lb-0-12-0-24)

**Where time goes in an episode**
- Ilya Gordey, 1,254 runs over 502 tasks:
  - The gold file is read by call 2 in 63% of runs and by call 3 in 76%.
  - In 86% of never-solved tasks the agent was in the right file.
  - Calls spent before the first edit: 37% in solved runs, 47% in failed runs, 53% in timed-out runs.
  - Solve rate is 53% when the first edit comes within 3 calls of opening the right file, falling to 24% when it takes 12 or more.
  - Source: [Discussion 751596](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751596)
- Nir Aberman, 163 runs: the gold file is opened by call 2-3 in about 84% of runs. The first edit comes at about 106 s in solved runs and 183 s in failed ones, and post-edit time is about 80 s in both. "Prompt rules to edit earlier were mostly ignored." — [Discussion 752848](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752848)

**Model size**
- Oleksii Zhukov, 24 tasks on Kaggle 4×L4 (16 from other repos):
  - 31B solved 15-21/48 runs (31-44%) against 8/48 for 12B, and 12B never solved a task 31B missed.
  - The 12B config also had a lower call cap (22 vs 28), so the comparison is not clean.
  - Decode speed was 33-35 tok/s for 31B and 62-64 tok/s for 12B.
  - Source: [Discussion 750974](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750974)

**LoRA / fine-tuning attempts in this competition**
- Mobassir, on-policy trajectory DPO:
  - Method: LoRA rank 16 on all attention and MLP projections of the served int4 31B. Resolved and unresolved rollouts of the same task were paired, with thought tokens weighted 0.2, β=0.1 and an NLL anchor.
  - Local result: a +2-3.5 point paired gain on hundreds of tasks (task-level sign test p≈0.008). Each single seed on a single holdout was inconclusive.
  - Leaderboard result: adapter A1 scored **9 and 9 against the base's 8**.
  - The gain sits mostly on statements that restate the fix (PR bodies: +5.8 vs +1.8 points pooled; the interaction is not significant).
  - Source: [Mobassir](https://www.kaggle.com/code/mobassir/why-your-leaderboard-can-t-see-a-3-point-gain)
- Mobassir, distilling teacher trajectories (Open-SWE-Traces, re-simulated into the harness format, QLoRA r=32 on 31B):
  - Held-out teacher NLL fell from 0.886 to about 0.30, but the agent fell from **37/60 to 11/60**, then to 4/51.
  - It copied the teacher's one-line thoughts (about 130 chars per call vs 829 for the base) and looped: about 80% of calls were identical to the previous call.
  - v2, keeping long-reasoning trajectories, scored 51/120 against the base's 53 and 53. Only 76 trajectories fit in one 12 h Kaggle session (about 52 packed tokens/s).
  - Suggested cheap checks: reasoning length per call compared with the base, and the share of repeated identical calls (above about 20% means looping).
  - Source: [Mobassir §6.2](https://www.kaggle.com/code/mobassir/why-your-leaderboard-can-t-see-a-3-point-gain)
- Mobassir, prompt-rule ledger: failure-driven rules gave +1-4 points locally, one rule set cut empty patches from 16 to 6 per run, and halving the thinking budget (4096→2048) cut timeouts from 10 to 2 at level solves. Dropping past reasoning raised timeouts from 3 to 15. "Cheap changes fix mechanical failures, not wrong fixes." — [Mobassir](https://www.kaggle.com/code/mobassir/why-your-leaderboard-can-t-see-a-3-point-gain)
- Ilya Gordey's thread title (opening post unreadable): "SFT / distillation LoRAs on Gemma 4 31B: loss falls a lot, solve rate doesn't move". — [Discussion 751596](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751596)
- Thread 750961, "Has anyone achieved reliable gains from LoRA trajectory SFT?":
  - AADIGUPTA: the LoRA forced a lower budget.
  - Ayush Thakur: LoRA degraded performance and "almost closed the gap" with the base.
  - TTX: 12B gave no gain. In another domain, TTX's LoRA SFT on Qwen2.5-1.5B went from 6% to 68% on ALFWorld-style tasks, but "for this task … maybe lora is not enough."
  - Source: [Discussion 750961](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750961)
- Thread 748051, "Top of the leaderboard dominated by LoRA trainers": the claim is disputed.
  - OrDant: "none of the top submissions have managed to get any improvements through finetuning".
  - Adam Johnson: his LoRAs "scored worse than baseline".
  - Saltice: LoRA submissions failed with "notebook threw exception".
  - Ayush Thakur and others argue the competition rewards post-training, which is opinion.
  - Source: [Discussion 748051](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748051)
- Dmitrii Gluzdov:
  - Cost estimate for LoRA on 31B: two A100s and about 9 A100-hours per epoch on about 200 trajectories. 12B is about 2.5x cheaper.
  - In ARC-AGI-2, a 27B LoRA trained on shorter reasoning written by stronger models got worse: 6/48 against 14/48 for the base.
  - A second attempt only helps if the agent can tell which patch is right.
  - Source: [Discussion 750974](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750974)
- Ayush Barai's "edit-only LoRA" (a 4.5 h training run) added one line `adapter: main_lora` to an existing config with a "usual range 0.12 to 0.22". His team shows 0.22 on the leaderboard, but no paired comparison was published. — [ayush04barai notebook](https://www.kaggle.com/code/ayush04barai/version-1-added-adaptor); [leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)
- Non-gradient adapters (hand-built from activation analysis, or SVD of the model's own tensors) are under host review, with no ruling seen. — [Discussion 756792](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/756792); [Discussion 759848](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/759848)

**Harness-level failure sources (affect any approach)**
- Tool results were double-JSON-encoded until the Sep 30 wheelhouse.
  - In 30 fixed edit contexts at temperature 0.2, edit_file failure rates were: double JSON 22%, one JSON level 62%, raw text 0%.
  - After the fix (one JSON level plus an unescape fallback in edit_file), a residual 4/45 to 7/40 of calls still lose an argument to a backtick-closed string.
  - Escaped new_string is not repaired.
  - Source: [Discussion 744272](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/744272)
- The vLLM gemma4 tool parser can loop forever on array arguments and freeze the server for the rest of the run. Two freezes were seen in about 830 tasks with run_skill_script agents. It was fixed upstream in vLLM #41991, but no confirmation was seen that the scorer has the fix. — [Discussion 753973](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753973)

### Inferences
- With σ≈1.5 tasks and about 9 submissions left before Dec 2, no change worth fewer than about 3 tasks can be confirmed on the leaderboard. Our 0.13-0.15 is about 8-9 tasks. The public "0.22" configs average about 9-10 tasks over repeated draws. The real gap is therefore about 1-2 tasks, not 0.07-0.09, and it may be zero.
- The repeated-draw means suggest our v3 entry is near the population mean of public configs. Runtime safety (avoiding a no-score draw) is worth more than most prompt tweaks: 8-minute and 40-call public configs have timed out on the scorer.
- The only fine-tuning with a measured positive local effect is on-policy DPO on the base's own rollouts (pairs of resolved and failed attempts on the same task). It is small (+2-3.5 points) and concentrated on leaky statements. Off-policy SFT/distillation from stronger teachers, at the tens-to-hundreds of trajectories that fit in Kaggle quota, was neutral or harmful in every public report found.
- Verification-prompt variants (behaviour check, edit-recovery retry) produced no visible leaderboard gain in Dvorkin's single draws, and Gluzdov's extra tools scored -1 in a paired screen. Verification gains appear to need selection among multiple candidates, not more self-checking in one trajectory. See Q2/Q3.

### Gaps
- Opening posts were unreadable for 746250 (Ayush's full ablation table), 751596 (Gordey's SFT details), 759514 (five LoRA probes), 760014 (the 1,800-trial 4B study), 750974 (the original size comparison) and 747168 (teacher comparison). Only titles and replies were read.
- No public explanation of the 0.29 (Yurnero) entry or of how the 0.24 teams got there.
- No paired leaderboard evidence for any LoRA beating its own base config.

## Q2. Konwinski Prize (K Prize, Kaggle 2024-2025): what the winners did

### Takeaway
The first K Prize round (results July 2025) was won with about 7.5% (9/120 per press reports; mlcontests gives "8%"). The winner used an **Agentless 1.5 pipeline on Qwen2.5-Coder-32B**, no agent loop. Key pieces were robust parsing and file lookup, context management, and **generated reproduction tests filtered to those that actually reproduce the issue**.

The top five all used Qwen or DeepSeek models. Placed write-ups report:
- 32B coder models clearly beat 14B, which made more syntax errors;
- R1-distilled reasoning models did not help;
- AWQ quantisation could matter for one model.

### Cited Findings
- The winner, Eduardo Rocha de Andrade, scored 7.5% and won $50k. K Prize runs offline with limited compute, which favours smaller open models, and uses issues collected after the submission freeze to avoid contamination. — [TechCrunch, Jul 23 2025](https://techcrunch.com/2025/07/23/a-new-ai-coding-challenge-just-published-its-first-results-and-they-arent-pretty/); [itc.ua](https://itc.ua/en/news/the-winner-of-the-world-s-first-vibecoding-tournament-solved-only-7-5-of-the-problems/)
- From the mlcontests review:
  - The winner used Qwen2.5-Coder-32B and credits context management as one of the most important components.
  - The result was "8%" of issues with a "significant lead over others".
  - The top 5 all used Qwen or DeepSeek models.
  - Source: [ML Contests, State of Competitions 2025](https://mlcontests.com/state-of-machine-learning-competitions-2025/)
- 1st place write-up (search snippet only; the page needs JavaScript):
  - Based on Agentless 1.5, "with many modifications to support local models, optimize runtime and improve quality for 'weaker' 32b models".
  - Changed prompts, and made output parsing and repo file lookup more robust.
  - Best runs took about 5-7 h, roughly 3-10 min per sample.
  - It generated candidate reproduction tests and kept only those that reproduced the issue "and nothing else".
  - The 32B model "would most of the time have the correct idea for the tests but fail on importing modules or using the classes", so the prompt was made explicit about imports and setup.
  - Source: [1st Place Solution Write Up](https://www.kaggle.com/competitions/konwinski-prize/writeups/eduardo-rocha-de-andrade-1st-place-solution-write-)
- Public 2nd place (Camaro, snippet):
  - Qwen2.5-Coder-32B generated reproduction tests that fail before and pass after the patch.
  - Compared with Qwen2.5-72B, QwQ-32B and DeepSeek-R1, Qwen2.5-Coder-32B was "the most stable and fast".
  - 14B was much weaker because of syntax errors, and switching to 32B "almost completely fixed the issue".
  - Source: [Public 2nd Place Solution](https://www.kaggle.com/competitions/konwinski-prize/writeups/camaro-public-2nd-place-solution)
- Public 4th / Private 15th (GraphNinjas, snippet): used DeepSeek-R1-Distill-Qwen-32B **AWQ**, and the non-AWQ version performed poorly. The large public-to-private drop shows how unstable the leaderboard was. — [GraphNinjas write-up](https://www.kaggle.com/c/konwinski-prize/writeups/graphninjas-public-4th-place-private-15th-place-so)
- 5th place (snippet): "DeepSeek-R1-Distill-Qwen-32B did not improve in my tests." The 3rd place write-up mentions difficulty estimation and search-query generation (details not readable). — [5th Place](https://www.kaggle.com/c/konwinski-prize/writeups/5th-place-solution); [3rd Place](https://www.kaggle.com/c/konwinski-prize/writeups/3rd-place-solution)
- Mobassir describes K Prize-style fresh held-out repos as the right validation for this competition. His miner gates mined tasks on gold patch passing 2/2, empty patch passing 0/2, and no flaky tests. — [Mobassir §8](https://www.kaggle.com/code/mobassir/why-your-leaderboard-can-t-see-a-3-point-gain)

### Inferences
- The K Prize winning recipe is the clearest precedent for "verification by generated reproduction tests" under offline, fixed-time, 32B-class constraints. Its two key elements were the filter (keep only tests that fail on the original code) and making the model handle imports and setup explicitly.
- Our harness is declarative ADK, so a full Agentless pipeline (multiple samples, voting) is not directly expressible. The closest equivalent is a /tmp reproduction script that must fail before the edit and pass after it.
- No K Prize write-up found in snippets reports fine-tuning by the top teams. They switched base models and engineered the pipeline instead. This is weak evidence because full write-ups were not readable.

### Gaps
- Full K Prize write-ups (number of samples, voting, and the measured effect of reproduction tests) were not readable, since Kaggle needs JavaScript. Whether the winner fine-tuned is not confirmed either way.
- The 2nd private place and the exact winning score (7.5% vs 8%) differ between sources.

## Q3. Other small/open-model SWE efforts: what moved scores (fine-tuning, verification, multiple attempts, sampling)

### Takeaway
Large gains for 24-32B open models came from **SFT/RL on thousands of trajectories with full fine-tuning** and serious compute. Examples:
- SWE-smith 5k trajectories → 40.2%, against 28.2% with 500;
- DeepSWE RL on 64 H100s for 6 days → 42.2%;
- Devstral 46.8%.

The second large lever is **test-time scaling with a verifier over multiple rollouts**:
- DeepSWE 42.2 → 59.0 with hybrid best@16;
- R2E-Gym 34.4 → 51.0.

Either execution-based or execution-free verification alone adds 10+ points, but only by selecting among K candidates. Single-trajectory self-verification has no comparable reported gain. Small-trajectory-count LoRA has no strong positive public result.

### Cited Findings
- DeepSWE (Together/Agentica, Jul 2025):
  - Training: Qwen3-32B with RL only, on about 4.5k R2E-Gym tasks, 6 days on 64 H100s, binary reward with a 5-min test limit.
  - Results: Pass@1 **42.2%** (averaged over 16 runs), Pass@16 71.0%, hybrid TTS best@16 **59.0%** (57.9% at K=8). "Most of the TTS gain appears by K=8."
  - Either execution-free (a trained verifier) or execution-based (generated tests) verification alone adds 10+ points.
  - Context beyond 32k added ≤2%.
  - Failures:
    - RL on Claude-distilled SFT checkpoints did not improve after 100 iterations.
    - SWE-smith/SWE-Gym data gave limited gains.
    - RL in non-thinking mode gave limited improvement.
  - Source: [DeepSWE blog](https://www.together.ai/blog/deepswe)
- R2E-Gym (Apr 2025, COLM 2025): the 32B model scores 34.4% pass@1. The hybrid verifier gives 49.4% at best@16 and 51.0% at best@26. A secondary summary gives execution-only 43.7% and execution-free-only 42.8% at 26 rollouts. — [arXiv 2504.07164](https://arxiv.org/abs/2504.07164); [wiki summary (secondary)](https://ai.miraheze.org/wiki/R2E-Gym)
- SWE-smith (Apr 2025):
  - SWE-agent-LM-32B (Qwen2.5-Coder-32B, 5,016 trajectories) scores **40.2%** on Verified. With **500 trajectories, 28.2%**.
  - The 7B model with 2k trajectories scores 15.2% on Verified.
  - 7B ablations on 259-800 trajectories scored 5.7-9.2%.
  - The authors cap at 3 trajectories per task because "easier" trajectories degrade performance.
  - Source: [arXiv 2504.21798](https://arxiv.org/html/2504.21798)
- Skywork-SWE-32B scores 38.0%, or 47.0% with TTS at N=8 (secondary aggregator, not verified). DeepSWE cites "Skywork + TTS at 47%" as the strongest prior open baseline. — [emergentmind table](https://www.emergentmind.com/topics/swe-agent-lm-32b); [DeepSWE blog](https://www.together.ai/blog/deepswe)
- Devstral Small 2505 (May 2025): a 24B model fine-tuned from Mistral-Small-3.1, scoring 46.8% on SWE-bench Verified with the OpenHands scaffold. It runs on a single RTX 4090 or a 32 GB Mac, with GGUF Q4 available. Training details are not disclosed. — [HF model card](https://huggingface.co/mistralai/Devstral-Small-2505)
- OpenHands LM 32B (Mar 2025):
  - Qwen2.5-Coder-32B fine-tuned on successfully resolved trajectories from an existing agent (the SWE-Gym recipe), scoring 37.2%.
  - Stated limitations: "sometimes generates repetitive steps" and is "sensitive to quantization, so lower quantization levels may not reach full performance".
  - Source: [OpenHands blog](https://openhands.dev/blog/introducing-openhands-lm-32b----a-strong-open-coding-agent-model)
- In this competition, Dmitrii Gluzdov notes that multiple attempts need a selector, and "the tests that decide the score are not visible to it". — [Discussion 750974](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750974)

### Inferences
- Published fine-tuning gains for 32B models need about 500-5,000 trajectories and full fine-tuning or multi-node RL. 500 trajectories gave about +10 points in SWE-smith; Gemma 4's starting point differs. The Kaggle quota allows about 76-200 trajectories of 31B LoRA per experiment (Mobassir, Gluzdov). The literature therefore does not support expecting a visible gain from a two-week LoRA. The one public on-policy DPO success was +2-3.5 points locally.
- The strongest documented verification lever (best-of-K with execution or hybrid verifiers) mostly needs K≥8 rollouts. That does not fit a 6-minute, one-trajectory budget. Within one trajectory, the transferable piece is the K Prize/Agentless "reproduce, then confirm fail-before/pass-after" filter, applied to the agent's own /tmp script.
- Temperature and sampling: the forum ablation showed 0-3 tasks, inside noise, and all public top configs use 0.2. Ours already does. No source supports sampling as a lever beyond enabling the diversity that multi-attempt selection would need.

### Gaps
- No primary source checked for Skywork-SWE-32B numbers or for Qwen3-Coder-30B-A3B's SWE-bench score (not searched within budget).
- No public study found of LoRA (rather than full fine-tuning) on SWE trajectories at a matched data size, or of SWE agents on 4-bit QAT models apart from Mobassir's.
- No measured effect, in small-model agent loops, of single-trajectory reproduction-test verification separated from multi-sample selection.
