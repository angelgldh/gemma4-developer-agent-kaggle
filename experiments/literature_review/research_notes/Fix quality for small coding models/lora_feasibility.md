# LoRA / QLoRA feasibility for Gemma 4 (31B vs 12B vs E4B) served 4-bit (W4A16 QAT, compressed-tensors) in vLLM on 4x L4

Research date: 2026-11-17 (15 days to the Dec 2 deadline). This builds on `Coding agents for small models/fine_tuning_small_agents.md` (recipes, data counts, SWE-Gym / SWE-smith results), and does not repeat that file's content. It focuses on the serving/training mismatch, memory, time, adapter size and the cheapest path.

Labels used below: **[verified]** = read in a primary source or measured from the official config in this session. **[estimate]** = my calculation, with the assumptions stated. **[unverified]** = community or memory-based claim not confirmed this session.

## Q1. Do LoRA adapters trained on bf16 / NF4 work on the QAT W4A16 compressed-tensors checkpoint in vLLM?

### Takeaway
Yes, mechanically. vLLM's Gemma 4 class supports LoRA (v0.20+), and vLLM applies LoRA as a separate 16-bit low-rank matmul next to the quantized base layer, so no merge into int4 is needed. The real issue is a **weight mismatch**: the served weights are int4 (group 32, symmetric) values from Google's QAT pipeline. An adapter fit on vanilla bf16 `gemma-4-31b-it` or on a bnb-NF4 copy sees slightly different base weights. No paper measures the effect on agent behaviour. The cheapest way to remove the mismatch is to train on the **QAT weights themselves**: either the `qat-q4_0-unquantized` bf16 parent checkpoint, or the w4a16-ct checkpoint decompressed to bf16, which is bit-exact to what vLLM serves.

