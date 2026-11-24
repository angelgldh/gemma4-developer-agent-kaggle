# Budgeting tool calls/time and context management for LLM coding agents (what transfers to Gemma 4 31B 4-bit, prompt/config only)

Scope reminder: our agent runs on a declarative ADK bundle with about 40 tool calls and 8 minutes per task, offline. The harness keeps the full history. Its only budget signal is a warning in the last 10 calls. Everything below is judged by whether it can be approximated with prompt wording, a helper script that prints text (a "footer"), or limits we choose.

## Q1. What does the evidence say about telling the model its remaining budget/time, and how often?

### Takeaway
The two best measured results both show the remaining budget after **every** step, not only near the end. BATS/Budget Tracker (Google, Nov 2025) inserts a `<budget>` block after each tool response. A per-step "turns remaining" reminder on SWE-bench Verified (TRAE Agent, ICSE'26) was worth **+8 points** (63% to 71%) for Claude 4 Sonnet at a fixed cap. Both results come from frontier models only. I found no study on a 30B-class open model, so for Gemma this transfer is an inference, not a measurement.

### Cited Findings
**Budget Tracker / BATS (Liu et al., Google, arXiv 2511.17006, v1 21 Nov 2025, v2 Aug 2026, COLM 2026)**
- Why it exists: "simply raising the tool-call budget does not improve performance". Agents without budget awareness hit a performance ceiling. — [arXiv abs](https://arxiv.org/abs/2511.17006)
- Format: a `<budget>` block reading "Tool_i Budget Used: ##, Tool_i Budget Remaining: ##" plus "Make the best use of the available resources." It is inserted **immediately after each tool response** in the ReAct loop. The first iteration also gets a policy guideline describing the budget regimes. — [arXiv HTML v2](https://arxiv.org/html/2511.17006v2)
- Regime policy (Appendix D.1, paraphrased by the fetch tool, not verbatim):
  - HIGH (70% or more left): broad exploration, 3-5 queries.
  - MEDIUM (30-70%): 2-3 refined queries, "converge and eliminate uncertainty".
  - LOW (10-30%): 1 focused query, "verify a single critical fact or finalize".
  - CRITICAL (under 10%): avoid the depleted tool and answer.
  - The prompt also says the agent "must ADAPT your strategy dynamically to the current budget state." — [arXiv HTML v2](https://arxiv.org/html/2511.17006v2)
- Gains at a budget of 100 calls per tool (ReAct to ReAct+Tracker), on BrowseComp / BrowseComp-ZH / HLE-Search:
  - Gemini-2.5-Pro: 12.6 to 14.6 / 31.5 to 32.9 / 20.5 to 21.8
  - Gemini-2.5-Flash: 9.7 to 10.7 / 26.5 to 28.7 / 14.7 to 17.3
  - Claude-Sonnet-4: 12.2 to 14.0 / 29.1 to 31.1 / 20.5 to 23.0 — [arXiv HTML v2](https://arxiv.org/html/2511.17006v2)
- Efficiency, Gemini-2.5-Pro on BrowseComp: plain ReAct scores 10.3% at budget 10, 10.5% at 30 and 12.6% at 100, so it saturates. Tracker at budget 10 already scores 12.8%. Against ReAct at 100, that is 40.4% fewer search calls and 31.3% lower cost. — [arXiv HTML v2](https://arxiv.org/html/2511.17006v2)
- Saturation cause: ReAct "stops early, believing it has a sufficient answer or is stuck" even though context is not full. — [arXiv HTML v2](https://arxiv.org/html/2511.17006v2)
- BATS (tracker + planning + a verifier that outputs SUCCESS/CONTINUE/PIVOT) at budget 100, Gemini-2.5-Pro: 24.6 / 46.0 / 27.0, against ReAct 12.6 / 31.5 / 20.5.
  - In the ablation, removing verification costs the most on BrowseComp: 18.7 to 15.4. — [arXiv HTML v2](https://arxiv.org/html/2511.17006v2)
- Scope caveat: the main domain is web search. The paper reports a SWE-bench Verified generalization with Gemini-3-Flash-Preview, but my fetch could not retrieve those numbers. No small or open model is evaluated. — [arXiv HTML v2](https://arxiv.org/html/2511.17006v2)

**Turn-control on SWE-bench Verified ("More with Less", arXiv 2510.16786, ICSE'26, v2 25 Nov 2025)**
- Setup: TRAE Agent with tools str_replace_editor, bash and task_done, on 100 SWE-bench Verified tasks. Models: Claude 4 Sonnet, Gemini 2.5 Pro, GPT-4.1, all closed. — [arXiv HTML](https://arxiv.org/html/2510.16786v2)
- Fixed cap at the 75th percentile of baseline turns, solve rate and cost against unlimited:

  | Model | Unlimited | Fixed cap (75th pct) | Cost change |
  |---|---|---|---|
  | Claude 4 Sonnet | 75% | 71% | -23.6% |
  | Gemini 2.5 Pro | 63% | 65% | -68.3% |
  | GPT-4.1 | 62% | 57% | -38.4% |

  — [arXiv HTML](https://arxiv.org/html/2510.16786v2)
- Dynamic cap: start at a lower percentile and give one extension if there is no patch yet. The extension reminder reads "ENVIRONMENT REMINDER: You have used up all turns but have not yet completed the task." Going 50th to 75th percentile cuts a further 12-24% of cost at comparable solve rate. — [arXiv HTML](https://arxiv.org/html/2510.16786v2)
- **A reminder of remaining turns after each step matters.** Removing it at the 75th-percentile cap drops Claude from 71% to 63%. — [arXiv HTML](https://arxiv.org/html/2510.16786v2)
- Turn percentiles (25th/50th/75th) show how few turns strong models need: Gemini 2.5 Pro 19 / 28.5 / 44.5; Claude 44 / 52 / 63.75; GPT-4.1 38.75 / 49.5 / 66.25. — [arXiv HTML](https://arxiv.org/html/2510.16786v2)

**Step limits and small models (SWE-smith, arXiv 2504.21798, 2025)**
- SWE-agent-LM-32B (Qwen2.5-32B fine-tune) scores 40.2% on SWE-bench Verified with a 75-step limit at temperature 0. — [arXiv HTML](https://arxiv.org/html/2504.21798)
- **53% of the 32B model's failures are tied to runtime limits** (cost, calls or time), versus rarely for Claude 3.7 Sonnet. More than half of unresolved instances end at the limit, "often before any source code is modified". Localization is the dominant failure mode. — [arXiv HTML](https://arxiv.org/html/2504.21798)
- Steps on resolved tasks average 24.9 (32B) and 29.1 (Claude 3.7). Still, 31 instances were resolved only after 40 or more steps. — [arXiv HTML](https://arxiv.org/html/2504.21798)
- On naturally terminated runs the 32B model is about 60% accurate, against 63% for Claude. Most of the gap is running out of budget. — [arXiv HTML](https://arxiv.org/html/2504.21798)

**SWE-agent (arXiv 2405.15793, May 2024; GPT-4 Turbo, Claude 3 Opus)**
- Cost limit was $4 per instance. When a run hits the limit, the edits it has made are auto-submitted. — [arXiv HTML](https://arxiv.org/html/2405.15793)
- Resolved instances have a median of 12 steps ($1.21). Unresolved instances average 21 steps ($2.52). 93% of resolved instances were submitted before the budget ran out, against 69% of all instances. Resolution correlates with earlier submission. — [arXiv HTML](https://arxiv.org/html/2405.15793)

**Current scaffold configs**
- mini-swe-agent's SWE-bench config uses step_limit 250, cost_limit $3 and a 60 s command timeout. Its prompt does **not** state the remaining budget. — [mini-swe-agent swebench.yaml](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/benchmarks/swebench.yaml)
- SWE-agent's Anthropic benchmark configs set per_instance_call_limit to 150 and per_instance_cost_limit to $2-3. — [SWE-agent config 250522](https://github.com/SWE-agent/SWE-agent/blob/main/config/benchmarks/250522_anthropic_filemap_simple_review.yaml)

### Inferences
- For us, the evidence supports a per-call footer such as `[budget] call 17/40 used, 23 left, ~4:10 of 8:00 elapsed, phase: EDIT`. It is better than relying on the harness's last-10 warning. A helper script can print it; something like `bash /skills/.../budget.sh` called before each action would cost a call, so a cheaper option is to ask the model to self-count in its thought line. Self-counting by a 31B model is unmeasured and may drift. The script is more reliable but spends tool calls, so a good compromise is to call it only at phase transitions, e.g. every about 10 calls.
- A four-regime policy (HIGH/MEDIUM/LOW/CRITICAL mapped to explore / converge / verify-only / submit now) transcribes directly into the system prompt.
- SWE-smith shows the 32B open model's main loss is ending at the limit **before editing**. For Gemma 4 31B with only 40 calls, the most valuable budget rule is probably a hard "edit by call N" deadline, not a stop rule.
- Unresolved runs are long in SWE-agent (21 vs 12 steps) and in SWE-Effi (unresolved attempts use more than 4x the resources). So a long run is a signal of failure, and an early "submit best attempt" rule costs little.

### Gaps
- No found study measures budget prompts on a 7-32B open model, or on wall-clock time budgets as opposed to call counts.
- The BATS SWE-bench Verified numbers (Gemini-3-Flash-Preview) were not retrieved.
- Reminder frequency was not ablated. Every-step display is compared only against no display.

## Q2. Which context reductions help small models most, and which can be done by prompt rules alone?

### Takeaway
Simple observation masking matches LLM summarisation on SWE-bench at about half the cost. It keeps the last M=10 turns' outputs, replaces older outputs with a placeholder and leaves actions intact. Collapsing to the last 5 observations gave +3 points in the original SWE-agent. Bounded output matters a lot: the file window of 100 lines beat both 30 lines and the full file by 4-5 points, and outputs are capped at about 10k characters with head and tail. We cannot mask history in the harness. What we can do by prompt alone is **prevent** big observations: ranged reads, `| head`/`| tail`, grep with `-n` and `-m`, and quiet pytest flags. A periodic self-written memo partly approximates summarisation.

### Cited Findings
**The Complexity Trap (arXiv 2508.21433, v3 27 Oct 2025; SWE-agent on SWE-bench Verified, 500 instances, 250-turn limit)**

Solve rate (%) and cost per instance for each context strategy:

| Model | Raw | Masking (M=10) | LLM-Summary |
|---|---|---|---|
| Qwen3-32B (no thinking) | 17.0 ($1.12) | 15.0 ($0.55) | 16.0 ($0.50) |
| Qwen3-32B (thinking) | 23.0 ($0.51) | 24.6 ($0.46) | 24.8 ($0.51) |
| Qwen3-Coder-480B | 53.4 ($1.29) | 54.8 ($0.61) | 53.8 ($0.64) |
| Gemini 2.5 Flash | 32.8 ($0.41) | 35.6 ($0.18) | 36.0 ($0.24) |
| Gemini 2.5 Flash (thinking) | 40.4 | 36.4 | 31.4 |

— [arXiv HTML](https://arxiv.org/html/2508.21433)
- Takeaways from the table: at the 32B size, reduction does not clearly help solve rate. The no-thinking run lost 1-2 points and the thinking run gained about 1.6-1.8. It mainly halves cost. — [arXiv HTML](https://arxiv.org/html/2508.21433)
- Summarisation lengthens trajectories by +13-15% turns against masking. Summaries hide signs that the agent is stuck, so it keeps going. For Qwen3-32B, masking raised mean turns by 13% against raw. — [arXiv HTML](https://arxiv.org/html/2508.21433)
- The masking window M=10 was best in their sweep. OpenHands needed M=58, so the window is scaffold-dependent. — [arXiv HTML](https://arxiv.org/html/2508.21433)
- A hybrid (mask, and summarise only rarely, every N=43 turns) gave +2.6 points against raw for Qwen3-Coder-480B on a 50-instance subset, and was 7-11% cheaper. — [arXiv HTML](https://arxiv.org/html/2508.21433)

**SWE-agent ACI ablations (arXiv 2405.15793, GPT-4 Turbo, SWE-bench Lite)**
- History: keeping the last 5 observations scored 18.0%, against 15.0% with full history (+3.0). — [arXiv HTML](https://arxiv.org/html/2405.15793)
- File viewer window: 100 lines scored 18.0%, 30 lines 14.3% and the full file 12.7%. — [arXiv HTML](https://arxiv.org/html/2405.15793)
- Search results are capped at 50. Above the cap, results are withheld and the agent is asked to search more specifically. — [arXiv HTML](https://arxiv.org/html/2405.15793)
- A lint guardrail on edits scored 18.0%, against 15.0% without it and 10.3% with no edit command. — [arXiv HTML](https://arxiv.org/html/2405.15793)
- After one failed edit, the chance of eventual edit success falls from 90.5% to 57.2%. Cascading failed edits explain 23.4% of failures. — [arXiv HTML](https://arxiv.org/html/2405.15793)
- In the current repo, `last_n_observations: n: 5` survives in the legacy 0.7 config. The 1.0 default config only uses `cache_control` (last_n_messages 2). — [SWE-agent 07.yaml](https://github.com/SWE-agent/SWE-agent/blob/main/config/sweagent_0_7/07.yaml), [default.yaml](https://github.com/SWE-agent/SWE-agent/blob/main/config/default.yaml)

**mini-swe-agent (linear full history, bash only)**
- The full history is kept with no condensing.
- Outputs of 10,000 characters or more are replaced by a warning, the first 5,000 characters and the last 5,000, with the elided count in between. The warning tells the model to use "head, tail or sed", a more selective grep pattern, or to redirect output to a file and search it.
- The environment sets PAGER=cat, TQDM_DISABLE=1 and PIP_PROGRESS_BAR=off. — [mini-swe-agent swebench.yaml](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/benchmarks/swebench.yaml)

**OpenHands condenser (blog, 9 Apr 2025)**
- Above a size threshold, old events are summarised: goals, progress, what remains, critical files and failing tests. Recent events are kept verbatim.
- On a SWE-bench Verified subset it solved 54% against 53% for the baseline, with up to 2x lower per-turn cost and slightly more turns. The model is not named in the post. — [OpenHands blog](https://openhands.dev/blog/openhands-context-condensensation-for-more-efficient-ai-agents)

**SWE-smith repetition (Qwen2.5-32B fine-tune)**
- More than 25% of the 32B model's trajectories contain a repeated action sequence of length 10 or more, against under 4% for Claude 3.7. Such a sequence means an 89% failure probability.
- 73% of the longest repeats are `str_replace_editor view`, i.e. re-reading files the model has already seen. Simple scaffold anti-repetition interventions "do not appear to improve resolve rates". — [arXiv HTML](https://arxiv.org/html/2504.21798)

**Long-context degradation**
- Chroma "Context Rot" (14 Jul 2025, 18 models including Qwen3-32B and Qwen3-8B):
  - On LongMemEval, every model did significantly better on focused prompts (about 300 tokens) than on full prompts (about 113k tokens).
  - Distractors compound the loss.
  - Qwen3-8B produced looping output from about 5k words.
  - Gemma was not tested. — [Chroma](https://www.trychroma.com/research/context-rot)
- Anthropic "Effective context engineering" (29 Sep 2025) recommends four techniques:
  - tool-result clearing, as "one of the lightest forms of compaction"
  - compaction, in Claude Code keeping the summary plus the 5 most recently accessed files
  - structured note-taking (NOTES.md or a to-do list)
  - just-in-time retrieval with head/tail
  - The post gives no percentages. — [Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)

**Learned memory/compression (needs training or a second model, so it does not transfer directly)**
- ACON (Microsoft, arXiv 2510.00615, ICML 2026):
  - Compression triggers at T_hist = 4096 and T_obs = 1024 (units presumably tokens). Peak tokens drop 26-54% with accuracy largely preserved, using gpt-4.1.
  - A small agent, Qwen3-14B, gains a lot: AppWorld 25.6% to 33.9%, and 8-objective QA EM 0.158 to 0.23 (+46%).
  - Its optimised guidelines say to keep causal relations, evolving state, preconditions, decision cues and action-outcome relations. — [arXiv HTML](https://arxiv.org/html/2510.00615v3)
- MEM1 (arXiv 2506.15841, Jun 2025): an RL-trained 7B model keeps a constant-size internal state each turn. On 16-objective QA it scores 3.5x better with 3.7x less memory than Qwen2.5-14B-Instruct. — [arXiv abs](https://arxiv.org/abs/2506.15841)

### Inferences
- What we can do by prompt alone:
  - "Read with line ranges of at most about 100 lines" (SWE-agent's best window).
  - "Pipe any command that may print a lot through `| head -60` or `| tail -40`."
  - "Use `grep -rn -m 20`."
  - "Run pytest with `-q -x --tb=short -p no:cacheprovider 2>&1 | tail -40`."
  - "Never cat whole files."
  - "Never re-read a range you have already seen; write down what you learned instead." This targets the 32B "view" loop.
- What a helper script can do:
  - A `memo.sh` that appends to `/tmp/memo.md` and prints it back. This approximates structured notes / ACON-style state: hypothesis, file:line of the bug, tests run, edits made, next step. Printing the memo pins the latest state near the end of the context, where attention is best.
  - A wrapper `run.sh <cmd>` that truncates to head and tail plus an elided count, like mini-swe-agent, if the harness's tools do not truncate already.
- What we cannot do: true masking or summarisation of old turns, because the harness keeps the full history. With about 40 calls and bounded outputs, the context probably stays modest anyway. Output bounding prevents most of the bloat that masking would remove.
- At 40 calls with outputs capped near 2-4k characters each, total context stays roughly under 60k tokens. Preventing large single observations matters more than history compression. Complexity Trap shows history compression mainly cuts cost, which we don't pay. Its effect on solve rate at 32B is mixed (-2 to +1.8 points).

### Gaps
- No found study isolates context-reduction effects on Gemma or on 4-bit quantised models.
- No direct measurement exists for "self-written memo" prompts without training, in coding agents.
- The SWE-smith appendices on history-processor settings and repetition mitigations (F.5.x) were not retrieved.

## Q3. Are there measured phase plans (explore N steps, then edit) or finish rules?

### Takeaway
No paper I found ablates an explicit "explore N steps then edit" schedule for SWE-bench. The closest measured evidence comes from four sources:
- the BATS budget-regime policy (explore / converge / verify / finalise by remaining fraction)
- dynamic turn caps with a single extension reminder
- SWE-agent's auto-submit of current edits at the limit
- "Overthinking" selection: picking lower-overthinking trajectories gives "almost 30%" better performance at 43% less compute

Standard scaffolds use a fixed qualitative workflow (find files, reproduce, edit, verify, edge cases, submit) with no step quotas.

### Cited Findings
- mini-swe-agent's recommended workflow is: analyse/read files, create a repro script, edit source, verify with the script, test edge cases. Submission is a separate, explicit step: write `git diff` to patch.txt, inspect it, then submit. "You CANNOT continue working ... after submitting". — [mini-swe-agent swebench.yaml](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/benchmarks/swebench.yaml)
- The BATS regime thresholds are 70% / 30% / 10% of budget remaining, mapped to explore, converge, verify-or-finalise and answer-now. A verifier step (SUCCESS/CONTINUE/PIVOT) was the most valuable component on BrowseComp. — [arXiv HTML v2](https://arxiv.org/html/2511.17006v2)
- Dynamic turn limit: a low first cap, then one extension with the "ENVIRONMENT REMINDER" if no patch exists yet. Going 50th to 75th percentile was 12-24% cheaper than a fixed 75th-percentile cap at similar solve rate. — [arXiv HTML](https://arxiv.org/html/2510.16786v2)
- SWE-agent auto-submits existing edits when the cost limit is hit, so a partial fix still gets scored. Resolved runs submit earlier, with a median of 12 steps. — [arXiv HTML](https://arxiv.org/html/2405.15793)
- "The Danger of Overthinking" (arXiv 2502.08235, Feb 2025) analyses 4,018 SWE-bench Verified trajectories.
  - It names three patterns: Analysis Paralysis, Rogue Actions and Premature Disengagement.
  - A higher overthinking score correlates with a lower resolve rate.
  - Choosing the lower-overthinking solution gives "almost 30%" better performance and 43% less compute. The model list was not visible in the abstract. — [arXiv abs](https://arxiv.org/abs/2502.08235)
- SWE-smith: the 32B model often hits the limit before editing any source, and localization is its dominant failure. — [arXiv HTML](https://arxiv.org/html/2504.21798)

### Inferences
- A defensible plan for 40 calls / 8 minutes combines the BATS fractions with SWE-smith's "never edited" failure:
  - Calls 1-12, LOCATE: grep/read ranges and write a memo line with the file:line hypothesis.
  - By call 15 at the latest, make the first edit. This is a hard rule: "if not yet edited at call 15, edit your best hypothesis now."
  - Calls 15-32, VERIFY/ITERATE: repro and targeted tests.
  - From about call 33, or about 6:30 elapsed, CRITICAL: no new exploration. Check `git diff` and call `submit_patch()`.
  These numbers are my extrapolation and need a local A/B, e.g. a variant of the current submission.
- Finish rule from the evidence: submit as soon as the repro passes and the targeted tests pass. Do not run "edge-case" exploration when under 30% of budget is left. Always submit a best-effort patch rather than none, mirroring SWE-agent's auto-submit.
- Anti-paralysis rule: "If two consecutive calls taught you nothing new, edit your best hypothesis." This addresses Analysis Paralysis and the 32B repeat loops. Note that SWE-smith says scaffold-level anti-repetition did not raise resolve rate, so gains are uncertain.

### Gaps
- No found ablation of explicit step-quota phase plans on SWE-bench, for any model size.
- "Thinking vs Doing" (test-time interaction scaling, 2025) was not retrieved within the tool budget. Its numbers are not included.
- I found no direct SWE-agent, OpenHands or mini-SWE-agent paper figure of resolve rate against step limit.
  - SWE-smith estimates resolution at smaller limits from a 75-step run and says the 32B model does relatively better at very low limits. I did not retrieve exact values.
  - SWE-Effi (arXiv 2509.09853) reports that unresolved attempts use more than 4x the resources of resolved ones. That figure comes from a search snippet and was not verified in full text. — [SWE-Effi](https://arxiv.org/html/2509.09853v2)
