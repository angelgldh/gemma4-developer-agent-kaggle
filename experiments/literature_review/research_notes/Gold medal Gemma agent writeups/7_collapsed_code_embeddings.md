# Write-up 7: "Collapsed Code Embeddings and the Limits of Localisation in Small Gemma 4 Agents" (Pınar Aksoy, Northeastern University; Kaggle handle xpinara; Paper Track, Nov 12 2026)

Source conventions:
- [W7] = the write-up page text pasted by the user into `data/write_ups/raw/writeup7.md` (Kaggle write-up https://www.kaggle.com/w/125797, DOI 10.34740/kaggle/w/125797, CC BY 4.0). It is the only source actually read.
- Linked artefacts: notebook https://www.kaggle.com/code/xpinara/collapsed-code-embeddings-reproduction and dataset https://www.kaggle.com/datasets/xpinara/collapsed-code-embeddings. WebFetch of both returned only the page title (the pages render with JavaScript), so their contents (code, label files, sizes) were **not** read. The attached `paper.pdf` was not in the paste and was not read either. Figures 1-7 were images and are not in the paste; only their captions are.
- Every number below is quoted from [W7] unless it is marked as an inference.

## 1. Which embeddings, what "collapse" means, and the measurements

### Takeaway
The competition's 256-dimensional per-node embeddings (one vector per function or class in each snapshot's code graph) are nearly collapsed. Their effective rank is 2.7-6.4 out of 256 in all 127 snapshots, and two random nodes have a median mean cosine of 0.81. Used the way `search_similar_code` uses them, they cut function-level hit@5 roughly in half compared with plain BM25 (0.422 to 0.198). About two-thirds of that loss comes from the tool's design, not from the collapse.