### Cited Findings
- Google's `gemma-4-31B-it-qat-w4a16-ct` is described as "QAT checkpoints serialized in the compressed-tensors format for native, optimized inference with vLLM". Its model tree says it was quantized from `google/gemma-4-31B-it-qat-q4_0-unquantized` ("Half-precision weights extracted from the QAT pipeline, ideal for custom downstream compilation and research"). Serving: plain `vllm serve`, no version pinned, recommended sampling T = 1.0, top_p 0.95, top_k 64. The card gives no LoRA recipe. — [HF model card 31B w4a16-ct](https://huggingface.co/google/gemma-4-31B-it-qat-w4a16-ct)
- **[verified, from the official config.json]** Quantization config for the 31B, 12B and E4B w4a16-ct: `format: pack-quantized`, `num_bits: 4`, `type: int`, `strategy: group`, `group_size: 32`, `symmetric: true`, `observer: memoryless_minmax`, targets `Linear`, activations not quantized. The only non-vision module left in 16 bits is `lm_head`, and the vision/audio towers are also ignored. — [31B config.json](https://huggingface.co/google/gemma-4-31B-it-qat-w4a16-ct/resolve/main/config.json); [12B config.json](https://huggingface.co/google/gemma-4-12B-it-qat-w4a16-ct/resolve/main/config.json); [E4B config.json](https://huggingface.co/google/gemma-4-E4B-it-qat-w4a16-ct/resolve/main/config.json)
- vLLM's `gemma4_mm` model page (v0.20.0 through latest) lists `Gemma4ForConditionalGeneration` with the `SupportsLoRA` mixin and a packed-module mapping for qkv and gate/up. Earlier, vLLM 0.17.2rc1 failed with "Gemma4ForConditionalGeneration does not support LoRA yet" (a user report on Vertex AI, 26B-A4B MoE). — [vLLM docs gemma4_mm latest](https://docs.vllm.ai/en/latest/api/vllm/model_executor/models/gemma4_mm/); [vLLM docs v0.20.0](https://docs.vllm.ai/en/v0.20.0/api/vllm/model_executor/models/gemma4_mm/); [Google AI forum](https://discuss.ai.google.dev/t/gemma-4-27b-a4b-it-moe-on-vertex-ai-vllm-dependency-triangles-lora-and-vision-blockers/141868)
- vLLM tracking issue #29424 (opened Nov 25, 2025, closed as stale May 2026) covers **MoE** LoRA by quantization method. `compressed_tensors` is ✅ (test model qwen3-30b-a3b-w4a16, no notes) and bitsandbytes is ❌. GPTQ/AWQ MoE LoRA (PR #30442) is marked ✅, but a commenter reported garbage output with it. This is MoE only; the dense 31B/12B/E4B use the ordinary linear-layer LoRA path. — [vLLM issue #29424](https://github.com/vllm-project/vllm/issues/29424)
- vLLM forum: adapters work on 4-bit bnb/GPTQ/AWQ bases without merging. Adapters containing `embed_tokens` / `lm_head` weights can fail on quantized bases ("unsupported LoRA weight"), and the fix is to strip them to LoRA-only keys. — [vLLM forum](https://discuss.vllm.ai/t/support-for-deploying-4-bit-fine-tuned-model-with-lora-on-vllm/1186)
- Quality of the QAT int4 weights versus bf16 (Unsloth's GGUF analysis, which uses its own quantizer, not the w4a16-ct): for the 31B, naive Q4_0 from QAT gives mean KLD 0.093 and top-1 agreement 87.9%, while Unsloth's version gives 0.014 / 96.7%. For the 12B, 0.507 / 74.1% and 0.133 / 88.8% (the 12B is noticeably more sensitive). For E4B, 0.038 / 90.9% and 0.0012 / 98.5%. — [Unsloth Gemma 4 QAT](https://unsloth.ai/docs/models/gemma-4/qat)
- Google's QAT blog (Jun 5, 2026) says QAT simulates quantization during training and keeps quality "similar to bfloat16". It gives no numbers, says weights "can be fine-tuned directly" with Transformers and Unsloth, and gives no LoRA-on-QAT guidance. — [Google blog](https://blog.google/innovation-and-ai/technology/developers-tools/quantization-aware-training-gemma-4/)
- Community `gemma-4-31B-it-qat-bnb-4bit` (Nekochu / Luminia): NF4 built from `unsloth/gemma-4-31B-it-qat-q4_0-unquantized` (bf16, about 58 GB). 600 decoder linears across 60 layers are quantized, while embeddings, lm_head and vision stay bf16. About 17.8 GB on GPU, "fits comfortably on a single 24 GB GPU for inference / QLoRA". Mean KLD versus its own bf16 is 0.386 (QAT→NF4) versus 1.113 (vanilla→NF4) on WikiText-2. The author warns that NF4 "only partially inherits the QAT benefit". — [Friendli mirror of model card](https://friendli.ai/models/Luminia/gemma-4-31B-it-qat-bnb-4bit)
- PEFT documents LoftQ, which initialises LoRA to compensate for quantization error of the quantized base. QA-LoRA (arXiv 2309.14717) makes adapters mergeable into group-wise INT4. LoTA-QAF argues that 16-bit adapters on quantized weights reintroduce quantization error. — [PEFT quantization guide](https://huggingface.co/docs/peft/v0.20.0/developer_guides/quantization); [QA-LoRA](https://arxiv.org/pdf/2309.14717)
- An EMNLP 2026 paper claims to be "the first to systematically verify the transferability of BF16 adapters trained on a 4-bit-quantized base" (Llama-3 NF4 → Llama-3.1). I could not extract its numbers (the PDF did not parse). — [EMNLP 2026 main 1332](https://aclanthology.org/2026.emnlp-main.1332.pdf)
- Competition harness: `discover_adapters()` sets `enable_lora`, `max_loras = len(adapters)` and `max_lora_rank = max(detected ranks)` (cap 128). The sample adapters are 31B-shaped dummies (r = 4, `lora_B` all zeros), so the organisers tested that adapters *load*, not that they help. — local `data/HARNESS_README.md` §3.4 and `.claude/competition-notes.md` (competition-provided, not public URLs)

### Inferences
- **Train on the served weights.** The served model is int4 group-32 with per-group scales, and `lm_head` is bf16. Decompressing the w4a16-ct checkpoint to bf16 gives exactly the effective weights vLLM multiplies with. An adapter trained on that is not mismatched at all. Loading it requires Transformers/compressed-tensors decompression (`run_compressed=False`-style loading) **[unverified for Gemma 4; test it]**. That base is about 62 GB in bf16, so training needs the model split across the 4 L4s (see Q3). The second-best option is the `qat-q4_0-unquantized` bf16 parent, whose weights differ from the served ones only by the int4 rounding. The worst option of the three is QLoRA on vanilla (non-QAT) `gemma-4-31b-it` NF4, which mismatches twice (different base and different quantizer).
- QLoRA on the QAT-NF4 build (single-GPU-friendly) gives a mismatch roughly the size of NF4-vs-int4g32 rounding. That is probably tolerable for a format/discipline adapter, but it is unmeasured. Always A/B the adapter **on the w4a16-ct base in vLLM** (the debug notebook), not on the training model.
- The 12B appears the most quantization-sensitive in Unsloth's table, so the mismatch risk is highest there.
- Do not train or save `embed_tokens` / `lm_head` (`modules_to_save`). They fail on quantized bases in vLLM, and with a 262,144-token vocabulary a full `lm_head` copy alone is about 2.8 GB at 31B, which would break the 3 GiB limit.

### Gaps
- No published measurement of quality loss from serving a bf16-trained or NF4-trained LoRA on a compressed-tensors int4 base, for any model.
- I did not confirm from vLLM docs or tests that *dense* compressed-tensors (Marlin W4A16 kernel) plus LoRA is covered by CI. vLLM's general LoRA-with-quantization example (AWQ/GPTQ/bnb) is from memory **[unverified]**. The exact vLLM version in the scoring image is not documented, so check it in the Kaggle notebook.
- Whether `run_compressed=False` / decompression works for Gemma 4 multimodal classes in the current Transformers version is untested.

## Q2. Gemma 4 specifics that affect LoRA (sizes, architecture, target modules, official guides)

### Takeaway
All three candidate sizes are dense with hybrid attention: 5 sliding-window layers per global layer. The global layers use a 512-dim head, fewer KV heads and a shared K=V projection (`attention_k_eq_v`) on 31B/12B. LoRA should target the decoder's q/k/v/o/gate/up/down, restricted to the language model (not the vision/audio towers). Unsloth is the only vendor guide with Gemma 4 LoRA numbers. Google has no LoRA-on-QAT guidance.

### Cited Findings
- **[verified, config.json]** Text config of the served checkpoints:

| | 31B | 12B | E4B |
|---|---|---|---|
| hidden_size | 5376 | 3840 | 2560 |
| intermediate_size | 21504 | 15360 | 10240 |
| layers (global) | 60 (10) | 48 (8) | 42 (7) |
| attention heads / KV heads (sliding) | 32 / 16 | 16 / 8 | 8 / 2 |
| global KV heads | 4 | 1 | n/a |
| head_dim / global_head_dim | 256 / 512 | 256 / 512 | 256 / 512 |
| sliding_window | 1024 | 1024 | 512 |
| attention_k_eq_v | true | true | false |
| num_kv_shared_layers | 0 | 0 | 18 |
| per-layer input embeddings | no | no | yes (256) |
| vocab | 262,144 | 262,144 | 262,144 |

  — [31B config](https://huggingface.co/google/gemma-4-31B-it-qat-w4a16-ct/resolve/main/config.json); [12B config](https://huggingface.co/google/gemma-4-12B-it-qat-w4a16-ct/resolve/main/config.json); [E4B config](https://huggingface.co/google/gemma-4-E4B-it-qat-w4a16-ct/resolve/main/config.json)
- Google model card: the 31B dense model has about 30.7B parameters and 60 layers, and uses a 1024-token sliding window interleaved with global attention (the last layer is always global). Global layers share keys and values ("unified Keys and Values") and use proportional RoPE. Context is 256K for 12B/31B and 128K for E2B/E4B. — [Gemma 4 model card](https://ai.google.dev/gemma/docs/core/model_card_4)
- Unsloth Gemma 4 training guide. VRAM: E2B LoRA 8-10 GB, E4B 10 GB (intro) or 17 GB (LoRA section), **31B QLoRA 22 GB**, 26B-A4B LoRA >40 GB ("MoE QLoRA not recommended, dense 31B is fine"). Defaults: r = 8, alpha = 8, dropout 0, lr 2e-4 ("Reduce to 2e-5 for long training runs"), batch 1 × grad accumulation 4, adamw_8bit, max_seq_length 8192 in the example. Targets via `finetune_language_layers / attention / mlp`, with `target_modules="all-linear"` optional. **No multi-GPU documentation and no QAT mention.** Known bugs: E2B/E4B produced garbage logits with `use_cache=False` because of KV-shared layers (fixed in Unsloth), and an IndexError on 31B/26B inference with `num_kv_shared_layers=0`. Expected training loss is 1-3 for 31B and 13-15 for E2B/E4B ("perfectly normal"). — [Unsloth Gemma 4 train](https://unsloth.ai/docs/models/gemma-4/train)
- vLLM's Gemma 4 class packs q/k/v and gate/up for LoRA. — [vLLM gemma4_mm docs](https://docs.vllm.ai/en/latest/api/vllm/model_executor/models/gemma4_mm/)

### Inferences
- With `attention_k_eq_v=true`, the 31B/12B global layers probably have no separate `v_proj`. A PEFT `target_modules` list naming `v_proj` will just skip those layers, but check that the adapter keys match what vLLM's packed `qkv_proj` mapping expects. Run a load test of a real (non-zero) adapter in vLLM before any long training run.
- Use a regex such as `.*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$` rather than `all-linear`, so the vision tower linears are left out (vLLM's tower-connector LoRA is behind a separate flag).
- E4B's KV-shared layers and per-layer embeddings make it the variant with the most Gemma-4-specific training bugs. Use Unsloth's patched path for it.
- Gemma 3 is not needed as a proxy: the configs and Unsloth's guide are Gemma 4 specific. What is missing is SWE/agent fine-tuning results on any Gemma version.

### Gaps
- No official Google LoRA fine-tuning guide for Gemma 4 text models (Keras / ai.google.dev) was checked in this session.
- Exact PEFT module names inside `Gemma4ForConditionalGeneration`, and whether global layers lack `v_proj`, were inferred from the config, not from the model code.

## Q3. Memory, throughput and whether Kaggle fits a run

### Takeaway
31B: a bf16-LoRA or QLoRA run split across the 4 L4s is feasible in memory at 16-32k tokens. Throughput is the binding constraint: roughly **100-200 trained tokens/s**, i.e. about **0.4-0.7M tokens per wall-hour**. One 12-hour session therefore trains about **5-8M tokens, roughly 250-400 trajectories of 20k tokens per epoch**. That is about one to two runs in the remaining budget, with nothing left for iteration. 12B is about 2.5x cheaper per token, and E4B about 7x cheaper and parallelisable on 4 GPUs. **[estimates]**

### Cited Findings
- Kaggle: 12-hour limit for CPU/GPU sessions. The weekly GPU quota is about 30 h, and reports vary (30-41 h). Interactive sessions count while idle. — [knowledge base quoting Kaggle docs](https://huggingface-proxy.pages.dev/datasets/John6666/knowledge_base_md_for_rag_1/blob/93babea0b1c303124af8c062c459fbceea4c3208/kaggle_20251121.md); [gpuperhour](https://gpuperhour.com/blog/free-cloud-gpus-and-credits)
- Competition: L4x4 (4 × 24 GB) machines are available only to notebooks attached to the competition, internet must be disabled, and **quota burns at 2x**. — local `.claude/competition-notes.md`
- Unsloth requirements: 32B QLoRA needs about 26 GB minimum and 32B 16-bit LoRA about 76 GB ("absolute minimum"). Unsloth's Gemma 4 guide says 31B QLoRA needs 22 GB (sequence length not stated). — [Unsloth requirements](https://docs.unsloth.ai/get-started/beginner-start-here/unsloth-requirements); [Unsloth Gemma 4](https://unsloth.ai/docs/models/gemma-4/train)
- Unsloth's older L4 benchmark: Llama-3.1-8B QLoRA reaches 20,601 tokens max context on 24 GB with Unsloth versus 5,901 with HF + FA2. This is the only 24 GB long-context figure found, and it is for 8B. — [Unsloth benchmarks](https://docs.unsloth.ai/basics/unsloth-benchmarks)
- Answer.AI FSDP + QLoRA is the established recipe for sharding a QLoRA model across consumer GPUs (70B on 2 × 24 GB). — [Answer.AI](https://www.answer.ai/posts/2024-03-06-fsdp-qlora.md)
- Data scale from the prior note: SWE-Gym trajectories average about 18.6k tokens, with 32,768-token training context. — [SWE-Gym](https://arxiv.org/html/2412.21139v1)

### Inferences (all [estimate])
- **Memory, 31B, single L4, QLoRA:** NF4 weights take about 17.8 GB. A r = 16 adapter (122M params) with fp32 master weights and Adam states takes about 2 GB. That leaves about 4 GB for activations. Checkpointed hidden states alone cost T × 5376 × 2 bytes × 60 layers, about 10 GB at T = 16k. Full logits are T × 262,144 × 2 bytes, about 8.6 GB at 16k unless chunked. **So one L4 is realistic only at about 4-8k tokens**, even with Unsloth's offloaded checkpointing and chunked cross-entropy. Agent trajectories need the 4-GPU split.
- **Memory, 31B, 4 L4 split** (`device_map` layer split or FSDP-QLoRA): NF4 is about 4.5 GB per GPU and bf16-QAT about 15.5 GB per GPU, which leaves 8-19 GB per GPU for activations. 16-32k tokens fit with gradient checkpointing and chunked loss. The bf16 option is the mismatch-free path from Q1. A naive `device_map` split runs layers sequentially, so throughput is about one GPU's worth, while FSDP/DeepSpeed can use all four. FSDP-QLoRA support for Gemma 4 is unverified.
- **Throughput model:** training cost ≈ 6 × N × T FLOPs (forward, backward through activations, and gradient-checkpoint recompute; frozen weights skip weight-gradient work but recompute adds it back). Attention at 32k adds about 15-20% for the 31B's 10 global layers. With N ≈ 31e9, that is about 1.9e11 FLOP/token. An L4 delivers about 121 dense bf16 TFLOPS (NVIDIA spec, not re-checked here), and long-sequence QLoRA typically reaches 20-35% MFU. That gives **about 130-230 tok/s per busy GPU**. A sequential 4-GPU split stays near 1 GPU's worth, and FSDP adds perhaps 2-3x minus communication over PCIe.
- **Budget arithmetic:** about 30 quota-hours per week at 2x is 15 wall-hours of L4x4 per week. Before Dec 2 there are about 2 weeks, so about **30 wall-hours in total**, shared with evaluation runs (a 31B eval on the debug set also needs the L4x4).
  - **31B:** at about 150 tok/s, one 12-hour session trains about 6.5M tokens, which is about 325 trajectories × 20k tokens × 1 epoch. Checkpoint every 1-2 hours (12-hour hard stop). 1,000 trajectories × 20k × 2 epochs (40M tokens) is about 74 wall-hours, which is **not feasible**.
  - **12B:** about 7.2e10 FLOP/token, about 400 tok/s per GPU. QLoRA fits on one L4 at 16k (about 7 GB weights), so 4-way DDP is possible at about 1,200-1,500 tok/s. 1,000 × 20k tokens is about 4-5 hours per epoch.
  - **E4B:** about 4B effective compute per token, about 1,000 tok/s per GPU, 4-way DDP about 3,000-4,000 tok/s. 1,000 × 20k tokens is about 1.5-2 hours per epoch.
- **Data generation is extra.** Collecting native trajectories (running the agent on Docker tasks) is not possible inside the offline L4 notebook unless the task environments are available there. Re-rendered public trajectories avoid this cost; see the prior note, Q3.

### Gaps
- No measured Gemma 4 31B training throughput or max sequence length on L4 (single or 4x). A one-hour micro-benchmark (e.g. 50 steps at 16k) is the only way to pin this down.
- No confirmation that FSDP-QLoRA or DeepSpeed ZeRO-3 works with Gemma 4 in current Transformers/PEFT.
- The quota multiplier and the remaining quota should be read from the user's Kaggle account. Third-party sources disagree.

## Q4. Hyperparameters for agentic/code LoRA SFT, and LoRA vs full fine-tuning

### Takeaway
Reported recipes cluster at r = 16-64 on all linear layers (attention and MLP), alpha = r to 2r, LR 1e-4 to 5e-4 for LoRA (about 10x the full fine-tuning LR), 1-3 epochs (up to 5 on tiny sets), 32k context, and loss on assistant turns only. LoRA roughly matches full fine-tuning on small-to-medium SFT sets, which is the regime here, and forgets less. No SWE-bench head-to-head comparison exists.

### Cited Findings
- SWE-Gym MoatlessTools 32B agent: **LoRA r = 64, lr 5e-4, 5 epochs, one H100**, comparable to the fully fine-tuned OpenHands variant. Full fine-tuning runs in SWE-Gym/SWE-smith used lr 1e-4 / 5e-5, up to 3-5 epochs, 32,768 context. — [SWE-Gym](https://arxiv.org/html/2412.21139v1); [SWE-smith](https://arxiv.org/html/2504.21798)
- Thinking Machines, "LoRA Without Regret" (2025): LoRA matches full fine-tuning on small-to-medium SFT datasets and underperforms when data exceeds its capacity. The same post recommends applying LoRA to all layers, MLP in particular, and an LR about 10x the full fine-tuning LR (these recommendations are from the blog, not re-fetched this session). — [Thinking Machines](https://thinkingmachines.ai/blog/lora/)
- Biderman et al., "LoRA Learns Less and Forgets Less" (TMLR 2024): on code and math, LoRA underperforms full fine-tuning in continued pretraining and less so in instruction fine-tuning, but preserves base-model abilities better. Targeting all modules and higher ranks narrows the gap. (Summary from memory; verify specifics.) — [arXiv 2405.09673](https://arxiv.org/abs/2405.09673)
- Unsloth Gemma 4 defaults: r = 8, alpha = 8, lr 2e-4 (2e-5 for long runs). A community 31B guide uses r = 32 / alpha = 64. — [Unsloth Gemma 4](https://unsloth.ai/docs/models/gemma-4/train); [cloudinsight guide](https://cloudinsight.cc/en/blog/gemma-4-fine-tuning)
- FireAct (Llama-2-7B, agent trajectories): full fine-tuning 30.2 vs LoRA 26.2 EM. — [FireAct](https://arxiv.org/pdf/2310.05915)

### Inferences
- Starting point for 31B on a few hundred trajectories: r = 16 (or 32), alpha = 32, all decoder linears, lr 1e-4 to 2e-4 cosine, warmup about 3%, 1-2 epochs, effective batch 8-16 sequences, loss masked to model turns (including tool-call turns), max length 24-32k. Keep the adapter small: the goal is tool discipline, loop avoidance and edit format, not new knowledge, and smaller rank and LR forget less of the strong base.
- Because Gemma 4 31B-it is a strong instruct base, the main failure risk is degrading it, not undertraining it (compare SWE-Gym's naive self-improvement regression in the prior note). Evaluate one checkpoint per epoch and keep the base as the fallback.

### Gaps
- No LoRA-vs-full-fine-tuning comparison on long (10-30k token) multi-turn tool-use trajectories with resolve rate as the metric.
- No Gemma-specific hyperparameter study for agent SFT.

## Q5. Adapter sizes versus the 3 GiB limit

### Takeaway
**[verified calculation from the official configs]** For the 31B, an all-decoder-linear adapter (bf16 safetensors) is about 117 MiB at r = 8, 234 MiB at r = 16, 467 MiB at r = 32, 934 MiB at r = 64 and 1.87 GiB at r = 128. Saved in fp32 the sizes double, so r = 128 fp32 (3.7 GiB) breaks the limit. Size is not a constraint for r ≤ 64 in bf16, even with 2-3 adapters.

### Cited Findings
- Computed as r × Σ(in + out) over q/k/v/o/gate/up/down of each decoder layer. Sliding layers use head_dim 256, global layers head_dim 512 with K=V shared (no v_proj, an assumption). Dimensions come from the official configs ([31B](https://huggingface.co/google/gemma-4-31B-it-qat-w4a16-ct/resolve/main/config.json), [12B](https://huggingface.co/google/gemma-4-12B-it-qat-w4a16-ct/resolve/main/config.json), [E4B](https://huggingface.co/google/gemma-4-E4B-it-qat-w4a16-ct/resolve/main/config.json)):

| rank | 31B params / bf16 | 12B bf16 | E4B bf16 | 31B attention-only bf16 |
|---|---|---|---|---|
| 8 | 61M / 117 MiB | 63 MiB | 35 MiB | 43 MiB |
| 16 | 122M / 234 MiB | 125 MiB | 70 MiB | 86 MiB |
| 32 | 245M / 467 MiB | 250 MiB | 140 MiB | 172 MiB |
| 64 | 490M / 934 MiB | 500 MiB | 280 MiB | 343 MiB |
| 128 | 979M / 1.87 GiB | 1.0 GiB | 560 MiB | 687 MiB |

- These match the harness README's guide (r = 16 about 110-220 MB, r = 64 about 450-900 MB, r = 128 about 0.9-1.8 GB for 31B). The harness caps `max_lora_rank` at 128, and the 3 GiB limit includes `adapters/`. — local `data/HARNESS_README.md` §3.4

### Inferences
- PEFT saves in the training dtype. Cast the adapter to bf16 before packaging, and never include `modules_to_save` (a full `lm_head` at 262k × 5376 is about 2.8 GB).
- vLLM reserves GPU memory for `max_loras × max_lora_rank` buffers. A high rank on several adapters reduces KV-cache space for the 32k context **[unverified magnitude]**. Fewer, smaller adapters are safer.

### Gaps
- vLLM LoRA buffer memory cost on 4x L4 TP = 4 for r = 64 was not measured.

## Q6. Chat template / tool-call / thinking-token correctness

### Takeaway
Training text must be rendered with the exact Gemma 4 chat template the harness serves through (vLLM `tool_call_parser=gemma4`, `reasoning_parser=gemma4`, `<|channel>` / `<channel|>` thought delimiters). Earlier thoughts must not be kept in multi-turn history. A template or EOS mismatch is the most commonly reported cause of a fine-tuned model doing worse after export.

### Cited Findings
- Unsloth: use the `gemma-4` or `gemma-4-thinking` templates (thinking suggested for 26B/31B). Thinking enabled adds a `<|think|>` system turn. Thinking disabled ends the prompt with an empty `<|channel>thought\n<channel|>` block. In multi-turn data, keep only the final visible answer and do not feed earlier thought blocks back. Keep ≥75% reasoning examples to preserve thinking. Use the same template at inference as in training. — [Unsloth Gemma 4](https://unsloth.ai/docs/models/gemma-4/train)
- Harness: vLLM with `tool_call_parser='gemma4'`, `reasoning_parser='gemma4'`, `max_model_len=32768`. With LoRA over the OpenAI endpoint, use `include_thoughts` + `thinking_budget` rather than `thinking_level`. The forum reports that vLLM drops `reasoning_content` between tool calls (thread 744354). — local `data/HARNESS_README.md` §2-3; `.claude/competition-notes.md`
- A community report says LoRA is silently ignored in vLLM if the adapter is not enabled or not named in the request **[unverified]**. — [gemma4-ai.com](https://gemma4-ai.com/zh/blog/gemma4-vllm-lora-adapter-ignored)

### Inferences
- The safest renderer is the tokenizer's own `chat_template` from the **w4a16-ct repo** (the one vLLM loads), applied to OpenAI-style messages with `tools=` set to the harness's ADK tool schema. The adapter then learns the exact tool-declaration text and tool-call tokens it will see at scoring time.
- Because the harness drops reasoning between tool calls, training data should match: thoughts only on the current turn, and none in history.
- Validate by sending a rendered training prompt through the vLLM server with the adapter and checking that the parser extracts tool calls. Garbage or unparsed calls point to a template mismatch.

### Gaps
- No public documentation of how ADK + LiteLLM serialise tool results into Gemma 4 turns. Capture it from a real harness run log rather than guessing.

## Q7. Cheaper alternatives: smaller base with LoRA, or prompt/skill changes

### Takeaway
On the evidence, a LoRA'd E4B/12B is unlikely to beat the 31B base on SWE tasks with only a few hundred to 1k trajectories. Literature at 7-8B needs thousands of trajectories for +10-20 points. The single-base rule means a small model cannot be mixed with 31B. The cheapest viable fine-tuning path is a **small r = 16 adapter on the 31B, trained on the QAT weights, on 200-400 filtered trajectories, one epoch in one 12-hour session, with prompt-only v-best as the fallback**. With about 15 days and about 30 L4x4 wall-hours left, prompt/skill work probably has the better expected value per GPU-hour.

### Cited Findings
- Small-model SFT: SWE-AGILE took Qwen3-8B from 15.8% to 21.5% with 2.2k trajectories. Klear-AgentForge-8B went from 8% to 38% with a much larger corpus. LoRA SFT of a 7B on 500-2k trajectories gave "near-zero" resolve rates (Han 2026). — [SWE-AGILE](https://arxiv.org/pdf/2604.11716); [Klear-AgentForge](https://arxiv.org/pdf/2511.05951); [arXiv 2607.17205](https://arxiv.org/abs/2607.17205)
- 32B with 500 trajectories (full fine-tuning) reached 28.2% from a weak base (7%). — [SWE-smith](https://arxiv.org/html/2504.21798)
- Unsloth's QAT table shows the 12B as the most quantization-damaged of the served sizes (top-1 74-89% versus 31B 88-97%). — [Unsloth Gemma 4 QAT](https://unsloth.ai/docs/models/gemma-4/qat)
- Forum thread 750974 compares 31B, 12B and E4B on the competition (contents summarised in local notes, not re-read here). — local `.claude/competition-notes.md`

### Inferences
- **Ranking of paths by cost-effectiveness [estimate]:**
  1. Prompt, skill and tool changes on 31B: no training cost, and evaluation uses the same notebook.
  2. 31B + r = 16 adapter on QAT weights, about 300 trajectories (re-rendered public plus any self-generated resolved runs), one epoch. About 12 wall-hours of training plus about 2 eval runs, roughly the entire remaining quota. Expected gain is uncertain and could be negative. Worth it only if the data pipeline is ready this week.
  3. 12B or E4B + LoRA: cheap to iterate (hours, not a full session), useful to **debug the pipeline end to end** (template, adapter keys, vLLM loading, A/B harness). Unlikely to beat 31B-base unless the 31B is bottlenecked by the 12-hour scoring wall-clock budget (only relevant if 31B cannot finish all tasks in time).
- **Go / no-go checks, in order (cheap to expensive):** (a) a non-zero dummy adapter on 31B-w4a16-ct loads in the harness's vLLM and changes logits; (b) an E4B end-to-end LoRA on 100 trajectories loads, parses tool calls and does not regress; (c) a one-hour 31B throughput micro-benchmark at 16k on the 4-GPU split; (d) only then a full 31B session.
- Where the remaining risk lies: data (scaffold-faithful trajectories), not memory or adapter size. Both of those are solved problems for r ≤ 64.

### Gaps
- No public result of a fine-tuned Gemma 4 E4B/12B against Gemma 4 31B-it on any SWE benchmark.
- No measurement of how often 31B hits the 12-hour scoring wall-clock limit, which would decide whether a faster small model has any edge.
