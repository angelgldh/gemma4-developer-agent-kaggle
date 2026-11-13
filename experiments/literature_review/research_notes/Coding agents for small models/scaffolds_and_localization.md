# Scaffolds and Repository Localization for SWE-bench-style Agents (small-model emphasis)

Context: the target is a declarative Google ADK YAML agent on a 4-bit Gemma 4 model (31B or E4B). Tools are fixed (run_command, read_file, edit_file, write_file, submit_patch, get_status, plus get_code_neighbors, search_similar_code, get_code_subgraph). The budget is about 6 minutes and about 28 tool calls per task, offline. Research date: 2026-11-12. Tool-call budget for this research was about 17 fetches/searches, so some papers are covered from abstracts only. Those are marked.

## Q1. What do the main scaffolds report, and what do ablations show about single vs multi-agent and fixed pipelines vs free agents?

### Takeaway
Interface design (ACI) matters as much as scaffold topology. A well-designed single ReAct loop with compact, guarded tools beat a raw shell loop by +7 pts with GPT-4 Turbo. Fixed pipelines (Agentless) matched or beat 2024 free agents at much lower cost, by using hierarchical localization plus sampling plus test-based selection. Multi-agent and search systems (MASAI, SWE-Search) report gains, but those numbers come with more compute and without clean single-vs-multi ablations.