### Cited Findings
- **The artefacts.** For each task's base commit the competition releases a graph whose nodes are functions and classes, each with its source code and a 256-dimensional embedding. The 129 public tasks use 127 distinct snapshots. The three tools built on them are `search_similar_code`, `get_code_neighbors` and `get_code_subgraph`. — [W7](https://www.kaggle.com/w/125797)
- **How collapse was measured.** The author L2-normalised each snapshot's embeddings, centred them and computed their singular values. Effective rank = exp(entropy of the normalised squared singular values); it equals the number of dimensions when variance is spread evenly. — [W7](https://www.kaggle.com/w/125797)
- **Effective rank** is 2.7 to 6.4 (median 5.7) out of 256 in all 127 snapshots. — [W7](https://www.kaggle.com/w/125797)
- **The first five principal components explain 90-96% of the variance.** — [W7](https://www.kaggle.com/w/125797)
- **Mean pairwise cosine similarity** is 0.81 (median over snapshots); Rich 0.90, FastAPI 0.77. — [W7](https://www.kaggle.com/w/125797)
- A modern embedder (gte-modernbert) spreads the same snapshot's variance over far more directions. This is shown in Figure 2c on the 1,156 non-test nodes of one Rich snapshot; the figure's exact numbers are not in the paste. — [W7](https://www.kaggle.com/w/125797)
- **Two graph defects besides the embeddings.** The graph has a single edge type, `calls`, which encodes both calls and class-method containment, and it contains no async functions. — [W7](https://www.kaggle.com/w/125797)
- **How the similarity tool works.** It cannot embed free text. It finds the node whose name or words match the query and returns that node's nearest neighbours. The author reproduced this as "expand from BM25's top hit with the released vectors". — [W7](https://www.kaggle.com/w/125797)
- **Effect on retrieval, compared with BM25 alone:**
  - hit@5 falls from 0.422 to 0.198 (−0.224, 95% CI [−0.310, −0.147], Holm-adjusted McNemar p = 2×10⁻⁵).
  - hit@10 falls from 0.526 to 0.233 (p_adj = 5×10⁻⁷).
  - — [W7](https://www.kaggle.com/w/125797)
- **Splitting the cause between tool design and collapse:**
  - The same expansion with modern vectors also falls below BM25 (hit@5 0.259 with gte-modernbert, 0.284 with bge-small), so "about two-thirds of the loss comes from the tool's design: it ranks the neighbours of one node instead of matching the issue text."
  - The released vectors still lose more than modern ones (hit@10 0.233 vs 0.310; McNemar p = 0.022-0.035).
  - — [W7](https://www.kaggle.com/w/125797)
- **Repair attempts on the released vectors fail.** Centring, removing the top five principal components, or whitening each snapshot does not close the gap (hit@5 0.18-0.21). — [W7](https://www.kaggle.com/w/125797)
- **A concurrent entry agrees.** "What Actually Limits a Small-Model SWE Agent?" reports an effective rank of 2.7-4.8 for the raw vectors in all 127 snapshots. The difference from this paper's 2.7-6.4 is not explained in [W7]; possibly the other entry did not normalise or centre first (unclear). — [W7](https://www.kaggle.com/w/125797)

### Inferences
- The "repaired embeddings" in the title are **not** a repair of the released vectors: post-hoc repair (centring, PCA removal, whitening) failed. The fix is re-embedding with a different off-the-shelf model (bge-small or gte-modernbert) and, above all, matching the issue text directly instead of expanding neighbours.
- This independently confirms our decision to remove the embedding and graph tools. Even with good vectors, the tool's "neighbours of the best name match" design loses to BM25.
- The single untyped `calls` edge explains why graph expansion (PageRank) hurts in their results (section 2).

### Gaps
- The embedding model that produced the released vectors is not named in the paste.
- The values in Figure 2 (per-snapshot ranks, cosine histograms, variance curves) are not in the paste.

## 2. The localisation benchmark: design, metrics, baselines, all numbers

### Takeaway
The benchmark turns the 129 public tasks into a localisation test: rank about 1,150 non-test graph nodes using only the problem statement, and score hit@k against gold nodes mapped from the reference patch. BM25 reaches 0.17 hit@1 and 0.42 hit@5. A BM25 + gte-modernbert hybrid reaches 0.24 and 0.53. Gemma reranking of the hybrid's top 20 reaches 0.41 hit@1 (E4B), 0.46 (E4B with thinking) and 0.54 (31B). The released-embedding tool is worst at hit@5 (0.20). The gains replicate on 295/300 SWE-bench Lite tasks.

### Cited Findings
- **Data.** The 129 public tasks come from FastAPI (67), Rich (48), Requests (13) and HTTPX (1).
  - Problem statements have a median of 418 characters; 38 are shorter than 200, often just a pull-request title.
  - Reference patches have a median of one file and 12 changed lines.
  - The tasks use 127 distinct snapshots.
  - — [W7](https://www.kaggle.com/w/125797)
- **Labels.** Each reference patch is split into hunks. A node is gold if its source best matches the lines a hunk removes (or, failing that, the hunk's context lines). When nested nodes match equally, the innermost is kept.
  - 116 tasks are labelled at function or class level (median one gold node per task); all 129 are labelled at file level.
  - The other 13 tasks change only module-level code or add new files.
  - — [W7](https://www.kaggle.com/w/125797)
- **Task and metric.**
  - Given only the problem statement, a method ranks the task's non-test nodes (median 1,150 candidates).
  - hit@k is the share of tasks with a gold node in the top k: function level over 116 tasks, file level over 129 (files ranked by their best node).
  - An MRR metric is also mentioned in the reproducibility section, but no MRR values appear in the paste.
  - — [W7](https://www.kaggle.com/w/125797)
- **Second dataset.** SWE-bench Lite: 295 tasks labelled at function level and 300 at file level, from 12 repositories, with graphs built by the author's own builder in the competition's format. — [W7](https://www.kaggle.com/w/125797)
- **Statistics.**
  - Paired bootstrap 95% CIs and exact McNemar tests against BM25.
  - Holm-Bonferroni correction over 85 tests on the competition tasks (17 methods, not all shown, × 5 metrics) and over 75 tests on SWE-bench Lite.
  - Reranking tests are not adjusted.
  - — [W7](https://www.kaggle.com/w/125797)

**Table 1 (verbatim numbers).** Competition: hit@1, hit@5, file hit@1. SWE-bench Lite: hit@1, hit@5, file hit@1. — [W7](https://www.kaggle.com/w/125797)

| Method | Comp hit@1 | Comp hit@5 | Comp file hit@1 | Lite hit@1 | Lite hit@5 | Lite file hit@1 |
|---|---|---|---|---|---|---|
| BM25 | 0.17 | 0.42 | 0.32 | 0.22 | 0.45 | 0.51 |
| Released embeddings, as the tool uses them | 0.17 | 0.20 | 0.32 | - | - | - |
| PageRank on graph, BM25 seeds | 0.05 | 0.38 | 0.36 | 0.08 | 0.39 | 0.50 |
| bge-small (33M) | 0.28 | 0.52 | 0.48 | 0.22 | 0.44 | 0.49 |
| gte-modernbert (149M) | 0.21 | 0.46 | 0.52 | 0.21 | 0.44 | 0.47 |
| BM25 + gte (hybrid) | 0.24 | 0.53 | 0.43 | 0.27 | 0.54 | 0.55 |
| Hybrid + containment edges | 0.26 | 0.49 | 0.49 | 0.30 | 0.56 | 0.54 |
| Hybrid, Gemma 4 E4B rerank | 0.41 | 0.59 | - | 0.39 | 0.64 | - |
| Hybrid, E4B rerank with thinking | 0.46 | 0.59 | - | - | - | - |
| Hybrid, Gemma 4 31B rerank | 0.54 | 0.66 | - | - | - | - |

**Significance details:**
- **Hybrid vs BM25 (competition tasks).**
  - hit@5 +0.103 [0.052, 0.164] (p_adj = 0.036).
  - file hit@1 +0.109 (p_adj = 0.010).
  - file hit@3 +0.163 (p_adj = 5×10⁻⁴).
  - — [W7](https://www.kaggle.com/w/125797)
- **gte alone** improves file hit@1 by 0.202 (p_adj = 0.012). bge-small's gains do not survive the correction (file hit@1 +0.163, p_adj = 0.16). — [W7](https://www.kaggle.com/w/125797)
- **PageRank** over the untyped graph lowers hit@1 on both datasets; on SWE-bench Lite the drop is 0.136 (p_adj = 1×10⁻⁷). — [W7](https://www.kaggle.com/w/125797)
- **Containment edges** raise the hybrid's hit@1 (0.24 → 0.26 on the competition tasks; 0.27 → 0.30 on SWE-bench Lite), but neither gain is significant (unadjusted p = 0.79 and 0.22). — [W7](https://www.kaggle.com/w/125797)
- **SWE-bench Lite.** The hybrid improves hit@10 by 0.112 (p_adj = 3×10⁻⁶) and hit@5 by 0.085 (p_adj = 7×10⁻⁴). Dense retrieval alone only matches BM25 there, where issues are longer (median 1,044 characters). — [W7](https://www.kaggle.com/w/125797)
- **Short issues.** On the 38 issues shorter than 200 characters, adding gte to BM25 doubles file hit@1 (0.16 → 0.34) and raises hit@5 from 0.32 to 0.49 (37 labelled tasks). — [W7](https://www.kaggle.com/w/125797)
- **Robustness to label noise.** On the 93 focused fixes (1-3 gold nodes) the hybrid's gain holds (hit@5 0.39 → 0.48, p = 0.004). — [W7](https://www.kaggle.com/w/125797)
- **Reranking ceiling.** The gold node is in the hybrid's top 20 for 72% of tasks, which caps what reranking can reach. — [W7](https://www.kaggle.com/w/125797)
- **Concurrent benchmarks named in [W7].**
  - LocBench-129: labels and a scorer.
  - LocBench-G4: CPU baselines and a loss analysis of agent traces.
  - Loc32K: token budgets, with Claude Haiku standing in for Gemma 4.
  - OpenLoc-4: 174 open tasks for the same repositories.
  - FreshLoc-129: post-cutoff issues from other repositories, reranked with Gemma 4 E2B/E4B.
  - GemmaLoc: zero-shot Gemma 4 31B and 26B-A4B reranking, 56 SWE-bench Lite tasks, and candidate orders tested in an agent.
  - "What Actually Limits a Small-Model SWE Agent?": BM25 ahead of every shipped tool policy, and the reference agent reading a gold file in over 110 of 120 runs.
  - — [W7](https://www.kaggle.com/w/125797)

### Inferences
- Their labelling method (match removed or context hunk lines to the innermost node, with a file-level fallback) is essentially the gold standard our staged-localisation scorer needs. Our file/function recall vs the reference fix is the same idea. Reusing their labels from the public dataset would be a cross-check, subject to licence and no-redistribution rules on competition-derived data.
- File-level numbers are low for every non-rerank method (0.32-0.52 file hit@1). Even simple lexical or dense retrieval puts the right file first only about half the time on these short issues.
- These are single-shot rankings without agent exploration, so they are not directly comparable to an agent that greps and reads files iteratively. The concurrent entry above reports that the reference agent read a gold file in over 110 of 120 runs.

### Gaps
- File hit@3, hit@10 and MRR are not given for most methods in the paste. File-level rerank numbers are not reported ("-").
- There is no grep or `rg` baseline, and no "LLM navigates the file tree" baseline. The only LLM methods are rerankers over the hybrid's top 20.
- The exact BM25 parameters and the tokenisation details beyond "identifier-split tokens of each node's name and source" are not given.

## 3. The laptop-sized retriever: method, size, runtime, and whether it fits our sandbox and submission

### Takeaway
The retriever is BM25 over identifier-split tokens, plus cosine similarity from a small off-the-shelf embedder (gte-modernbert 149M, or bge-small 33M), summed after min-max normalisation. Gemma 4 E4B optionally reranks the top 20. Embedding is laptop-scale: 1-4 minutes for the 4,156 unique candidate texts on an Apple M2. The rerank takes 1.4 s per issue on a T4 GPU (12 s on a laptop). For our bundle, the BM25 part is trivially portable as a stdlib Python skill script. The embedder part would need extra packages and weights in the sandbox, which is unverified, so it is probably not portable. The rerank idea is portable as a prompt step run by our own 31B model.

### Cited Findings
- **Lexical.** BM25 over identifier-split tokens of each node's name and source. — [W7](https://www.kaggle.com/w/125797)
- **Dense.** bge-small (33M parameters) and gte-modernbert (149M), both running on an Apple M2 laptop. Each embeds the 4,156 unique candidate texts in 1-4 minutes. A node's score is its cosine similarity to the issue. — [W7](https://www.kaggle.com/w/125797)
- **Hybrid.** The sum of min-max normalised BM25 and dense scores. — [W7](https://www.kaggle.com/w/125797)
- **Graph variants.**
  - Personalised PageRank seeded with the top-20 scores.
  - Typed smoothing: containment edges are identified as "the target id extends the source id" and separated from calls. A node then gets part of its containing class's score (β = 0.3) or of its highest call-neighbour score (γ = 0.2).
  - The weights were fixed in advance.
  - — [W7](https://www.kaggle.com/w/125797)
- **Gemma 4 reranking.**
  - Gemma 4 E4B (4.5B effective parameters; Ollama `gemma4:e4b`, temperature 0) reads the issue (up to 2,500 characters) and the hybrid's top 20 candidates (qualified name plus the first six source lines). It names up to five candidates, which move to the front.
  - It was run with thinking off and on.
  - Gemma 4 31B (`gemma4:31b`, two T4 GPUs, thinking off) answers the same prompts as a reference.
  - Gold labels never enter the prompt.
  - — [W7](https://www.kaggle.com/w/125797)
- **Rerank runtime and gains.**
  - E4B raises hit@1 from 0.241 to 0.414 (+0.172 [0.078, 0.267]; 28 tasks gained, 8 lost; McNemar p = 0.001) at a median 1.4 s per issue on a T4.
  - With thinking: 0.457 (p = 2×10⁻⁵), 17 s per issue.
  - On a 16 GB M2 laptop: 12 s per issue (median of 10 sampled issues).
  - 31B: 0.543 (p = 3×10⁻⁹), 11 s per issue on two T4s.
  - E4B keeps 57% of the 31B model's gain, or 71% with thinking.
  - SWE-bench Lite: E4B raises hit@1 by 0.122 [0.071, 0.173] (p = 7×10⁻⁶) and hit@5 by 0.105 (p = 8×10⁻⁷), at 1.8 s per issue.
  - — [W7](https://www.kaggle.com/w/125797)
- **Reproduction cost.** The public notebook reproduces Section 4 and the competition rows of Table 1 (without reranking) on Kaggle's free CPU in under 6.5 hours. — [W7](https://www.kaggle.com/w/125797)
- **Not used in the agent.** In the Section 7 agent experiments, hints come from the hybrid retriever or the gold labels; reranking is not used there. — [W7](https://www.kaggle.com/w/125797)

### Inferences (portability to our bundle; not claims of [W7])
- **BM25 with identifier splitting** (split on `_`, camelCase and dots) over function and class chunks is pure Python. It is easy to write as a stdlib `.py` skill helper that walks `/workspace`, parses with `ast`, and ranks nodes against the issue in well under a few seconds for a repo with ~1k nodes. It ships as `.py`, which is an allowed file type, and is tiny. This is the only retriever component that clearly fits our constraints.
- **The embedder.** gte-modernbert (149M params, about 0.6 GB at fp32 or about 0.3 GB at fp16; my estimate, not stated) could fit within the 3 GiB limit as `.safetensors`. Running it needs torch/transformers (or onnxruntime) inside the sandbox, which we have not verified. Note also that `.safetensors` in our submission are meant for PEFT LoRA adapters, so shipping a non-LoRA encoder may break the rules or the validator. CPU embedding of about 1,150 nodes per task would take on the order of tens of seconds to minutes, by analogy with "4,156 texts in 1-4 min on M2". It is a poor fit for our roughly 6-minute-per-task budget unless it can be shown to run fast. Treat it as not portable unless the sandbox has these packages.
- **The rerank step needs no extra model.** Our 31B agent can do the "pick up to 5 of these 20 candidates (name + first 6 lines)" step itself, as a prompt or sub-agent stage after a BM25 shortlist. In their numbers the 31B rerank is the strongest localiser (hit@1 0.54, hit@5 0.66 vs BM25 0.17/0.42) at about 11 s per issue. In our staged pipeline that would be "BM25 shortlist → skeleton/candidate listing → model picks".
- **The graph is not worth using.** Graph expansion over the shipped graph is not worthwhile (PageRank hurts; typed edges give non-significant gains), which again supports removing the graph tools.

### Gaps
- The code (tokeniser, BM25 parameters, exact rerank prompt text) was not readable: the Kaggle dataset and notebook pages returned only titles. Download and package sizes, and the dependencies needed, are unknown.
- Per-task retrieval latency for BM25 or the hybrid alone (excluding embedding precompute) is not reported.
- Whether the retriever could run inside the competition sandbox was not tested by the author. Their agent hints were computed outside the agent and injected (method of injection not specified).

## 4. Does better localisation translate into more solved tasks?

### Takeaway
No, not in their experiments. Given gold files (and for 35 tasks, gold definitions) stated as certain, a Gemma 4 31B agent solved 23 of 40 solvable tasks, the same as without hints (19-23 across four runs; 3 gained, 3 lost; p = 1.0). The hints did change behaviour (earlier first edits; more patches touching every gold file), but 11 of the 17 failures with hints changed every gold file. Of 22 failed unhinted runs, 10 edited the right function. The author concludes that repair, not localisation, is the bottleneck for the 31B agent.

### Cited Findings
- **Solvability of the public tasks in the official sandbox** (swegemma 0.2.11, public wheel cache, on Kaggle):
  - The reference patch fails on 54 tasks: 34 FastAPI tasks need test packages the public wheel cache lacks, and 12 of the 13 Requests tasks fail in fixtures or environment-dependent tests.
  - On 3 more tasks the tests pass without any change.
  - These 57 tasks "cannot reward a better agent in this sandbox" and held 41 of 122 traced runs. The analysis therefore uses the other 72.
  - LocBench-129 agrees on 128 of 129 tasks.
  - — [W7](https://www.kaggle.com/w/125797)
- **Failure analysis.**
  - The agents were two early versions of the author's agent plus the public Budget-Fit agent by verracodeguacas, run on the scorer's hardware (four L4 GPUs): 46 runs over 23 solvable tasks, 24 resolved.
  - Successful `edit_file` calls were mapped to graph nodes and compared with the gold labels.
  - 10 of the 22 failures edited the right function but made a wrong or incomplete change.
  - Wrong-location edits explain 5 to 8 failures; the range depends on 3 runs that edited only through shell commands.
  - — [W7](https://www.kaggle.com/w/125797)
- **First-edit timing.**
  - In traced runs on solvable tasks, failed runs that edited made their first edit at a median tool call of 17; successful runs at call 9.
  - Of 81 traced runs, those first editing by tool call 10 resolved 76%; later first edits resolved 33-44%; runs without a successful edit resolved 9%.
  - The author cautions: "Easier tasks are also localised earlier, so these are associations, not causal effects."
  - — [W7](https://www.kaggle.com/w/125797)
- **Retriever hints.**
  - The author's agent was re-run on 20 public tasks with the hybrid's top five definitions as hints, labelled as automatic and possibly wrong.
  - It resolved 6 of the 13 solvable tasks either way (one gained, one lost; McNemar p = 1.0).
  - Only about half of these hints contained an edited function.
  - — [W7](https://www.kaggle.com/w/125797)
- **Oracle hints.**
  - A later version of the agent got the gold files (and, for 35 tasks, definitions), stated as certain, on 40 solvable tasks.
  - The first tool call named a gold file in 30 runs (17-21 in four runs without hints).
  - The first edit came by call 10 in 23 runs (15-17 without).
  - The final patch changed every gold file in 33 runs (24-28 without).
  - Resolved: 23, the same as without hints (three gained, three lost; p = 1.0; 19-23 across the four unhinted runs).
  - 11 of its 17 failures changed every gold file.
  - — [W7](https://www.kaggle.com/w/125797)
- **Author's conclusion.** "On these tasks the agent is limited by repair, not by localisation." GemmaLoc's repair experiment, which lists gold sites first, is cited as the closest concurrent test. — [W7](https://www.kaggle.com/w/125797)
- **Stated limitations.**
  - The hint experiments use 13 and 40 solvable tasks, so they detect only large effects.
  - The hidden test set comes from private repos the author cannot evaluate.
  - The embedders and Gemma may have seen these public repos during pre-training, which could inflate their gains over BM25.
  - — [W7](https://www.kaggle.com/w/125797)

### Inferences
- **The most important point for us.** Our plan (staged localisation scored by file/function recall) may raise recall without raising the solve rate. On the public solvable tasks, a 31B agent with perfect file hints solved no more tasks. That is an upper-bound experiment, and it suggests effort on repair quality (correct and complete edits, test-driven verification, reproducing the bug) may pay off more.
- **Caveats.**
  - n = 40 means even a 4-5 task gain could be missed.
  - Hidden-set repos are private and possibly less memorised, so localisation could matter more there than on FastAPI/Rich, which a pretrained model may know well.
  - Staged localisation could also help indirectly by saving time (earlier first edits) within the 12 h budget, which their tests do not measure as a resolution gain.
- **Leakage and validation warning for our local eval.** 54 of the 129 public tasks fail even with the reference patch in the official sandbox with the public wheel cache, and 3 pass without a change. A local score over all 129 tasks therefore has a ceiling of about 72/129, and changes on the 57 unsolvable tasks are pure noise. We should check whether our local harness and debug sets exclude them.

### Gaps
- No per-task breakdown or failure examples are in the paste.
- How the hints were injected (system prompt vs user message) is not specified.
- The agent version and prompts for the oracle run are not described.
- No experiment measures localisation's effect on wall-clock time or token budget, only on the resolved count.

## 5. Negative results, and ideas portable to our bundle (ranked)

### Takeaway
The negative results: the released embeddings are collapsed and unrepairable post hoc; the similarity tool's design loses to BM25 even with good vectors; graph PageRank hurts; typed edges are non-significant; and neither retriever hints nor oracle hints raised the agent's solve rate. The most reusable assets are the labelling and scoring method, the solvability filter, BM25 with identifier splitting as a cheap shortlist, the model-driven reranking of a short candidate list, and the "first edit by tool call 10" signal.

### Cited Findings (negative results)
- **Released vectors.** Centring, removing the top 5 PCs or whitening each snapshot leaves hit@5 at 0.18-0.21, versus BM25's 0.422. — [W7](https://www.kaggle.com/w/125797)
- **Tool design.** With modern vectors the neighbour expansion still falls below BM25 (hit@5 0.259 / 0.284), about two-thirds of the loss. — [W7](https://www.kaggle.com/w/125797)
- **PageRank** lowers hit@1 to 0.05 on the competition tasks (from BM25's 0.17) and to 0.08 on Lite (−0.136, p_adj = 1×10⁻⁷). — [W7](https://www.kaggle.com/w/125797)
- **Containment edges** are not significant (p = 0.79, 0.22). — [W7](https://www.kaggle.com/w/125797)
- **bge-small's** gains do not survive the multiple-testing correction. — [W7](https://www.kaggle.com/w/125797)
- **Dense alone** only matches BM25 on SWE-bench Lite. — [W7](https://www.kaggle.com/w/125797)
- **Hints.** Retriever hints gave 6/13 → 6/13; oracle hints gave 23/40 → 23/40. — [W7](https://www.kaggle.com/w/125797)
- **E4B rerank** lost 8 tasks while gaining 28 (net positive). — [W7](https://www.kaggle.com/w/125797)

### Inferences: portable ideas, ranked for our bundle
1. **Rebalance effort toward repair and verification.** Do not expect localisation recall gains to move the score on their own. Keep the staged localisation for speed and focus, but measure its value in resolved tasks and in time to first edit, not recall alone. (Basis: oracle-hint result, and 10/22 failures at the right function.)
2. **Apply the solvability filter to our local eval.** Exclude public tasks whose reference patch fails in the sandbox or whose tests pass without a change before comparing variants. (Basis: 54 + 3 unsolvable tasks; LocBench-129 agrees on 128/129.)
3. **Add a BM25 shortlist as a stdlib skill script.** Use identifier-split tokens over `ast`-extracted functions and classes, with files ranked by their best node. Feed the top-k into our "file tree → skeletons" stage, especially for short issues (under 200 characters), where they saw the largest retrieval gaps. It is cheap, offline, uses an allowed `.py` file type, and needs no weights. (Basis: BM25 beats every shipped tool and is the base of every best method.)
4. **Have the 31B model rerank a short candidate list.** Show about 20 candidates (qualified name + first 6 lines) and ask it to name up to 5, as an explicit stage. Use our own model, not an extra one. (Basis: 31B rerank hit@1 0.54 vs hybrid 0.24, 11 s/issue on T4s. Note the 72% top-20 ceiling, so keep a fallback to free exploration.)
5. **Use time to first edit as a cheap health metric** in `analyze_run.py` (by call 10: 76% resolved vs 33-44% later). Treat it as correlational only.
6. **Reuse their gold-label method** (innermost node matching the removed or context hunk lines, file-level fallback for module-level edits) for our localisation scorer, or cross-check our labels against their released labels. Check the dataset licence and the competition data rules first.
7. **Not portable or not recommended:** the dense embedder in the sandbox (needs unverified packages and weights; `.safetensors` is intended for LoRA adapters; minutes of CPU time), PageRank or graph tools, and the shipped `search_similar_code`.

### Gaps
- Without the code or `paper.pdf`, the exact rerank prompt and BM25 implementation cannot be copied.
- It is unknown whether the conclusion "repair is the bottleneck" holds on the private hidden repos.
