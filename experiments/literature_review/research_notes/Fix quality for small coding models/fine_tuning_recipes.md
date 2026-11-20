# Fine-tuning recipes that improved FIX QUALITY of small (4B-32B) SWE agents

Research date: 2026-11-17. This file builds on `../Coding agents for small models/fine_tuning_small_agents.md` (2026-11-12), referred to below as "prior notes". It does not repeat that file's SWE-Gym, SWE-smith, R2E-Gym, Skywork-SWE, Nebius, DeepSWE, SWE-RL and Unsloth/vLLM details. It adds newer results (SWE-Lego, SWE-Master, AWS "Teaching Agents to Code Reliably", Self-play SWE-RL, SkyRL, NVIDIA NeMo RL), the older pipeline models (Lingma SWE-GPT, SWE-Fixer, OpenHands LM, Devstral, Kimi-Dev), and the evidence on **format/tool-use gains versus repair-correctness gains** and on **out-of-distribution generalization**.

Comparability caveat: every number depends on the scaffold (OpenHands, SWE-agent, mini-SWE-agent, Agentless, AutoCodeRover-style), turn limits, context length, decoding, and Docker image version. Image version matters because of the "git hacking" leak below. Unless stated otherwise, numbers are SWE-bench Verified pass@1 with one attempt, self-reported by the authors.

## Q1. SFT on agent trajectories (RFT / filtered behaviour cloning): recipes and results at 4B-32B

### Takeaway
Since the prior notes, the SFT frontier for dense ≤32B models has moved from about 40% (SWE-smith 32B) to **52.6% (SWE-Lego-Qwen3-32B) and 42.2% (SWE-Lego-Qwen3-8B), with SFT only**. That took about 18k teacher trajectories (Qwen3-Coder-480B) over about 3.2k repos. SWE-Master reports 57.8% SFT-only on a 32B. Most of each jump comes from data scale and diversity (+25.6 points for SWE-Lego). Loss-side refinements (error masking, curriculum) add only about 2-4 points.

### Cited Findings
**SWE-Lego (Huawei, arXiv 2601.01426, Jan 2026)**
- Bases on OpenHands: Qwen3-8B 7.6%, Qwen3-32B 23.2%. After SFT: 8B **42.2%**, 32B **52.6%**. With TTS@16 (generative verifier): 49.6% and 58.8%. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- Ablation for 32B: the dataset gives +25.6 points (23.2 → 48.8), the refined SFT (error masking plus curriculum) +3.8, and TTS +6.2. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- Data: 32,119 task instances (18,409 real PRs, 13,710 synthetic bug injections) from 3,251 repos. 18.1k trajectories, of which 14.1k resolved and 4.0k "semi-resolved". Teacher: Qwen3-Coder-480B-A35B-Instruct, OpenHands v0.53, at most 100 turns, four tools (execute_bash, str_replace_editor, think, finish). — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- Real tasks are much larger than synthetic ones: 3.7 files and 138 lines changed per patch, versus 1.0 files and 18.8 lines. Logic/conditional bugs are 29.9% of real tasks but 49.4% of synthetic ones. API/signature mismatches are 26.6% versus 12.8%. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- Training: full-parameter SFT in LLaMA-Factory, 4 epochs, global batch 64, lr 1e-4 (8B) / 5e-5 (32B), cosine schedule, 128k context with YaRN. LoRA is not used. Compute is not reported. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)