### Cited Findings
**SWE-agent / ACI (arXiv 2405.15793, v1 May 2024, v3 Nov 2024; GPT-4 Turbo and Claude 3 Opus)**
- SWE-agent resolved 12.47% on full SWE-bench (GPT-4 Turbo) and 10.46% (Claude 3 Opus). On SWE-bench Lite it resolved 18.00% (GPT-4 Turbo) and 13.00% (Claude 3 Opus) — [SWE-agent paper](https://arxiv.org/html/2405.15793v3)
- The shell-only baseline (GPT-4 Turbo) scored 11.00% on Lite, and 7.33% without a demonstration — [SWE-agent paper](https://arxiv.org/html/2405.15793v3)
- ACI ablations on Lite (GPT-4 Turbo, default 18.0%) — [SWE-agent paper](https://arxiv.org/html/2405.15793v3):
  - Editor: edit without linting 15.0 (−3.0); no edit command 10.3 (−7.7).
  - Search: summarized search (default) 18.0; iterative search (step through matches) 12.0 (−6.0); no search tools 15.7 (−2.3). Iterative search is *worse than no search*: agents paged through every match and exhausted budget or context.
  - File viewer: 100-line window (default) 18.0; 30 lines 14.3 (−3.7); full file 12.7 (−5.3).
  - Context: last 5 observations (default) 18.0; full history 15.0 (−3.0); no demonstration 16.3 (−1.7).
- Failure mode: repeatedly editing the same snippet, usually after an edit that introduced a syntax error. The linting guardrail targets this — [SWE-agent paper](https://arxiv.org/html/2405.15793v3)
- Resolved runs are shorter. Successful GPT-4 Turbo runs had a median of 12 steps and $1.21, against a mean of 21 steps and $2.52 for unsuccessful runs. 93% of resolved instances were submitted before the budget ran out, against 69% overall. The authors conclude that raising the budget is unlikely to help much — [SWE-agent paper](https://arxiv.org/html/2405.15793v3)

**Agentless (arXiv 2407.01489, Jul 2024, v2 Oct 2024; GPT-4o-2024-05-13)**
- The pipeline is localization → repair → patch validation. The LLM never chooses actions or uses complex tools. It scored 32.00% on Lite (96/300) at about $0.70 and about 78K tokens per issue, the best open-source result at the time — [Agentless](https://arxiv.org/html/2407.01489v2)
- Repair: ±10 lines of context per edit location, 10 samples per location set across 4 location sets, giving 40 candidates in Search/Replace diff format. Gains plateau around 40 samples. Oracle selection across the samples would solve 126 issues (42.0%) — [Agentless](https://arxiv.org/html/2407.01489v2)
- Selection ablation: majority vote alone 25.67%; plus regression-test filtering 27.00%; plus LLM-generated reproduction-test filtering 32.00% (about +$0.25). Reproduction tests are often unreliable: with the gold patch applied, only 94 of 300 tests correctly reported "resolved" — [Agentless](https://arxiv.org/html/2407.01489v2)
- Agentless trails agent tools on issues that give no location clues. The authors attribute this to agents' code-search ability — [Agentless](https://arxiv.org/html/2407.01489v2)

**AutoCodeRover (arXiv 2404.05427, Apr 2024, ISSTA 2024)**
- Uses AST-aware iterative search over classes and methods, plus spectrum-based fault localization when tests exist. Scored 19% on Lite at about $0.43 per task (abstract only; the model is not named there) — [AutoCodeRover](https://arxiv.org/abs/2404.05427)

**MASAI (arXiv 2406.11638, Jun 2024)**
- A modular multi-agent design with sub-agents that have separate objectives. Scored 28.33% on Lite. The authors claim it avoids long trajectories, which reduces cost and extraneous context, but the abstract gives no cost savings and names no model — [MASAI](https://arxiv.org/abs/2406.11638)

**SWE-Search (arXiv 2410.20285, Oct 2024, v6 Apr 2025)**
- Adds MCTS to an SWE-agent, with a Value Agent for feedback and a Discriminator Agent running multi-agent debate. Reports a 23% relative gain averaged across five models over agents without MCTS. Performance scales with more inference compute. The abstract gives no overhead numbers — [SWE-Search](https://arxiv.org/abs/2410.20285)

**Kimi-Dev (arXiv 2509.23045, Sep 2025, v3 Dec 2025)**
- Trained on an Agentless-style workflow, it reaches 60.4% on SWE-bench Verified, the best workflow-based result reported. After SFT on 5k public trajectories, the same model reaches 48.6% pass@1 inside SWE-Agent frameworks. The authors frame agentless training as a "skill prior" for agents — [Kimi-Dev](https://arxiv.org/abs/2509.23045)

**mini-swe-agent / bash-only**
- The official SWE-bench "Bash Only" leaderboard runs every model in mini-SWE-agent: a minimal bash-only ReAct loop with no extra tools, on Verified (500 instances). Results from 1.x (actions parsed from text) and 2.x (tool calling) are not directly comparable — [SWE-bench Bash Only](https://www.swebench.com/bash-only.html) (page returned 404 at fetch time; description from search snippet), [Vals.ai archive](https://www.vals.ai/benchmarks/swebench)

### Inferences
- In this competition's tool set, the ACI lessons map onto prompt and tool-use rules, because the tools themselves are fixed:
  - Read files in windows of about 100 lines, not whole files.
  - Use grep summaries (`grep -rn ... | head`, `grep -l`) instead of paging through matches.
  - Run a syntax or compile check after each edit (`python -m py_compile`), which emulates the lint guardrail.
  - Keep history short, if ADK allows it.
- The Agentless result says a fixed sequence of localize, then edit, then verify gets most of the value without free planning. A single ADK agent whose prompt enforces phases is feasible. Agentless-style sampling of 40 patches with test-based selection is not feasible in 6 min and 28 calls.
- Strong 2025 results (Kimi-Dev, Devstral) come from *training*, not from scaffold complexity.

### Gaps
- OpenHands/CodeAct paper numbers, CodeR (multi-agent task graphs), and Moatless Tools' own published numbers were not fetched (budget).
- Kimi-Dev's parameter count is not on the abstract page. I recall a 72B Qwen2.5 base, but this is unverified.
- I found no clean controlled ablation of single vs multi-agent with the same model and tools. MASAI and SWE-Search do not isolate this in their abstracts.
- I could not retrieve small-model (<40B) entries on the bash-only leaderboard because the page returned 404.

## Q2. For small models (7B-32B), which scaffold gave the best results and why?

### Takeaway
Untuned small models do very poorly in free-form long-horizon agents (OpenHands, zero-shot Qwen2.5-Coder: 1-7%). They do much better in constrained workflows (MoatlessTools zero-shot: 7B 7%, 32B 19% on Lite). The failures are dominated by loops and empty patches. Fine-tuned models close the gap in free agents (SWE-agent-LM-32B 40.2%, Devstral Small 24B 46.8-53.6% on Verified), but repetition remains their main pathology.

### Cited Findings
**SWE-Gym (arXiv 2412.21139, Dec 2024, ICML 2025; Qwen2.5-Coder-Instruct 7B/14B/32B)**
- OpenHands resolve %, zero-shot → fine-tuned on 491 trajectories (100 turns or 32k context):
  - Lite: 7B 1.0→10.0, 14B 2.7→12.7, 32B 3.0→15.3.
  - Verified: 7B 1.8→10.6, 14B 4.0→16.4, 32B 7.0→20.6.
  - Source: [SWE-Gym](https://arxiv.org/html/2412.21139v2)
- Zero-shot behaviour in OpenHands. "Stuck in loop" means the same action three times in a row — [SWE-Gym](https://arxiv.org/html/2412.21139v2):
  - Loop rates: 7B 47.0% on Lite and 39.6% on Verified; 32B 29.4% on Verified.
  - Empty-patch rates: 27-50%.
  - Lower loop rates coincide with lower empty-patch rates.
- MoatlessTools (a constrained workflow, 10k-token context) on Lite — [SWE-Gym](https://arxiv.org/html/2412.21139v2):
  - Zero-shot: 7B 7.0% (56.3% empty patches); 32B 19.0%.
  - After 2 rounds of rejection-sampling fine-tuning: 10.0% (7B) and 19.7% (32B).
- The authors attribute MoatlessTools' zero-shot advantage (7 vs 1.0 at 7B, 19 vs 3.0 at 32B) to its constrained action space and predefined workflow. That shortens the horizon and reduces the planning burden. OpenHands makes the model plan over long horizons, which small models struggle with and which leads to loops. This is a comparison of reported configurations, not a controlled ablation — [SWE-Gym](https://arxiv.org/html/2412.21139v2)
- Self-improvement on OpenHands failed: adding 868 on-policy trajectories dropped 32B on Lite from 15.3% to 8.7% — [SWE-Gym](https://arxiv.org/html/2412.21139v2)
- Best-of-N with a learned verifier — [SWE-Gym](https://arxiv.org/html/2412.21139v2):
  - OpenHands 32B on Verified: pass@8 37.8%, pass@16 42.8%. Verifier-selected best@16 32.0%.
  - Moatless 32B on Lite at k=8: 19.7% → 26.3%.
  - The 7B verifier plateaus after about k=4.

**SWE-smith (arXiv 2504.21798, Apr 2025; SWE-agent scaffold, 75 steps, temperature 0)**
- SWE-agent-LM-7B scored 15.2% on Verified. SWE-agent-LM-32B (Qwen2.5-Coder base, 5K Claude 3.7 trajectories) scored 40.2% on Verified and 30.7% on Lite — [SWE-smith](https://arxiv.org/html/2504.21798v2)
- Repetition: more than 25% of 32B trajectories contain a run of at least 10 identical commands, against under 4% for Claude 3.7. A run of length 10 means about 89% failure. About 73% of the longest repeated runs are `str_replace_editor view` calls — [SWE-smith](https://arxiv.org/html/2504.21798v2)
- 53% of the 32B model's failures hit cost, call, or time limits, often *while still localizing or reproducing*. Simple scaffold interventions reduced repetition but did not improve resolve rate — [SWE-smith](https://arxiv.org/html/2504.21798v2)
- On tasks both models solved, the 32B model needed 24.8 steps on average, against 25.6 for Claude 3.7 — [SWE-smith](https://arxiv.org/html/2504.21798v2)
- Repository specialization helps. On SymPy, specialist tuning scored 42.4% against 33.3% — [SWE-smith](https://arxiv.org/html/2504.21798v2)

**Devstral (Mistral + All Hands; 24B)**
- Devstral Small (May 2025) scored 46.8% on Verified with OpenHands, with no retrieval tool and no multi-sample voting. It beat DeepSeek-V3 and Qwen3-235B-A22B on the same scaffold — [OpenHands blog](https://openhands.dev/blog/devstral-a-new-state-of-the-art-open-model-for-coding-agents), [Devstral report](https://arxiv.org/html/2509.25193v1)
- Devstral Small 1.1 (Jul 2025) scored 53.6% on Verified. These are developer-reported numbers — [Mistral](https://mistral.ai/fr/news/devstral-2507/)

### Inferences
- An untuned Gemma 4 E4B is likely to behave like the zero-shot Qwen 7B rows: heavy looping and empty patches. A constrained, phase-scripted single agent is the safer design. Hard guards in the prompt also matter: never repeat a command, never view the same range twice, edit by call N. The 31B model sits closer to the 32B rows, and still loops about 30% of the time zero-shot.
- 28 tool calls is roughly the step count of a successful SWE-smith or SWE-agent run (12-25 steps). That leaves no slack for exploration loops. Budgeting by phase (for example ≤10 calls to localize, ≤8 to edit, ≤6 to verify, then submit) is consistent with the evidence that long runs mostly fail.
- LoRA adapters are allowed in the competition. The SWE-Gym and SWE-smith results show that even about 500-5k trajectories give large gains (+9 to +14 pts at 7-32B). Generating such trajectories offline for Gemma would be a training project in its own right.
- Best-of-N and verifiers give large gains, but they are infeasible under 6 min per task unless the harness runs parallel attempts.

### Gaps
- No published numbers for Gemma (any version) in these scaffolds were found.
- The 4-bit quantization effects on agentic SWE performance were not covered by any source fetched.
- The SWE-smith appendix with the exact anti-repetition interventions was not read.

## Q3. Localization: how much failure is localization, and grep vs code graph vs embedding retrieval?

### Takeaway
Localization is a large failure share. Only about 70% of Agentless patches touch the right file, and fine-tuned 32B agents fail mostly while still localizing. Code-graph methods give consistent but modest end-to-end gains for strong models (+2 to +2.7 pts with RepoGraph), and large localization-accuracy gains for small fine-tuned or graph-guided models (LocAgent 92.7% file-level with fine-tuned Qwen-32B; CoSIL 43% top-1 function-level with Qwen-32B). Embeddings alone are weaker than LLM-guided ranking but help in combination.

### Cited Findings
- Agentless localization accuracy (GPT-4o) — [Agentless](https://arxiv.org/html/2407.01489v2):
  - Correct-location rates: 69.7% file, 52.0% function, 35.3% line.
  - File-level hit rates: LLM prompting over the repo tree 78.67%; embedding alone 67.67% (70.33% with irrelevant folders filtered); combined 81.67%.
  - Skeleton views (signatures only) beat full files for element selection: 58.33% against 53.67%, at $0.02 against $0.15.
  - Merged multi-sample edit locations reached 56.33%, against 50.67% greedy.
- SWE-smith-32B: 53% of failures hit limits, often during localization or reproduction — [SWE-smith](https://arxiv.org/html/2504.21798v2)
- RepoGraph (arXiv 2410.14684, Oct 2024 / v2 Mar 2025) — [RepoGraph](https://arxiv.org/html/2410.14684):
  - Graph design: a line-level graph built with tree-sitter, with definition and reference nodes, invoke and contain edges, and stdlib and third-party calls filtered out. Retrieval takes the k-hop ego-graph around a search term.
  - Gains on Lite as a plug-in:
    - Agentless/GPT-4o 27.33→29.67
    - AutoCodeRover/GPT-4 19.00→21.33
    - SWE-agent/GPT-4o 18.33→20.33
    - Agentless/Claude-3.5 27.67→30.33
    - SWE-agent/Claude-3.5 23.00→25.33
    - plain RAG/GPT-4 2.67→5.33
  - Token overhead: about +5-7K tokens for Agentless and AutoCodeRover, about +20K for SWE-agent.
  - k=1 hop flattened scored 29.67, against 26.00 for k=2. *More graph context hurt.*
- LocAgent (arXiv 2503.09089, Mar 2025) — [LocAgent](https://arxiv.org/abs/2503.09089):
  - Builds a heterogeneous directed graph of files, classes, and functions, with import, invoke, and inherit edges, and the agent searches it with multi-hop tools.
  - Fine-tuned Qwen-2.5-Coder-Instruct-32B reaches up to 92.7% file-level accuracy, comparable to SOTA proprietary models, at about 86% lower cost.
  - Downstream resolution improves 12% at Pass@10.
  - Abstract only; 7B numbers not retrieved.
- CoSIL (arXiv 2503.22424, Mar 2025) — [CoSIL](https://arxiv.org/html/2503.22424v2):
  - LLM-driven iterative search: a module call graph, expanded into a function call graph. Implemented on Qwen2.5-Coder 7B/14B/32B.
  - Top-1 function-level accuracy with 32B: 43.3% on Lite and 44.6% on Verified.
  - Self-reported gains over baselines including OrcaLoca: file top-1 +2.9-34.6%, function top-1 +8.6-98.2% (relative ranges, self-reported).
- OrcaLoca: one search snippet reports a 65.33% function match rate on Lite. This is a different metric from CoSIL's top-1, and was not verified from the primary source — [search result via CoSIL listing](https://arxiv.org/html/2503.22424v2)
- SWE-agent's ablation found search tool *design* matters more than having search. Summarized search 18.0, no search 15.7, iterative search 12.0 — [SWE-agent paper](https://arxiv.org/html/2405.15793v3)

### Inferences
- The competition's `get_code_neighbors` and `get_code_subgraph` are RepoGraph/LocAgent-like. Evidence suggests:
  - Use 1-hop neighborhoods of a seed symbol found by grep or traceback, not large subgraphs, because k=2 hurt in RepoGraph.
  - Treat graph calls as a cheap 1-3-call step after a grep seed, not as the main exploration loop.
- `search_similar_code` (embeddings) is best used as a candidate-file *supplement* to LLM or grep ranking, as Agentless combined them (+3 pts file hit over prompting alone). It is useful when the issue names no files or symbols.
- Skeleton or signature views beat full-file reads for choosing functions. Emulate them with `grep -n "def \|class " file` before reading windows.
- Under 28 calls, a localization phase of about 6-10 calls is realistic: grep for issue keywords or traceback frames, then 1-2 graph or similarity calls, then a windowed read.

### Gaps
- I found no direct head-to-head of grep vs graph vs embeddings for the *same small model* in a free agent, measured on end-to-end resolve rate.
- CodeRAG was not covered.
- OrcaLoca's own paper numbers were not fetched.
- The share of failures attributable to localization for small models is not quantified beyond SWE-smith's "53% hit limits, often while localizing".

## Q4. Do sub-agents (separate localizer or reviewer) help small models, and at what cost?

### Takeaway
The evidence is indirect. Modular and multi-agent systems (MASAI 28.33% Lite; SWE-Search +23% relative) and separate localizers (LocAgent, CoSIL feeding a repair stage) report gains. Their main mechanism is shorter, focused contexts per stage. No source quantified the token or time cost for small models in a budget comparable to 6 min and 28 calls. Best-of-N verifiers help a lot, but they need multiple full attempts.

### Cited Findings
- MASAI claims sub-agents avoid long trajectories, reducing cost and extraneous context. Its Lite score is 28.33%, but the abstract does not quantify the cost — [MASAI](https://arxiv.org/abs/2406.11638)
- SWE-Search: value and discriminator agents with MCTS give +23% relative across 5 models, scaling with more compute. No overhead numbers — [SWE-Search](https://arxiv.org/abs/2410.20285)
- Localization as a separate stage: LocAgent's localizer improves downstream Pass@10 by 12%. Agentless's separate localization stage plus repair costs about $0.70 per issue in total — [LocAgent](https://arxiv.org/abs/2503.09089), [Agentless](https://arxiv.org/html/2407.01489v2)
- Verifier or reviewer as a selector: SWE-Gym 32B best@16 scored 32.0% against 20.6% pass@1 on Verified. A 7B verifier plateaus at about k=4 — [SWE-Gym](https://arxiv.org/html/2412.21139v2)
- SWE-agent found that keeping only the last 5 observations beat full history (18.0 vs 15.0). This is the same "shorter context" mechanism that sub-agents exploit — [SWE-agent paper](https://arxiv.org/html/2405.15793v3)

### Inferences
- Feasibility under about 28 calls and 6 min:
  - A localizer sub-agent with its own fresh context, returning a short "file:function:lines + hypothesis" summary to an editor agent, is plausible in ADK and mirrors MASAI and Agentless. Each sub-agent hand-off costs model turns, so cap the localizer at about 8-10 calls.
  - A reviewer sub-agent that only reads the diff and test output adds 1-2 turns. It may catch empty or out-of-scope patches. Generation-heavy best-of-N is not feasible.
- For E4B, isolated short contexts are probably more valuable than for 31B, given the loop rates of small models and the benefit of short history. This is inferred, not measured.

### Gaps
- I found no source measuring sub-agent token or time overhead for 7-32B models.
- I found no ablation of "single agent vs localizer+editor" with the same small model and the same total budget.
- ADK-specific overheads (sub-agent transfer cost in tool-call budget) are not covered in the literature.
