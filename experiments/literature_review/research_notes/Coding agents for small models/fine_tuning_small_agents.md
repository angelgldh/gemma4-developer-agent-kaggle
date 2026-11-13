# Fine-tuning small open models (4B-32B) as SWE-bench-style coding agents, and LoRA feasibility on 4x L4

Research date: 2026-11-12. Context: Kaggle "Gemma 4 Developer Agent". One Gemma 4 base per submission (31B / 12B / E4B / E2B, W4A16 QAT, compressed-tensors), PEFT LoRA `.safetensors` served by vLLM, 32,768-token context, training only in Kaggle notebooks (4x L4, about 30 GPU-hours/week), deadline Dec 2, 2026.

Caveat on all numbers below: resolve rates depend heavily on the scaffold (OpenHands, SWE-agent, mini-SWE-agent, R2E-Gym, Agentless, MoatlessTools), the step and context limits, and the decoding settings. Numbers from different papers are not directly comparable.

## Q1. Results and recipes at 7B-32B scale (SFT on trajectories, rejection sampling, distillation, RL)

### Takeaway
The dominant recipe is rejection-sampling fine-tuning (RFT). A strong teacher (Claude 3.5/3.7, GPT-4o, Qwen3-Coder-480B) runs a fixed scaffold on executable tasks, and only trajectories whose patch passes the tests are kept for SFT. With about 500 trajectories, a 32B Qwen2.5-Coder goes from 7% to about 20-28% on SWE-bench Verified. With 5k-8k trajectories it reaches 34-40%. With 30k+ it reaches about 50%+ (30B MoE). RL on top (DeepSWE) adds about 20 points but costs 64 H100s for 6 days, which is far outside a Kaggle budget.

### Cited Findings
**SWE-Gym (Pan et al., arXiv 2412.21139, Dec 2024; ICML 2025)**
- Dataset: 2,438 Python tasks from 11 repos (SWE-Gym Lite: 230). SWE-Gym Raw has about 64-67k instances from 358 repos (the paper gives two counts). — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- 491 successful trajectories sampled from gpt-4o-2024-08-06 and claude-3-5-sonnet-20241022, averaging about 19 turns (39.9 messages) and about 18,578 tokens each. — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- OpenHands scaffold, Qwen2.5-Coder-Instruct, SWE-bench Verified before → after SFT: 7B 1.8% → 10.6%, 14B 4.0% → 16.4%, 32B 7.0% → 20.6%. On Lite: 7B 1.0 → 10.0, 14B 2.7 → 12.7, 32B 3.0 → 15.3. — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- The OpenHands agent used full fine-tuning with torchtune: lr 1e-4, up to 5 epochs, global batch 8, 32,768 context, 2-8x H100 80GB. The MoatlessTools 32B agent used **LoRA rank 64 on one H100** (lr 5e-4, 5 epochs). The OpenHands verifier was trained with LoRA via Unsloth. — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- The zero-shot 32B model gets stuck in loops about 30% of the time on Verified, and fine-tuning reduces this. Naive self-improvement (adding 868 on-policy trajectories) cut Lite performance from 15.3% to 8.7% under OpenHands. Under MoatlessTools, 7B rose from 7.0% to 10.0% over two iterations, while 32B plateaued (19.0 → 19.7). Performance kept rising with more data, with no saturation at 491. — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- A verifier (outcome reward model) with Best@16 raised the 32B model to 32.0% on Verified (Pass@16 = 42.8%). — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)