**SWE-Master (RUCAIBox, arXiv 2602.03411, Feb 2026)**
- An open, reproducible pipeline: data curation → SFT → RL → TTS. Bases include Qwen2.5-Coder-32B-Instruct and Qwen3-4B-Instruct-2507. Teachers are GLM-4.6 and MiniMax-M2, using LSP tools. The headline 32B results are SFT **57.8%**, then RL **61.4%**, then TTS@8 70.8%. An aggregator gave different figures (55.0 / 68.2), so the sources conflict and the arXiv numbers should be preferred. — [HF papers](https://huggingface.co/papers/2602.03411); [arXiv HTML](https://arxiv.org/html/2602.03411v1)
- A third-party table lists SWE-Master-4B-SFT at 27.6% and -4B-RL at 33.4% (from the prior notes, via SWE-TRACE). — [SWE-TRACE](https://arxiv.org/pdf/2604.14820)

**Older pipeline (workflow) models trained on issue → patch data**
- Lingma SWE-GPT (Alibaba, arXiv 2411.00622, Nov 2024; ISSTA 2025): Qwen-based 7B and 72B models trained on "development-process-centric" data (repo understanding → localization → patch), run in an AutoCodeRover-derived three-stage pipeline (SWESynInfer). Results: 7B **18.2%**, 72B 30.2% on Verified. — [arXiv abs](https://arxiv.org/abs/2411.00622); [GitHub](https://github.com/crz218/Lingma-SWE-GPT)
- SWE-Fixer (InternLM, arXiv 2501.05040, Jan 2025; ACL Findings 2025): a 7B retriever plus a 72B editor (Qwen2.5), trained separately on about 110K issue/patch pairs, with only two model calls per instance. Verified 30.2%, or 32.8% with pass-to-pass filtering; Lite 22.0-24.7% (the figure differs between versions). — [HF papers](https://huggingface.co/papers/2501.05040); [arXiv v1](https://arxiv.org/html/2501.05040v1)
- OpenHands LM 32B v0.1 (All Hands, Mar 2025): Qwen2.5-Coder-32B-Instruct fine-tuned on resolved trajectories of an existing agent in a SWE-Gym-style environment (RFT, despite the "RL" label in the card). It scores **37.2%** on Verified. The card notes looping and generalization problems, and a variant checkpoint carries a looping warning. — [HF model card](https://huggingface.co/OpenHands/openhands-lm-32b-v0.1/blob/2487b7e7003291267c8843cfdace9944e545134c/README.md)
- Devstral Small (Mistral + All Hands, 24B, from Mistral Small 3.1): 46.8% (May 2025) and 53.6% for Devstral Small 1.1 (Jul 2025), on OpenHands. Mistral says training used no repos cloned from SWE-bench. Data size and compute are not public, and the tech report is arXiv 2509.25193. — [Devstral report](https://arxiv.org/html/2509.25193v1); [VentureBeat](https://venturebeat.com/ai/mistral-ai-launches-devstral-powerful-new-open-source-swe-agent-model-that-runs-on-laptops/)
- Kimi-Dev (Moonshot, arXiv 2509.23045; ICLR 2026): 72B, so above the size range. Agentless training (about 150B tokens mid-training → long-CoT SFT → code-edit RL) acts as a "skill prior" for localization, editing and self-reflection. The model reaches 60.4% Agentless, and **48.6% SWE-Agent pass@1 after SFT on only 5k public trajectories**. The RL-trained prior was the best starting point for agent SFT at nearly every data volume. — [Kimi-Dev HTML](https://arxiv.org/html/2509.23045v3); [secondary summary](https://en.papernotes.org/ICLR2026/code_intelligence/kimi-dev_agentless_training_as_skill_prior_for_swe-agents/)

### Inferences
- The ≤32B dense SFT ceiling is now about 50-58% pass@1, but only with 15-20k+ teacher trajectories, 100-turn scaffolds and 128k context. None of these is available on Kaggle (32k context, about 6 min per task).
- Kimi-Dev's result suggests that **repair skill is mostly in the base model** (from mid-training and RL), and that a few thousand agent trajectories are enough to adapt it to a scaffold. For a strong base like Gemma 4 31B, the realistic role of a small LoRA is scaffold adaptation, not teaching repair.

### Gaps
- No SWE-Master 4B or 32B data volumes or compute were confirmed from the full text.
- Devstral's training data size and recipe are not disclosed.
- NVIDIA "Nemotron" SWE agents at ≤32B dense size: none found (see Q4 for the 30B-A3B MoE recipe).

## Q2. Do the gains come from better tool use/format or from better repair reasoning?

### Takeaway
The evidence is mixed but leans one way. **A large share of early SFT gains is behavioural**: fewer loops, fewer malformed tool calls, fewer context overflows, finishing within the turn budget. Correctness gains do appear, but no paper cleanly separates the two. The best decomposition (AWS, Oct 2026) found SFT added only +3.3 points over a capable 30B base, while RL with a test-writing/verification reward added +7.8. SWE-Lego's training-time failure analysis shows the dominant failure moving from process errors (cannot reproduce, out of turns) to **"incorrect implementation" and localization**. Once format is learned, repair quality is the bottleneck that remains.

### Cited Findings
- SWE-Lego failure modes during SFT: early on, "Failed to Reproduce" is the top failure at 38.97%. After epoch 1, "Ran Out of Max Turns" rises to 35.14%. Later, "Incorrect Implementation" and localization errors dominate. The paper separates "read" localization errors (gold files never opened) from "write" ones (right file opened, wrong lines edited). — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2); [SWE-Lego PDF](https://arxiv.org/pdf/2601.01426)
- SWE-Lego error masking: a regex flags terminal error messages, and the agent turn that caused each error is excluded from the loss. Errors from reproduction scripts or test runs are deliberately not masked, so the model still learns to debug. Removing masking costs 2.0 points (8B) and 2.2 points (32B). The model learns from the teacher's recoveries but not from its tool-call mistakes. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- SWE-Lego semi-resolved trajectories (correct file localization, wrong fix) **add +1.2 points** (41.0 → 42.2 for 8B). This is evidence that partial-credit process data teaches localization or process skills even when the final fix is wrong. Dropping "resolved" trajectories that modify tests helps (40.4 → 41.0). — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- "Teaching Agents to Code Reliably" (AWS AI Labs, arXiv 2610.03984, Oct 2026). Base: Qwen3-Coder-30B-A3B-Instruct, mini-SWE-agent. Results: base 31.9% → weighted SFT 35.2% → RL (from SFT) **43.0%**. RL directly from the base reaches 35.9%. pass@8 goes 46.7 → 51.1 → 60.7. — [arXiv HTML](https://arxiv.org/html/2610.03984v1)
  - The behavioural effect of training is that the format/context-overflow rate fell from 20.3% to 10.4% and the median patch size from 4 to 2 lines. The authors say it "is not separated" which trajectory measure carries the effect. — [arXiv HTML](https://arxiv.org/html/2610.03984v1)
  - Swap experiment on correctness: the trained verifier on the base generator gives 31.9 → 36.5, and the trained generator alone gives 38.5. The effects are additive (interaction −0.1, 95% CI [−2.6, 2.4]). Verifier precision rose from 26.8% to 41.7%. — [arXiv HTML](https://arxiv.org/html/2610.03984v1)
  - Leakage flag: training used 230 SWE-bench Verified issues and evaluation the other 270 Verified issues, so the train and test repos overlap. The SFT corpus (5,061 examples) was **self-generated by the base model**, with weights by quality tier (1.0 / 0.6 / 0.25). — [arXiv HTML](https://arxiv.org/html/2610.03984v1)
- The localization-repair gap: agents can touch every file that needs changing and still produce a wrong patch. Perfect edit recall does not imply a correct patch, and different models fail at different stages (some localize well but edit badly). — [Beyond Accuracy arXiv 2511.11012](https://arxiv.org/pdf/2511.11012); [search summary of TRAJEVAL and related work](https://arxiv.org/pdf/2604.07789)
- Repetition is the main behavioural failure of distilled students. In SWE-smith, more than 25% of the 32B student's trajectories contain repeated 10+ action sequences, versus under 4% for the teacher (prior notes). OpenHands LM's card lists looping as a known issue. — [SWE-smith HTML](https://arxiv.org/html/2504.21798); [OpenHands LM card](https://huggingface.co/OpenHands/openhands-lm-32b-v0.1/blob/2487b7e7003291267c8843cfdace9944e545134c/README.md)
- SWE-Gym: the zero-shot 32B base gets stuck in loops about 30% of the time, and SFT reduces this. Much of the 7% → 20.6% jump is plausibly loop and format repair (prior notes). — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- Kimi-Dev argues that skill priors for localization, code editing and self-reflection come from Agentless-style reasoning training and RL, and that agentic SFT mainly adapts those skills to multi-turn tool use. — [Kimi-Dev HTML](https://arxiv.org/html/2509.23045v3)

### Inferences
- **Weak base (2024 Qwen2.5-Coder, Qwen3-8B at under 10%)**: SFT gains of +10-35 points are dominated by learning the scaffold (valid tool calls, not looping, reproducing then editing then submitting). **Strong base (30B-class at about 30%+)**: SFT adds only about +3 points (AWS), and the remaining gains need correctness signals (RL with execution rewards, verifiers, test-writing).
- For Gemma 4 31B, which already has native tool calling, a small LoRA SFT should be judged by whether it cuts the harness's process failures (loops, malformed calls, timeouts, no submit). If the agent's failures are already mostly "wrong fix", expect little gain from SFT. Checking the judge-run failure codebook first would show which regime applies.
- Two cheap loss-side ideas from SWE-Lego carry over to small-data LoRA: mask the turns that produced tool errors, and drop trajectories that edit tests.

### Gaps
- No paper reports a controlled split of SFT gains into "fixed formatting/looping" versus "more correct patches given the same localization". The AWS paper says this explicitly.
- No failure-category breakdown before and after SFT exists for Gemma-family models.

## Q3. Rejection sampling: attempts per task, filtering, gains per round

### Takeaway
Standard practice is to sample a teacher several times per task and keep only trajectories whose patch passes the hidden F2P/P2P tests. Duplicates are capped (SWE-smith: at most 3 per instance), and test-editing or looping trajectories are removed. Partial credit helps slightly (semi-resolved +1.2, weighted tiers). Iterating on the student's own rollouts (self-RFT) is fragile: it regressed in SWE-Gym, and gave small or positive gains only with verifier-weighted filtering.

### Cited Findings
- SWE-smith caps trajectories at 3 per instance because easy instances are over-represented and "hurt performance". Filtered (resolved) data beats random data at 100-1,600 trajectories (prior notes). — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- SWE-Gym's naive self-improvement (868 on-policy trajectories) dropped Lite from 15.3% to 8.7% under OpenHands. With MoatlessTools, 7B gained +3 over two rounds, while 32B plateaued (19.0 → 19.7) (prior notes). — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- SWE-Lego filtering steps: remove "resolved" trajectories that modify tests (+0.6), add semi-resolved ones where the correct files were localized (+1.2), mask the turns that caused tool errors (+2.0 to 2.2), and use a turn-count curriculum (+0.4 to 0.8). The curriculum's difficulty proxy (turn count) correlates with resolve rate at r = −0.95. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- SWE-Lego rollout hygiene: prevent git hacking, handle malformed tool calls, and prune unneeded tools (task_tracker). Pruning raised the valid-trajectory rate from 27% to 30% and cut average turns. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- AWS weighted SFT on **the base model's own** trajectories (tier weights 1.0 / 0.6 / 0.25 by verifier signal, scaled by exploration and step-efficiency terms) gave +3.3 points (31.9 → 35.2). This is a positive self-RFT result on a strong base, but in-distribution (see the Q2 leakage flag). — [arXiv HTML](https://arxiv.org/html/2610.03984v1)
- Han (arXiv 2607.17205): error-retry rate alone is as good a filter as a composite quality score. Quality-based selection matters only at 2k+ trajectories (prior notes). — [arXiv 2607.17205](https://arxiv.org/abs/2607.17205)
- SkyRL-v0 reported its RL gains with about 300 training samples (see Q4), which suggests that task count for RL can be small when the tasks are chosen to be solvable. — [SkyRL v0 notes](https://novasky-ai.notion.site/skyrl-v0)

### Inferences
- A Kaggle-feasible version is self-RFT: run Gemma 4 31B in the competition harness about 2-4 times per training task on non-public repos, keep resolved runs (at most about 2-3 per task) plus optionally "right file, wrong fix" runs at lower weight, mask the turns that produced tool errors, and drop runs that touch tests. Gains will most likely be on the process side, in the +1-4 point range if the base is already competent. That figure is an estimate by analogy with AWS and SWE-Gym, not a measurement.

### Gaps
- No paper reports attempts-per-task versus yield curves for a teacher at the 31B level.
- No multi-round self-RFT results for bases above 30% pass@1, other than AWS's single round.

## Q4. RL for ≤32B agents: results, compute, and whether RL improves correctness

### Takeaway
RL with an execution-based (test-pass) reward reliably adds about +4 to +20 points at 7B-32B. The gains are larger when RL starts from a base with non-trivial solve rates (DeepSWE +19 on Qwen3-32B, SkyRL SA-SWE-32B +15, AWS +7.8 on top of SFT, SWE-Master +3.6 on top of SFT). RL is the method with the clearest claim to improving **correctness** rather than format: the reward is the tests, and the AWS verifier swap isolates part of that. Every recipe needs 8 to 64+ H100/H200s and hundreds of concurrent Docker sandboxes, far beyond 4x L4.

### Cited Findings
- DeepSWE-Preview (Jul 2025), pure RL on Qwen3-32B: 23% → 42.2% pass@1. Compute was 64 H100s for 6 days (prior notes). RL on top of Claude-distilled SFT checkpoints did not improve. — [Together blog](https://www.together.ai/blog/deepswe)
- SkyRL-v0 (NovaSky/Berkeley, May 2025), OpenHands: 7B (from OpenHands-7B-Agent) 11.0% → 14.6% in 16 h on 8xH100. Qwen3-8B (no thinking) 3.6% → 9.4%. Qwen3-14B (thinking) 18.0% → 21.6% in 20 h on 8xH200. About 300 training samples. — [SkyRL v0 notes](https://novasky-ai.notion.site/skyrl-v0); [SkyRL project page](https://sky.cs.berkeley.edu/project/skyrl/)
- SkyRL-Agent (arXiv 2511.16108, Nov 2025): SA-SWE-32B, pure RL from Qwen3-32B, 24.4% → **39.4%** pass@1. It uses an AST-based code-search tool and an async dispatcher (1.55x speedup), with a claimed >2x cost reduction versus comparable models. It reportedly transfers to Terminal-Bench, BrowseComp-Plus and WebArena. Data size and compute are not in the abstract. — [arXiv abs](https://arxiv.org/abs/2511.16108)
- NVIDIA NeMo RL two-stage SWE RL recipe (follows Nemotron 3 Super's SWE recipe) for Qwen3-30B-A3B-Thinking-2507: a single-step "pivot" stage, then end-to-end agentic RL. Resolve rate went from about 23.6% to about 31%. — [NeMo RL docs](https://docs.nvidia.com/nemo/rl/latest/guides/swe-rl-qwen3.html)
- AWS "Teaching Agents to Code Reliably": GRPO (k = 6, no KL, lr 1e-6) with a reward that combines patch correctness (weight 3.0), test verification (1.0: the policy's own test must detect mutants and sibling repairs), edit (0.4) and process (0.2). From SFT: 35.2% → 43.0%. RL from the base alone gives only 35.9%, so **SFT then RL is better than either alone**. — [arXiv HTML](https://arxiv.org/html/2610.03984v1)
- SWE-Master: SFT 57.8% → RL 61.4% (GRPO variant, binary outcome reward), 32B. — [HF papers](https://huggingface.co/papers/2602.03411)
- Self-play SWE-RL (Meta FAIR, arXiv 2512.18552, Dec 2025; ICML 2026): one 32B model (CWM-sft) both injects bugs into real repos (using removal-based and git-history-aware injection) and fixes them. It gains +10.4 on Verified and +7.8 on SWE-Bench Pro over a baseline trained on human-written issues and tests. Full self-play beat injection-only or repair-only training. The figures come from secondary summaries; the arXiv PDF was not checked. — [arXiv abs](https://arxiv.org/abs/2512.18552); [ICML poster](https://icml.cc/virtual/2026/poster/66747)
- Qwen3-Coder (Jul 2025) used "Agent RL" with **20,000 parallel environments** on Alibaba Cloud and named environment scaling as the key challenge. No per-size numbers are on the blog. — [Qwen3-Coder blog](https://qwenlm.github.io/blog/qwen3-coder/)
- SWE-RL (Meta, 70B): a patch-similarity reward with Agentless Mini (prior notes). — [NeurIPS 2025](https://proceedings.neurips.cc/paper_files/paper/2025/hash/7107d4d2e837bde2171c6b71b5bde954-Abstract-Conference.html)
- Unsloth notes that Gemma 4 GRPO cannot use vLLM fast inference (`fast_inference=False`), so rollouts are slow (prior notes). — [Unsloth Gemma 4 guide](https://unsloth.ai/docs/models/gemma-4/train)

### Inferences
- RL is the recipe most clearly tied to fix correctness, but even the cheapest published setup (SkyRL-v0, 8xH100 for about 16 h, 300 tasks, +3.6 points at 7-14B) is around 128 H100-hours. That is several times the Kaggle weekly budget once L4 throughput, Gemma 4's slow GRPO path, and the absence of a Docker sandbox fleet on Kaggle are accounted for. **RL is out of scope for this competition.**

### Gaps
- No RL result for any Gemma model on SWE tasks.
- SkyRL-Agent and SWE-Master compute and task counts were not confirmed from full texts.

## Q5. Distillation from larger teachers: data volumes and results

### Takeaway
Nearly all strong ≤32B SFT results are distillation from a much larger teacher via resolved trajectories: Claude 3.5/3.7, GPT-4o, Qwen3-Coder-480B, GLM-4.6 and MiniMax-M2. The volume-to-result relationship is roughly log-linear: about 500 trajectories gives 20-28% (32B, 2024 bases), about 5k gives 40%, and about 14-18k gives 52% (Qwen3-32B). Public teacher-trajectory corpora now make offline distillation possible without running a teacher.

### Cited Findings
| Recipe | Student | Teacher | Resolved trajectories | Verified pass@1 | Source |
|---|---|---|---|---|---|
| SWE-Gym | Qwen2.5-Coder-32B | GPT-4o, Claude 3.5 | 491 | 7.0 → 20.6 | [SWE-Gym](https://arxiv.org/html/2412.21139v1) |
| SWE-smith | Qwen2.5-Coder-32B | Claude 3.7 | 500 / 5,016 | 28.2 / 40.2 | [SWE-smith](https://arxiv.org/html/2504.21798) |
| Kimi-Dev (agent adaptation) | 72B with Agentless prior | public trajectories | 5k | 48.6 | [Kimi-Dev](https://arxiv.org/html/2509.23045v3) |
| SWE-Lego | Qwen3-8B / 32B | Qwen3-Coder-480B | 14.1k resolved + 4.0k semi | 7.6 → 42.2 / 23.2 → 52.6 | [SWE-Lego](https://arxiv.org/html/2601.01426v2) |
| SWE-Master | Qwen2.5-Coder-32B (and 4B) | GLM-4.6, MiniMax-M2 | not confirmed | 57.8 (SFT) | [SWE-Master](https://huggingface.co/papers/2602.03411) |
| Nebius | Qwen3-30B-A3B | Qwen3-Coder-480B | 32k successful | 50.3 | prior notes |
| NVIDIA Open-SWE-Traces | Qwen3-30B-A3B | mixed | 207k | 61.7 | prior notes |

- DeepSWE: RL on top of Claude-distilled SFT checkpoints did not improve, which suggests distillation and RL can conflict. AWS and SWE-Master found SFT then RL works. — [Together blog](https://www.together.ai/blog/deepswe); [AWS](https://arxiv.org/html/2610.03984v1)

### Inferences
- A 32B dense student roughly needs 10k+ teacher trajectories to reach about 50%. With 32k context and about 1-2k trajectories as the Kaggle-feasible volume, expect the SWE-smith-500 to SWE-smith-5k regime of gains *over a weak base*. Over Gemma 4 31B, which is likely already well above those 2024 bases, the net effect could be small or negative (see Q6).

### Gaps
- No distillation result for a 31B student whose zero-shot score is already about 35-50% on the target scaffold.

## Q6. Data scaling laws, minimum data for a gain, and generalization to unseen repos

### Takeaway
Resolve rate grows roughly log-linearly with trajectory count (Skywork, Klear, SWE-smith) and with repo count (SWE-smith, at fixed 700 trajectories). The smallest published measurable gains are about 300 tasks (RL, SkyRL), about 500 trajectories (SFT), and 2.2k trajectories (+5.6 on Qwen3-8B). The **generalization evidence is the most important new finding**. An Aug 2026 study tested seven public SWE-bench-tuned checkpoints and found they gain +13 to +33 points on SWE-bench but **mostly degrade on held-out repair/completion tasks**: OpenHands LM 32B lost 33.4 points on Django program repair. DeepSWE (pure RL) was the only checkpoint that improved on held-out repair (+4.5).

### Cited Findings
- "Don't Claim Benchmark-Oriented Optimization Improves General Coding" (arXiv 2608.13566, Aug 2026): changes versus base on held-out Django 4.0.4 method generation / completion / **program repair** and LiveCodeBench. — [alphaXiv](https://www.alphaxiv.org/abs/2608.13566.md)
  - OpenHands LM 32B: SWE-bench +30.2, Django repair **−33.4**, LCB −2.3
  - Skywork-SWE 32B: +31.0, repair −5.6
  - SWE-agent-LM-32B (SWE-smith): +33.2, repair −7.2
  - R2EGym-32B-Agent: +27.4, repair −6.7
  - SWE-agent-LM-7B: +13.4, generation −47.1, completion −48.8, repair −16.2
  - DeepSWE-Preview (RL only): +19.2, repair **+4.5**, completion +0.8
  - Overall, public checkpoints showed 18 degradations versus 10 improvements across 28 out-of-domain comparisons. The authors' own LoRA fine-tunes of Qwen2.5-Coder-7B/32B improved on their trained task but degraded in 13 of 18 cross-task comparisons. Caveats: single greedy runs, one Django snapshot, and a non-agentic evaluation format.
- Scores drop on unseen code: SWE-Bench Pro (held-out and commercial repos) has top models at about 23% versus 70%+ on Verified. One contamination study finds accuracy consistently below 53% on repos outside SWE-bench. — [Scale SWE-Bench Pro](https://scale.com/blog/swe-bench-pro); [SWE-Bench Illusion](https://arxiv.org/html/2506.12286v4)
- Git-hacking inflation: Docker images built before 2025-09-03 can contain the ground-truth commits in git history. The gap between hack and hack-free scores is 2.2 points (8B) and **5.0 points (32B)** for SWE-Lego. Earlier reported numbers may be inflated by this. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- Self-play SWE-RL improved both Verified (+10.4) and SWE-Bench Pro (+7.8), which is evidence that RL on self-generated bugs transfers to held-out repos. — [arXiv abs](https://arxiv.org/abs/2512.18552)
- SWE-smith: repo-specialist training helps the target repo (SymPy 42.4 vs 33.3) with "a modest loss elsewhere", and performance grows log-linearly with repo count at fixed data. — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- SWE-Lego: adding synthetic instances (5 per repo) on top of real data improves both valid-trajectory yield and resolve rate. Synthetic bugs are smaller and more logic-heavy than real ones (Q1). — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- Devstral and DeepSWE removed SWE-bench repos from training for decontamination. — [VentureBeat](https://venturebeat.com/ai/mistral-ai-launches-devstral-powerful-new-open-source-swe-agent-model-that-runs-on-laptops/); [Together blog](https://www.together.ai/blog/deepswe)

### Inferences
- The competition's hidden set comes from private repos, the same setting where SFT checkpoints are shown to regress on held-out repair. **SFT on a narrow trajectory set can hurt general repair ability.** The safeguards are: (a) diverse repos, (b) evaluation on held-out *sources* (the repo's OOD-45 protocol is exactly right), and (c) keeping the adapter small or low-rank, trained for few epochs, so it adapts behaviour without overwriting knowledge.
- Local scores on public SWE-bench-derived tasks may be inflated by memorization and git history. Check that harness images strip future commits.

### Gaps
- No study measures agentic (not single-shot) held-out-repo performance before and after SFT for the same model across many repos.
- The minimum data for a gain on a base that is already strong is unknown.

## Q7. LoRA/QLoRA versus full fine-tuning for agentic SWE

### Takeaway
There is still **no head-to-head LoRA versus full fine-tuning comparison on SWE-bench resolve rate**. Every frontier SFT recipe (SWE-Lego, SWE-smith, Skywork, SWE-Gym OpenHands) uses full fine-tuning on H100s with 32-128k context. LoRA precedents are SWE-Gym's MoatlessTools 32B agent (r = 64, one H100, prior notes) and the Aug 2026 generalization study's LoRA fine-tunes. The latter improved in-task and degraded cross-task, much like the fully fine-tuned public checkpoints, so LoRA did not prevent the transfer loss.

### Cited Findings
- SWE-Lego: full-parameter SFT, LoRA not used. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- Benchmark-optimization study: LoRA fine-tunes of Qwen2.5-Coder-7B/32B on repair data gave +8.9 (32B) and +23.1 (7B) on held-out Django repair. Fine-tunes on *other* tasks lost up to −22.8 on repair. LoRA does not stop interference between tasks. — [alphaXiv 2608.13566](https://www.alphaxiv.org/abs/2608.13566.md)
- SWE-Gym MoatlessTools 32B used LoRA r = 64 on one H100 and was comparable to the full fine-tuning variant; Thinking Machines found LoRA matches full fine-tuning on small/medium SFT datasets (prior notes). — [SWE-Gym](https://arxiv.org/html/2412.21139v1); [Thinking Machines](https://thinkingmachines.ai/blog/lora/)

### Inferences
- With 1-2k trajectories, LoRA should be close to full fine-tuning in capacity terms. The binding constraints on Kaggle are context length (trajectories of 16-32k tokens) and the QLoRA-to-QAT-W4A16 mismatch, not LoRA versus full fine-tuning.

### Gaps
- No SWE agent result for QLoRA, for a 4-bit base, or for serving an adapter on a QAT base.

## Q8. Generating training data without large compute

### Takeaway
Three routes, from cheapest to most expensive. (1) Reuse public teacher corpora: Nebius 32k successful, SWE-smith 5k, Kwai-Klear 66k, NVIDIA 207k, SWE-Lego 18k, SWE-Fixer 110K issue/patch pairs. These need re-rendering into the target tool schema. (2) Synthetic bug injection in a handful of repos (SWE-smith, Self-play SWE-RL), with tasks graded by existing tests. (3) Self-rollouts of the target model in the real harness. Environment construction (Docker images with working tests) is the main cost in every published pipeline.

### Cited Findings
- SWE-Lego mixes real PRs with about 5 synthetic bug-injection instances per repo across 3,251 repos. Synthetic instances are cheaper and raise trajectory yield. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)
- Self-play SWE-RL: bug injection by removing code or reverting history (git log) gave harder, more varied bugs than naive "inject a bug" prompting, which produced trivial ones. — [Moonlight review](https://www.themoonlight.io/review/toward-training-superintelligent-software-agents-through-self-play-swe-rl); [arXiv abs](https://arxiv.org/abs/2512.18552)
- SWE-Fixer's 110K issue/patch dataset (internlm/SWE-Fixer-Train-110K) supports a non-agentic retrieval-plus-edit pipeline with only 2 model calls per instance, so no environment is needed for SFT data. — [HF papers](https://huggingface.co/papers/2501.05040)
- Lingma SWE-GPT built process-centric training data from real code-submission activity (repo understanding → localization → patch), with no agent rollouts. — [arXiv abs](https://arxiv.org/abs/2411.00622)
- SWE-Lego's practical hygiene: prune unused tools, handle malformed calls, and block git-history hacking during rollouts. — [SWE-Lego HTML](https://arxiv.org/html/2601.01426v2)

### Inferences
- With about 2 weeks left, the only realistic route is (1) with a strict filter, plus optionally a small (3) top-up. Route (2) requires building and validating test environments, and is too slow for this deadline.

### Gaps
- No cost figures (GPU-hours or $) for environment construction in SWE-Lego or SWE-Master.

## Q9. Fine-tuning results specifically for Gemma (2/3/4) on coding agents

### Takeaway
**None found.** Across these searches and the prior notes, no paper, model card or blog reports SWE-bench-style agent fine-tuning of any Gemma model. Every result above uses Qwen, Llama, Mistral or CWM backbones.

### Cited Findings
- Gemma 3 LoRA work found is limited to small code-completion demos (Gemma 3 270M) and math LoRA studies, with no agentic SWE evaluation. — [W&B Gemma 3 270M report](https://wandb.ai/byyoung3/test_api/reports/Fine-tuning-Gemma-3-270M-for-Python-code-proficiency--VmlldzoxNDM0NDY0OA); [arXiv 2602.04998](https://arxiv.org/pdf/2602.04998)
- Gemma 4 training tooling (Unsloth templates, VRAM, bugs) is covered in the prior notes. — [Unsloth Gemma 4 guide](https://unsloth.ai/docs/models/gemma-4/train)

### Inferences
- Any Gemma 4 LoRA result in this competition is novel territory. Transferring the Qwen-based numbers above is an analogy, not evidence. Gemma's chat template, thinking channel and tool-call format differ from Qwen's, so data re-rendering errors are a bigger risk than usual.

### Gaps
- No Gemma-family SWE-agent fine-tuning result, LoRA or full, at any size.