**SWE-smith (Yang et al., arXiv 2504.21798, Apr 2025)**
- RFT with Claude 3.7 Sonnet as the main teacher (3.5 Sonnet and GPT-4o for comparisons) in SWE-agent (75 steps, $2 cost cap). The final set has 5,016 resolved trajectories, capped at 3 trajectories per instance because "overly easy instances hurt performance". — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- Results on SWE-bench Verified: SWE-agent-LM-32B scores 40.2% (Lite 30.7%) and SWE-agent-LM-7B scores 15.2% (Lite 11.7%). Base: Qwen2.5-Coder-Instruct. — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- With 500 trajectories the 32B model already reaches 28.2% on Verified, versus 20.6% for SWE-Gym at a similar count. — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- Training was **full-parameter** fine-tuning in torchtune: lr 5e-5, at most 3 epochs, 32,768 max context, 2-8x H100 80GB on Modal. A data ablation used n ∈ {100, 200, 400, 800, 1600}, and filtered trajectories beat random ones. — [SWE-smith HTML (appendix)](https://arxiv.org/html/2504.21798)
- Repository diversity: at a fixed 700 trajectories, performance grows roughly log-linearly with the number of repos (4 → 25 → 50 → 100). Harder tasks did not clearly help (10.8-13.6% across difficulty tiers). — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- Repo specialization: on a 22-instance SymPy subset, a specialist 32B scored 42.4% versus 33.3% for the generalist, with a modest loss elsewhere. A single-repo 7B scored 21.2% versus 13.6%. — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- Failure mode: more than 25% of the 32B student's trajectories contain a repeated action sequence of length 10 or more (under 4% for Claude 3.7), and such repetition correlates with failure. — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- The base Qwen2.5-Coder-32B scores 6.5% on SWE-bench Multilingual and the SFT model 8.4% (Claude 3.7: 43%). Gains outside Python are small. — [SWE-smith HTML](https://arxiv.org/html/2504.21798)

**R2E-Gym (arXiv 2504.07164, Apr 2025; NeurIPS 2025)**
- SFT on 8.1K-8.7K procedurally built tasks (sources differ on the count) brought Qwen2.5-Coder-32B to 34.4% pass@1 on Verified. A hybrid verifier (execution-based plus execution-free) reaches 51%. Aggregators disagree on whether that is best@26 or pass@1, and it is most likely best-of-N. Training used LLaMA-Factory. — [HF papers](https://huggingface.co/papers/2504.07164); [NeurIPS page](https://neurips.cc/virtual/2025/131676); [Moonlight review](https://themoonlight.io/review/r2e-gym-procedural-environments-and-hybrid-verifiers-for-scaling-open-weights-swe-agents)

**SWE-Dev (THUDM, arXiv 2506.07636, Jun 2025)**
- SWE-Dev-7B scores 23.4% and SWE-Dev-32B 36.6% on Verified, using synthesized test cases and scaled trajectories. The abstract does not give data sizes or the scaffold. — [arXiv abs](https://arxiv.org/abs/2506.07636)

**Skywork-SWE (arXiv 2506.19290, Jun 2025)**
- Qwen2.5-Coder-32B-Instruct was fine-tuned on more than 8,000 multi-turn, long-context trajectories (OpenHands), reaching 38.0% pass@1 and 47.0% with test-time scaling. The paper reports a data-scaling law: it passes SWE-Dev-32B at about 2,000 trajectories and OpenHands-LM-32B at about 6,000. — [Skywork-SWE HTML](https://arxiv.org/html/2506.19290); [arXiv PDF](https://arxiv.org/pdf/2506.19290)

**Nebius SWE-rebench OpenHands trajectories (2025)**
- 67,074 trajectories (32,161 successful, covering 3,792 resolved issues) from 1,823 Python repos, generated by Qwen3-Coder-480B-A35B on OpenHands v0.54.0. Average 64.3 turns, max 100. Messages use system/assistant/user/tool roles with tool calls. CC-BY-4.0. — [HF dataset card](https://huggingface.co/datasets/nebius/SWE-rebench-openhands-trajectories)
- Nebius reports that its fine-tuned Qwen3-30B-A3B-Instruct-2507 reaches 50.3% pass@1 on Verified, matching Qwen3-Coder-30B-A3B. This is self-reported. — [Nebius blog](https://nebius.com/blog/posts/openhands-trajectories-with-qwen3-coder-480b)
- NVIDIA Open-SWE-Traces: 207,489 trajectories (SWE-agent and OpenHands) built on SWE-rebench-V2. The fine-tuned Qwen3-30B-A3B is reported at 61.7% on Verified (arXiv 2606.16038, Jun 2026). — [HF dataset](https://huggingface.co/datasets/nvidia/Open-SWE-Traces); [arXiv 2606.16038](https://arxiv.org/html/2606.16038)

**Small backbones (4B-8B), 2025-2026**
- Klear-AgentForge-8B: SFT on agent trajectories raised Qwen3-8B from 8.0% to 38.2% on Verified (39.4% in thinking mode). The related 66k-trajectory corpus (SWE-smith tasks, mini-SWE-agent-plus scaffold) shows solve rate rising roughly linearly in log(data) from 1k to 66k trajectories. — [Klear-AgentForge arXiv 2511.05951](https://arxiv.org/pdf/2511.05951); [Kwai-Klear dataset](https://huggingface.co/datasets/Kwai-Klear/SWE-smith-mini_swe_agent_plus-trajectories-66k)
- SWE-AGILE (arXiv 2604.11716): Qwen3-8B went from 15.83% to 21.45% with SFT on only **2.2k trajectories**, and to 24.05% with RLVR added. — [SWE-AGILE](https://arxiv.org/pdf/2604.11716)
- SWE-TRACE (arXiv 2604.14820): a 4B model reaches 38.9% with mini-SWE-agent and 40.7% with test-time scaling. The same table lists SWE-Master-4B-SFT at 27.6% and SWE-Master-4B-RL at 33.4%. — [SWE-TRACE](https://arxiv.org/pdf/2604.14820)
- An on-policy distillation survey reports that DAgger-style training (Qwen3-4B/8B students, GPT-4o expert) beats pure SFT by +3.9 points on Verified. I saw this only in the survey, not the primary paper. — [OPD survey](https://arxiv.org/html/2604.00626v3)
- Qwen3-8B baselines vary across papers (8.0%, 9.8%, 15.83%) depending on setup. — same sources as above

**RL with execution rewards**
- DeepSWE-Preview (Agentica + Together, Jul 2025): RL only on Qwen3-32B (thinking mode), using about 4.5K R2E-Gym problems with SWE-bench-Verified repos removed. GRPO++ (no KL, clip-high, leave-one-out advantage, length normalization, compact filtering). Sparse reward: 1 if the selected F2P/P2P tests pass within 5 minutes. Results: 23% → 42.2% pass@1 over 200 steps, Pass@16 71.0%, 59% with hybrid test-time scaling. **Compute: 64 H100s for 6 days**, with 512 Docker containers per iteration. — [Together/Agentica blog](https://www.together.ai/blog/deepswe)
- DeepSWE found that RL on top of SFT'd Claude-distilled checkpoints did not improve after 100 iterations, and that RL in non-thinking mode gave limited gains. R2E-Gym was a better RL environment than SWE-smith or SWE-Gym, which had high "solve-none" rates. — [Together/Agentica blog](https://www.together.ai/blog/deepswe)
- SWE-RL (Meta, arXiv 2502.18449, Feb 2025; NeurIPS 2025): GRPO on Llama-3.3-70B-Instruct with a rule-based reward (difflib similarity to the oracle patch, −1 for bad format), using the Agentless Mini pipeline. Llama3-SWE-RL-70B reaches 41.0% on Verified. The continuous reward beat exact match (34.8% vs 29.0%), and gains carried over to out-of-domain tasks. — [NeurIPS proceedings](https://proceedings.neurips.cc/paper_files/paper/2025/hash/7107d4d2e837bde2171c6b71b5bde954-Abstract-Conference.html); [AlphaXiv](https://www.alphaxiv.org/abs/2502.18449.md)

**Larger reference points (more than 24B)**
- Kimi-Dev-72B: 60.4% on Verified in an Agentless workflow. Agentless training as a "skill prior" plus SFT gives 48.6% in SWE-Agent. Devstral-Small-2507 (24B) scores 53.6% with OpenHands (from Kimi-Dev's comparison table). — [Kimi-Dev arXiv 2509.23045](https://arxiv.org/html/2509.23045)
- SWE-Fixer-72B (Agentless) is listed at 32.8% in one secondary table and 36.6% in that paper's text, so the sources conflict. — [Kimi-Dev/secondary search result](https://arxiv.org/pdf/2509.23045)

### Inferences
- The best gain per trajectory comes from the first few hundred to 2k resolved trajectories: +10-20 points from a weak base. Gains after that are roughly log-linear in data and in the number of repos.
- Every strong open result trained on the same scaffold it was evaluated with. The training data's tool schema and action format matter as much as its content.
- On-policy self-improvement and RL are fragile at small scale (SWE-Gym's regression, and DeepSWE's lack of gains on top of SFT). They are not a 3-week project.
- Gemma 4 31B-it is likely much stronger zero-shot than Qwen2.5-Coder-32B was in 2024. Absolute deltas from small SFT may be smaller than the 7 → 20% jumps above. SWE-Gym already showed that SFT can underperform a strong base (SWE-Gym-32B underperformed its base in a later comparison; see [arXiv 2512.12216](https://arxiv.org/pdf/2512.12216)).

### Gaps
- Lingma SWE-GPT (7B/72B) and NVIDIA Nemotron code-agent papers: the search returned no reliable details.
- No Gemma-family (Gemma 2/3/4) SWE-agent fine-tuning result was found. All the evidence above is on Qwen or Llama backbones.
- SWE-Dev and Skywork-SWE trajectory counts per model size and their compute were not confirmed from full texts.

## Q2. Does LoRA work for agentic SFT, how much data, and QLoRA / 4-bit bases?

### Takeaway
No published head-to-head comparison of LoRA and full fine-tuning on SWE-bench resolve rate was found. The main SWE recipes (SWE-smith, SWE-Gym OpenHands) used full fine-tuning on H100s. LoRA has been used successfully in the same papers for a 32B agent (SWE-Gym MoatlessTools, r = 64, one H100) and for verifiers. General evidence says LoRA matches full fine-tuning for small-to-medium SFT datasets, which hundreds to a few thousand trajectories are. I found no SWE-agent result on QLoRA/4-bit bases.

### Cited Findings
- SWE-Gym trained its MoatlessTools 32B agent with LoRA rank 64 on a single H100 (lr 5e-4, 5 epochs). It reached about 19% on Lite (19.0 → 19.7 after self-improvement) and 26.3% with a verifier, comparable to the fully fine-tuned OpenHands variant. — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- Thinking Machines ("LoRA Without Regret", 2025): for SFT on small-to-medium instruction and reasoning datasets, LoRA performs the same as full fine-tuning. It underperforms once a dataset exceeds LoRA's capacity. — [Thinking Machines blog](https://thinkingmachines.ai/blog/lora/)
- FireAct (2023, agent fine-tuning on ReAct trajectories): on Llama-2-7B, full fine-tuning beat LoRA at 30.2 vs 26.2 EM, but LoRA was much cheaper. — [FireAct arXiv 2310.05915](https://arxiv.org/pdf/2310.05915)
- Han (arXiv 2607.17205, Jul 2026, ICIC 2026) ran LoRA SFT of Qwen2.5-Coder-7B on 500/1k/2k-trajectory subsets of the Nebius 67k trajectories. Doubling 500 → 1k cut held-out cross-entropy (CE) loss by about 12.7%. Quality-based selection (TopQ) versus random selection mattered little at 500-1k (gap under 1%), but at 2k the gap was 3.6% (p = 0.016). Error-retry rate alone was as good a filter as the composite quality score. 7B models had "near-zero" SWE-bench resolve rates, so the paper reports CE loss and not resolve rate. — [arXiv 2607.17205](https://arxiv.org/abs/2607.17205)
- SWE-AGILE got +5.6 points on Qwen3-8B with only 2.2k trajectories (full fine-tuning or LoRA not confirmed). — [SWE-AGILE](https://arxiv.org/pdf/2604.11716)
- SWE-smith's ablation down to 100-1,600 trajectories showed that filtered (resolved) data beats random. 500 trajectories already gave 28.2% for 32B (full fine-tuning). — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- A Go unit-test fine-tuning study found LoRA better for larger models and full fine-tuning possibly better for models of 3B or fewer. — [Go-UT-Bench arXiv 2511.10868](https://arxiv.org/pdf/2511.10868)

### Inferences
- For a 31B-class base, LoRA (r = 16-64 on all linear layers) on a few hundred to a few thousand resolved trajectories is a reasonable expectation. It should mostly teach format, tool discipline and loop avoidance, not new coding knowledge. SWE-Gym's LoRA r = 64 32B agent is the closest precedent.
- With the competition's `max_lora_rank <= 128` and the 3 GiB budget, r = 16-64 is both sufficient and fits (the harness README estimates about 450-900 MB for r = 64 on 31B).
- Gains from careful filtering only appear at 2k+ trajectories. At a few hundred, simple rules (resolved, no long retry loops, at most about 3 trajectories per task) are enough.
- QLoRA on a bnb-4bit base then serving on a different 4-bit format (compressed-tensors QAT) introduces a train/serve weight mismatch. Its effect on agent behaviour is unmeasured in the literature.

### Gaps
- No paper measures LoRA against full fine-tuning on SWE-bench resolve rate directly.
- No paper on QLoRA or 4-bit QAT bases for SWE agents.
- No data on the minimal trajectory count for a base already competent at tool calling (Gemma 4 has native tool use).

## Q3. Trajectory collection, filtering, formatting; risks

### Takeaway
Collection means running a teacher in the exact target scaffold on executable tasks (SWE-Gym, SWE-smith, R2E-Gym, SWE-rebench). Keep only trajectories that pass the hidden tests (RFT), cap per-instance duplicates, drop looping or overlong trajectories, and train on assistant turns only with a 32k context. The main risks are scaffold or format mismatch, repetition loops in the student, regression from naive on-policy data, and contamination.

### Cited Findings
- SWE-smith teacher runs: SWE-agent with at most 75 steps and a $2 cap. Only resolved trajectories are kept, at most 3 per instance, because easy instances are over-represented. Student inference uses temperature 0 and 75 steps. — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- SWE-Gym sampled teachers (GPT-4o, Claude 3.5) at varied temperatures to get 491 successes. Trajectories average about 18.6k tokens and 19 turns, and training context was 32,768. — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- The Nebius dataset is in OpenAI-style messages with a `tool` role, and tool-call `arguments` are stored as strings. Average 64 turns per trajectory, max 100, which is much longer than SWE-Gym's. — [HF dataset card](https://huggingface.co/datasets/nebius/SWE-rebench-openhands-trajectories)
- Error-retry rate is the single most useful quality signal for filtering trajectories. — [arXiv 2607.17205](https://arxiv.org/abs/2607.17205)
- Risk, repetition: more than 25% of the 32B student's trajectories have 10+ step repeated action sequences, versus under 4% for the teacher. — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- Risk, on-policy regression: adding 868 self-generated trajectories dropped SWE-Gym's Lite score from 15.3% to 8.7%. — [SWE-Gym HTML](https://arxiv.org/html/2412.21139v1)
- Risk, decontamination: DeepSWE removed SWE-bench-Verified repos (for example sympy) from its training problems. — [DeepSWE blog](https://www.together.ai/blog/deepswe)
- Risk, overspecialization: repo-specific training helps the target repo with "a modest loss elsewhere". — [SWE-smith HTML](https://arxiv.org/html/2504.21798)
- Gemma 4 formatting (Unsloth): use the `gemma-4` or `gemma-4-thinking` templates (thinking suggested for 26B/31B), standard system/user/assistant roles rendered as `<|turn>user` / `<|turn>model`, and `train_on_responses_only` loss masking. Keep at least 75% reasoning examples when mixing to preserve thinking. Keep only the final visible answer in multi-turn history, not earlier thought blocks. A mismatched chat template or EOS token is the most common cause of a model doing worse after export. — [Unsloth Gemma 4 guide](https://unsloth.ai/docs/models/gemma-4/train)
- The competition harness serves with `tool_call_parser='gemma4'`, `reasoning_parser='gemma4'`, reasoning delimiters `<|channel>` / `<channel|>`, and `max_model_len=32768`. — local `data/HARNESS_README.md` §3.1 (competition-provided; not a public URL)

### Inferences
- Public trajectory datasets (Nebius, SWE-smith/Kwai-Klear, NVIDIA Open-SWE-Traces) use OpenHands or SWE-agent tool schemas, not the competition's ADK tools. They would need re-rendering into the competition's tool names and arguments and the Gemma 4 tool-call template. Otherwise the adapter learns a scaffold it never sees at scoring time, which is the scaffold-overfitting risk in its most direct form.
- Many Nebius trajectories (64 turns on average) probably exceed 32k tokens once re-tokenized. These would have to be filtered or truncated to fit the harness.
- The most scaffold-faithful source is the agent's own harness. Run Gemma 4 31B (the base or the current best config) on training tasks from repos other than the public four, and keep resolved runs (self-RFT / STaR-style). Expect low yield, and note that SWE-Gym's naive on-policy addition hurt, so mix with off-policy teacher data or filter hard.
- Contamination: the hidden test set uses private repos, so public datasets are unlikely to leak test data. Training on the 129 public tasks would inflate the local dev score, so keep them held out for evaluation.

### Gaps
- No published comparison of re-rendering foreign-scaffold trajectories into a new tool schema against collecting native ones.
- No measured catastrophic-forgetting numbers for agentic LoRA on Gemma.

## Q4. Practical: Gemma 4 fine-tuning, L4 compute, vLLM LoRA serving, feasibility by Dec 2

### Takeaway
Unsloth supports Gemma 4 LoRA/QLoRA (31B QLoRA in about 22 GB, E4B in 10-17 GB), and the competition harness auto-registers PEFT adapters in vLLM with `max_lora_rank` up to 128. The weak points are: no documented multi-GPU path on the Unsloth Gemma 4 page, no published L4 throughput for 30B at 16-32k context, training on a different quantization than the served W4A16 QAT checkpoint, and community reports of silent LoRA-loading failures in vLLM. A small SFT-LoRA run (a few hundred trajectories) is feasible within 3 weeks. RL is not.

### Cited Findings
- Unsloth lists Gemma 4 E2B, E4B, 12B, 26B-A4B and 31B as trainable, full fine-tuning included. VRAM: E2B LoRA 8-10 GB, E4B 10 GB or 17 GB (the page gives both), **31B QLoRA 22 GB**, 26B-A4B LoRA over 40 GB (MoE QLoRA not recommended). The vendor claims about 1.5x speed and 60% less VRAM than FA2. — [Unsloth Gemma 4 guide](https://unsloth.ai/docs/models/gemma-4/train)
- Unsloth's example settings: r = 8, alpha = 8, lr 2e-4 (2e-5 for long runs), adamw_8bit, batch 1, gradient accumulation 4, max_seq_length 8192 in the example. Expected loss is about 1-3 for 26B/31B and 13-15 for E2B/E4B (normal for these multimodal models). — [Unsloth Gemma 4 guide](https://unsloth.ai/docs/models/gemma-4/train)
- Known Gemma 4 bugs: E2B/E4B produce gibberish when `use_cache=False` because of KV sharing across layers (gradient checkpointing forces this; Unsloth patched it), and an IndexError on 26B-A4B/31B inference (`num_kv_shared_layers=0`, an upstream Transformers issue). For RL, "Gemma 4 isn't supported by vLLM here", so GRPO must use `fast_inference=False` (slow). — [Unsloth Gemma 4 guide](https://unsloth.ai/docs/models/gemma-4/train)
- A community guide says QLoRA is mandatory for 31B (bf16 weights are about 62 GB) and uses r = 32 / alpha = 64. — [GitHub gemma_fine_tuning](https://github.com/analyticsrepo01/gemma_fine_tuning-); [cloudinsight guide](https://cloudinsight.cc/en/blog/gemma-4-fine-tuning)
- vLLM supports adapters on bnb, GPTQ and AWQ 4-bit bases without merging. Adapters with embedding or lm_head weights can fail on quantized bases ("unsupported LoRA weight"), and filtering to LoRA-only keys is the fix. Compressed-tensors is not named. — [vLLM forum](https://discuss.vllm.ai/t/support-for-deploying-4-bit-fine-tuned-model-with-lora-on-vllm/1186)
- Community report (unverified): with Gemma 4 on vLLM, LoRA is silently ignored if the server is not started with LoRA enabled or the request does not name the adapter. An adapter rank above `max_lora_rank` may be silently clamped in some versions. — [gemma4-ai.com blog](https://gemma4-ai.com/zh/blog/gemma4-vllm-lora-adapter-ignored)
- Community W4A16 Gemma 4 checkpoints load natively in vLLM without a `--quantization` flag. — [wz-it.com](https://wz-it.com/en/knowledge/ki/gemma-4-vllm-w4a16-vs-gguf/); [HF 88plug E4B W4A16](https://huggingface.co/88plug/Gemma4-E4B-it-W4A16)
- There are fusion questions about E4B adapters after training, and Vertex AI threads report vLLM/LoRA dependency problems for the 26B-A4B MoE. — [HF forum](https://discuss.huggingface.co/t/gemma4-e4b-adaptors-fuse-after-training-how/176429); [Google AI forum](https://discuss.ai.google.dev/t/gemma-4-27b-a4b-it-moe-on-vertex-ai-vllm-dependency-triangles-lora-and-vision-blockers/141868)
- Competition harness: `discover_adapters()` sets `enable_lora`, `max_loras = len(adapters)`, `max_lora_rank = max(detected ranks)` (cap 128), and multiple adapters can be routed to different sub-agents. Size guide for 31B: r = 16 about 110-220 MB, r = 64 about 450-900 MB, r = 128 about 0.9-1.8 GB per adapter, with a 3 GiB total. — local `data/HARNESS_README.md` §3.1, §3.4
- No public benchmark gives 30B QLoRA tokens per second at 32k context on L4. Unsloth's benchmark page covers only 8B/70B on other GPUs. FSDP+QLoRA (Answer.AI) is the known recipe for sharding QLoRA across consumer GPUs. — [Unsloth benchmarks](https://unsloth.ai/docs/basics/unsloth-benchmarks); [Answer.AI FSDP-QLoRA](https://www.answer.ai/posts/2024-03-06-fsdp-qlora.md)
- Scale reference: DeepSWE RL used 64 H100s for 6 days (about 9,200 H100-hours), and SWE-smith/SWE-Gym SFT used 2-8 H100s. — [DeepSWE blog](https://www.together.ai/blog/deepswe); [SWE-smith HTML](https://arxiv.org/html/2504.21798)

### Inferences (feasibility for the Kaggle setup; estimates, not measured)
- Kaggle's L4x4 time counts double, so 30 GPU-hours/week is about 15 wall-clock hours of the 4x L4 machine. An L4 delivers very roughly a quarter to a third of an H100's bf16 throughput, so the weekly budget is on the order of 15-20 H100-equivalent hours. This is enough for **one or two LoRA SFT epochs over a few hundred to about 1-2k trajectories of 10-25k tokens** on 31B QLoRA, or more on E4B. It is not enough for RL or large-scale data generation.
- The 22 GB figure for 31B QLoRA is likely for short sequences. Agent trajectories at 16-32k tokens on a 24 GB L4 will probably need gradient checkpointing and sequence lengths of 16k or less, or a multi-GPU split (FSDP-QLoRA / device_map). Benchmark this first.
- Generating data is the real bottleneck. Running Gemma 4 31B through the harness on thousands of tasks inside Kaggle (Docker-based task environments, internet off during scoring) is expensive. The cheapest path is to re-render a filtered slice of public resolved trajectories (Nebius 32k successful, SWE-smith 5k, Kwai-Klear 66k) into ADK tool format, then optionally top up with a small number of self-generated resolved runs.
- Train/serve mismatch: train the LoRA against the bf16 `gemma-4-31b-it` (QLoRA via bnb 4-bit) and serve on `gemma-4-31b-it-qat-w4a16-ct`. The QAT weights were trained to tolerate 4-bit, but the adapter was fit to different base weights. Validate that the adapter improves the QAT-served model locally before submitting.
- E4B is cheap to train (fits one L4 with room for long sequences), but literature suggests sub-8B backbones need many thousands of trajectories to reach meaningful resolve rates, and Han (2607.17205) notes near-zero rates at 7B with LoRA. E4B is useful as a rapid pipeline-debugging proxy, not as the scoring model.
- Plan for Dec 2 (3 weeks, 1 submission per day): week 1, build and validate the data pipeline (re-render about 500-1,500 resolved, loop-free trajectories of 24k tokens or fewer into the ADK tool schema) and a smoke-test LoRA on E4B, then confirm the adapter loads and changes outputs under the harness's vLLM. Week 2, 31B QLoRA r = 16-32, 1-2 epochs, compared against prompt-only v-best on held-out public tasks. Week 3, iterate or fall back to prompt-only. RL, verifier training and multi-adapter setups are out of scope.

### Gaps
- No confirmed documentation that vLLM's LoRA path supports Gemma 4 on a compressed-tensors W4A16 base (it is documented for bnb, GPTQ and AWQ). Test this in a Kaggle notebook with the harness's exact vLLM version.
- Unsloth's Gemma 4 page does not document multi-GPU training. Whether 31B QLoRA at 16-32k context fits one L4 is unmeasured.
- No public training throughput numbers for Gemma 4 31B on L4.
- Whether Kaggle training notebooks for this competition allow internet (to download teacher datasets and base weights) should be checked against the competition rules. Datasets can be attached as Kaggle Datasets instead.
