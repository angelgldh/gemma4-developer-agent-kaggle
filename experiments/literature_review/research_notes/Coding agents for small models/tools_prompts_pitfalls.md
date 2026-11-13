# Coding agents for small models: tools, edit formats, prompts and pitfalls

Context for actionability: a declarative Google ADK YAML agent on 4-bit Gemma 4 (31B or E4B). The fixed tools are run_command, read_file, edit_file(old_string/new_string), write_file, submit_patch, get_status and graph tools. Skills (SKILL.md) and sub-agents are available. Each task has about 6 minutes and about 28 tool calls, and ADK compacts history at about 14k tokens. Lines tagged **[ACTIONABLE]** apply under those limits.

## Q1. Which edit formats and tool designs work best for small models, and why?

### Takeaway
Exact-match search/replace (str_replace / old_string-new_string) is the best-evidenced format. It beats udiff at every size tested from 1.5B to 32B, and it is what Anthropic, OpenHands and Agentless converged on. It works because the model never counts lines or writes hunk headers, and a failed match produces an explicit error it can retry. Several ACI details have measured effects in SWE-agent: guarding edits with a linter, viewing files in windows of about 100 lines rather than whole files, and returning concise summarised search results.

### Cited Findings
- Edit formats (Diff-XYZ, Qwen2.5-Coder, Table 5, Diff-Generation exact match), search-replace vs udiff: 1.5B 0.20 vs 0.00, 3B 0.14 vs 0.01, 7B 0.28 vs 0.06, 32B 0.68 vs 0.23. Apply EM at 32B: 0.92 vs 0.84. The paper says "search-replace is the most effective representation overall, especially for larger models" and "smaller open models benefit little from any formatting choice". The verbose udiff-l format collapses: 0.00 Diff-Gen F1 at 7B. — [Diff-XYZ, arXiv 2510.12487v2](https://arxiv.org/html/2510.12487v2)
- Format parse rate by size (Diff-XYZ, with format prompt): 0.70 (1.5B), 0.84 (3B), 0.70 (7B), 0.92 (14B), 0.99 (32B). Diff generation stays weak until 14B-32B. — [Diff-XYZ](https://arxiv.org/html/2510.12487v2)
- The earlier version of the same paper said modified udiff variants were best for smaller models, so findings for very small models are version-dependent. — [Diff-XYZ v1](https://arxiv.org/html/2510.12487v1)
- Aider uses the "whole" file format for lesser-known models because it is "the easiest format for an LLM to follow". In its GPT-3.5/GPT-4 benchmark, whole was the most reliable format. o1-mini struggled to conform to both whole and diff. — [Aider edit formats](https://aider.chat/docs/more/edit-formats.html); [Aider benchmarks](https://aider.chat/docs/benchmarks.html); [Aider o1 post](https://aider.chat/2024/09/12/o1.html)
- Anthropic (SWE-bench Verified, Claude 3.5 Sonnet 49%, Oct 2024):
  - The scaffold had only two tools: bash and `str_replace_editor` (view/create/str_replace/insert/undo_edit).
  - `str_replace` requires `old_str` to match exactly once, otherwise it returns an error. This was "the most reliable edit method" they tested.
  - Paths must be absolute, view uses `cat -n` line numbers with an optional view_range, and long outputs are truncated with a clipped marker.
  - The bash tool description says to use `sed -n` for line ranges and to avoid very large output.
  - Source: [Anthropic, Raising the bar on SWE-bench Verified](https://www.anthropic.com/engineering/swe-bench-sonnet)
- Anthropic "Building effective agents" (Dec 19 2024), Appendix 2:
  - Avoid formats that need line counting (diff hunk headers) or escaping (code inside JSON), and pick formats close to natural web text.
  - "Poka-yoke" the tools.
  - The team spent more time optimising tools than the overall prompt.
  - Relative-path errors disappeared once absolute paths were required.
  - Source: [Anthropic, Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- SWE-agent ablations (SWE-bench Lite, GPT-4 Turbo, baseline 18.0%):
  - Edit with linting 18.0, without linting 15.0, no edit command 10.3.
  - File viewer 100 lines 18.0, 30 lines 14.3, full file 12.7.
  - Search summarized 18.0, iterative 12.0, no search 15.7.
  - Source: [SWE-agent, arXiv 2405.15793 (NeurIPS 2024)](https://arxiv.org/html/2405.15793v3)
- SWE-agent edit failure stats:
  - 51.7% of trajectories had at least one failed edit.
  - An edit attempt eventually succeeds 90.5% of the time, but only 57.2% of the time after one failed edit.
  - "Cascading failed edits" caused 23.4% of unresolved instances.
  - Source: [SWE-agent](https://arxiv.org/html/2405.15793v3)
- The SWE-agent linter discards a syntactically invalid edit and returns the error snippet so the agent can retry. — [SWE-agent review summary](https://www.themoonlight.io/review/swe-agent-agent-computer-interfaces-enable-automated-software-engineering)
- A 2026 review notes that SWE-agent's ACI settings (100-line window, minimal search output) were tuned iteratively on a dev split, so the exact constants may not transfer. — [beancount.io review, May 2026](https://beancount.io/bean-labs/research-logs/2026/05/01/swe-agent-agent-computer-interfaces-automated-software-engineering)
- Agentless uses a search/replace diff format for repair "instead of generating entire code blocks". It scored 27.33% on SWE-bench Lite at $0.34 per issue (v1) and 32.00% at $0.70 (v2). — [Agentless, arXiv 2407.01489](https://arxiv.org/html/2407.01489v2); [OrcaLoca](https://arxiv.org/pdf/2502.00350)

### Inferences
- **[ACTIONABLE]** The given `edit_file(old_string,new_string)` is already the best-evidenced format. The prompt should make it robust:
  - Copy `old_string` verbatim from a fresh `read_file` of the same region, including indentation.
  - Keep `old_string` small but unique (3-10 lines).
  - On "not found" or "multiple matches", re-read the file before retrying rather than guessing.
  - The SWE-agent recovery numbers (90.5% overall, 57.2% after one failure) show that recovering after the first failure is the weak point.
- **[ACTIONABLE]** Add a lint step after editing, since the linter is worth +3 pp in SWE-agent. A skill or prompt rule can make "after every edit_file, run `python -m py_compile <file>`" (or `python -c "import module"`) mandatory. This costs one tool call per edit, so batch it into the reproduction run where possible.
- **[ACTIONABLE]** Reading the full file was worse than reading 100-line windows (12.7 vs 18.0). Tell the model to read ranges (read_file with line ranges, or `sed -n 'a,bp'` / `grep -n` via run_command) rather than whole large files. This also keeps observations small, which matters with 14k-token compaction.
- **[ACTIONABLE]** Summarised search beat iterative paging. Prefer `grep -rn --include=*.py pattern | head -30` or the graph tools over repeated paginated listing, and always cap output (`| head`, `| tail -50`).
- `write_file` (whole-file rewrite) is risky for large files: the model has to regenerate everything, and truncation or drift is likely. Restrict it to new small files such as /tmp reproduction scripts.

### Gaps
- No direct Aider leaderboard numbers for Gemma-family or 4-bit quantised models were checked. I found no study of how edit formats behave under QAT/w4a16 quantisation.
- No study isolates the linter benefit for small open models (SWE-agent's ablation used GPT-4 Turbo).

## Q2. Which prompt structures or skill files measurably help small models?

### Takeaway
There is measured evidence for three things: a short, explicit workflow (explore, then reproduce, then edit, then rerun, then check edge cases), validation-heavy behaviour, and not editing too early. Demonstrations help a little. Skill files are a progressive-disclosure mechanism with no published accuracy numbers. Long prompts are not clearly better.

### Cited Findings
- The Anthropic SWE-bench prompt is a short five-step workflow: explore the repo, write and run a reproduction script, edit the source, rerun to confirm, consider edge cases. It also asks for minimal non-test changes and says "your thinking should be thorough". Its guidance is to keep prompts short and give the model control. — [Anthropic SWE-bench post](https://www.anthropic.com/engineering/swe-bench-sonnet)
- Removing the demonstration (one-shot trajectory) from SWE-agent dropped the solve rate from 18.0 to 16.3 (-1.7 pp). Keeping only the last 5 observations beat full history (18.0 vs 15.0). — [SWE-agent](https://arxiv.org/html/2405.15793v3)
- Behaviour drivers across 9,374 trajectories (19 agents, 14 LLMs, SWE-bench Verified, Apr 2026):
  - The share of steps spent on validation correlates with resolution (rho=+0.50). Strong agents validate about 35-37% of steps, weak ones about 12-19%.
  - Delaying the first edit correlates with success (rho=+0.68). Claude-opus-4.5 first edits around step 9.4, while claude-3-opus edits at step 0 on every task.
  - "Opening patch intensity" correlates negatively with success (rho=-0.78).
  - The LLM matters more than the framework: swapping LLMs moves SWE-agent results by 51.5 pp.
  - Prompt length varied widely (SWE-agent 350 chars vs OpenHands 5,602) with only a 4 pp difference for claude-4-sonnet.
  - Source: [Mehtiyev & Assunção, arXiv 2604.02547](https://arxiv.org/html/2604.02547v1)
- Agents often find the right files even when they fail. Success depends more on making approximately correct code changes than on localisation. — [Majgaonkar et al., arXiv 2511.00197 (Oct 2025)](https://arxiv.org/html/2511.00197v1)
- Contrary evidence for weak models: Qwen-32B "fails at file discovery entirely" in TRAJEVAL (16,758 trajectories, 7 models), while GPT-5 mainly errs in edit targeting. — [TRAJEVAL, arXiv 2603.24631](https://arxiv.org/pdf/2603.24631)
- SWE-agent's main failure mode was "incorrect or overly specific implementation" at 52.0% of unresolved instances. — [SWE-agent](https://arxiv.org/html/2405.15793v3)
- Agent Skills (Anthropic, Oct 16 2025; open standard Dec 18 2025):
  - Skills use three-level progressive disclosure: name and description in the system prompt, the SKILL.md body loaded when relevant, linked files loaded when needed.
  - The `name` and `description` drive triggering.
  - The advice is to start from evaluation on representative tasks and fill the gaps you observe.
  - The article reports no measured accuracy effects.
  - Source: [Anthropic, Equipping agents with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)
- Tool descriptions should include example usage, edge cases and input format requirements, and be tested on many inputs. — [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)

### Inferences
- **[ACTIONABLE]** Write a short numbered workflow in the main instruction with explicit call budgets, for example:
  1. Locate the code (graph tools or grep): 6 calls or fewer.
  2. Reproduce with a /tmp script: 2-3 calls.
  3. Edit: 1-3 calls.
  4. Lint and rerun the reproduction plus relevant existing tests: 2-4 calls.
  5. Submit.
  
  The evidence (delayed first edit, high validation share) supports "do not edit before you have read the relevant code and ideally reproduced" and "spend about a third of calls validating".
- **[ACTIONABLE]** With only 28 calls, the 35% validation share of strong agents works out to about 8-10 calls. The step-9 first-edit of strong agents is roughly a third of the budget, so a rule like "first edit by call ~10, never before reading the target function" is a reasonable heuristic.
- **[ACTIONABLE]** One compact demonstration trajectory (in the prompt or a skill) is worth about +1.7 pp in SWE-agent. Keep it short because of the 14k compaction threshold, and keep it generic: no public-task specifics, to avoid overfitting.
- **[ACTIONABLE]** Use skills for long reference material that is only sometimes needed (pytest invocation recipes, "how to read a traceback", edit-failure recovery). Keep the root prompt short. Small models may not trigger skills reliably, so put must-follow rules in the root instruction, not in an optional skill.
- Since "overly specific implementation" is the top failure, add an instruction to fix the general root cause rather than special-casing the example in the issue, and to check edge cases mentioned in the issue.

### Gaps
- I found no controlled study of skill files or playbooks on small open models, and no measured effect of SKILL.md on SWE-bench.
- I found no direct ablation of "reproduce first" for 4B-32B models. The evidence is correlational, mostly from frontier models.
- Not covered: Gemma 4 technical report numbers on agentic or tool-use behaviour (not searched within budget).

## Q3. Which failure modes dominate small-model trajectories, and which mitigations help by how much?

### Takeaway
Small open models fail mainly through loops (repeating the same action), empty or no patch, tool and format errors, cascading failed edits, and long trajectories that exhaust the budget. The clearest measured mitigations are context management (observation masking, last-N observations) and fine-tuning. Loop detection is widely implemented, but I found no rigorous measurement of its effect.

### Cited Findings
- SWE-Gym (OpenHands, Qwen2.5-Coder zero-shot, SWE-bench Verified):
  - Stuck-in-loop rates (the same action 3 times in a row): 39.6% (7B), 32.1% (14B), 29.4% (32B).
  - Empty-patch rates: 45.8%, 44.9%, 9.5%. Resolve rates: 1.8%, 4.0%, 7.0%.
  - Fine-tuning on 491 trajectories cut loops to 21.0/21.3/23.8% and raised resolve rates to 10.6/16.4/20.6%.
  - Caps were 100 turns or the 32k context window. Successful trajectories averaged about 19 turns.
  - Source: [SWE-Gym, arXiv 2412.21139](https://arxiv.org/html/2412.21139v2)
- SWE-Bench Pro reports that weaker and smaller open models struggle with syntax, formatting and tool use. Qwen3 32B had the highest tool-error rate (42.0%). The analysis also names repeatedly reading the same files as a non-productive pattern. — [SWE-Bench Pro, arXiv 2509.16941](https://arxiv.org/pdf/2509.16941) (from a search snippet; the table was not verified directly)
- Failed runs are 14.0% to 111.9% longer than successful runs for the same agent. — [arXiv 2604.02547](https://arxiv.org/html/2604.02547v1)
- In SWE-agent, resolved runs took a median 12 steps vs 21 for unresolved runs. 93% of resolved runs were submitted before the budget ran out. — [SWE-agent](https://arxiv.org/html/2405.15793v3)
- A qualitative example: GPT-4 produced 28 syntax errors across its edits and never ran the tests. Patch-then-validation-error spirals also occur. — [arXiv 2604.02547](https://arxiv.org/html/2604.02547v1)
- Context management:
  - Simple observation masking (hiding older tool outputs) roughly halves cost compared with the raw agent and matches or slightly exceeds LLM summarization. Example: Qwen3-Coder 480B 53.8% raw vs 54.8% masked.
  - A hybrid of the two is 7-11% cheaper still.
  - Source: [The Complexity Trap, arXiv 2508.21433 (NeurIPS 2025 DL4C)](https://arxiv.org/abs/2508.21433)
  - In SWE-agent, last-5 observations beat full history by 3 pp. — [SWE-agent](https://arxiv.org/html/2405.15793v3)
- OpenHands' LLM summarizing condenser: per-turn cost settles at less than half the baseline, and cost grows linearly instead of quadratically. It solved more of a SWE-bench Verified subset (vendor-reported). — [OpenHands blog, Apr 2025](https://openhands.dev/blog/openhands-context-condensensation-for-more-efficient-ai-agents); [OpenHands condenser docs](https://docs.openhands.dev/sdk/guides/context-condenser)
- Loop detection:
  - The evalscope PR #1715 stalls a run after N identical consecutive tool calls. Its motivation: a model that starts repeating at step 3 wastes the other 247 steps. It is a proposal with no measured result.
  - SWE-Search (ICLR 2025) notes that base agents get stuck repeating actions and adds high-level control to detect it.
  - Sources: [evalscope PR #1715](https://github.com/modelscope/evalscope/pull/1715); [SWE-Search](https://proceedings.iclr.cc/paper_files/paper/2025/file/a1e6783e4d739196cad3336f12d402bf-Paper-Conference.pdf)
- 12.4% of compute goes to 55 tasks that no agent solves. — [arXiv 2604.02547](https://arxiv.org/html/2604.02547v1)

### Inferences
- **[ACTIONABLE]** Empty patches are a large failure mass for small models (about 45% at 7-14B zero-shot), and the score only counts submitted patches. Instruct the model to always submit its best attempt before the budget ends, for example "by call ~24, if you have any plausible edit, verify quickly and call submit_patch". get_status can be used to check remaining budget if it exposes it.
- **[ACTIONABLE]** Loop mitigation through prompt rules, since tools cannot be added:
  - Never issue the same command twice in a row.
  - If an edit fails twice, re-read the region and then try a different, smaller old_string.
  - If the same test failure appears three times, step back and re-localise.
  
  An ADK sub-agent split (for example a localiser sub-agent that returns a file:line summary) could also reduce context bloat, though each sub-agent hop costs model calls.
- **[ACTIONABLE]** With compaction at 14k tokens, every verbose observation risks forcing a summary that drops exact code. Cap command outputs in the prompt rules (`| head -50`, `pytest -x -q --tb=short`, `2>&1 | tail -40`). This is in effect observation masking at the source, which the Complexity Trap result says is as good as summarization at half the cost. Also re-read the code right before editing, because compaction may have dropped the exact text needed for old_string.
- **[ACTIONABLE]** A 28-call budget is tight compared with the median 12 steps for resolved SWE-agent runs and about 19 turns for SWE-Gym successes, so exploration must be compressed. Graph and embedding tools that jump straight to candidate functions are the main lever, given the weak file discovery of Qwen-32B-class models in TRAJEVAL.
- Small-model tool-format errors (42% tool-error rate for Qwen3 32B) suggest preferring simple single-string arguments, few required fields and one tool call per turn. E4B will likely be worse than 31B here.

### Gaps
- I found no rigorous quantitative evaluation of loop-detection or call-budget interventions, and no measured malformed-tool-call rates for Gemma models.
- The full SWE-Bench Pro failure table was not readable (PDF), so the 42.0% figure comes from a search snippet.
- I found no data on ADK's own compaction quality, or on how summarisation-based compaction affects small models in particular.

## Q4. Do thinking or reasoning modes help small models in agent loops, and at what token budgets?

### Takeaway
The evidence leans against heavy reasoning in agent loops. Overthinking (long internal reasoning instead of acting) correlates with lower resolution, reasoning models overthink more, and reliable native function calling is strongly associated with better results. Brief, bounded reasoning before each action is the defensible middle ground. No source gives a validated optimal thinking budget for 4B-32B models.

### Cited Findings
- "The Danger of Overthinking" (Cuadron et al., Feb 2025, SWE-bench Verified, about 3,908-4,018 trajectories):
  - Higher overthinking scores predict lower resolution: reasoning models beta=-7.89 (R2=0.89), non-reasoning models beta=-15.94 (R2=0.84).
  - Reasoning models score 3.51 vs 2.23 for non-reasoning models (about 1.6x by the table; the text says "nearly three times").
  - The paper names three patterns: analysis paralysis, rogue actions, premature disengagement.
  - The models studied span 1.5B-671B, but size breakdowns are given only for 7B/14B/32B (R1-Distill-Qwen 6.70 vs Qwen2.5 5.00 overthinking).
  - Source: [arXiv 2502.08235](https://arxiv.org/html/2502.08235)
- In the same paper:
  - o1 with native function calling reached 47.7% resolution (overthinking 1.05), vs 29.1% (2.43) without.
  - o1 low effort reached 21.0% at $400 vs high effort 29.1% at $1,400.
  - Choosing, among two low-effort samples, the one with the lowest overthinking reached 27.3% at 43% lower cost.
  - The paper has internal numeric inconsistencies (the "35% higher" text vs about 14% in its table).
  - Source: [arXiv 2502.08235](https://arxiv.org/html/2502.08235)
- For small instruct code models, CoT can hurt: chain-of-thought improved a Qwen 1.5B base model but significantly degraded the 1.5B instruct model ("Think Less, Code Better", ACL 2026 SRW). — [ACL Anthology 2026.acl-srw.13](https://aclanthology.org/2026.acl-srw.13.pdf)
- Anthropic recommends giving the model enough tokens to "think" before it writes, and its SWE-bench prompt encouraged long thinking for Claude. This is frontier-model guidance. — [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents); [SWE-bench Sonnet post](https://www.anthropic.com/engineering/swe-bench-sonnet)

### Inferences
- **[ACTIONABLE]** Under about 6 minutes per task, unbounded thinking on a 4-bit 31B model will eat wall-clock time and calls. Prefer a "brief plan (2-4 sentences), then one tool call" structure per turn, with longer reasoning only at two points: after localisation (form a hypothesis about the root cause) and before submitting (review the diff against the issue).
- Whether to enable Gemma 4's native thinking mode should be tested empirically on a dev set with wall-clock tracked. The literature only suggests that heavy reasoning raises overthinking and premature-disengagement risk and that cheaper low-effort runs keep most of the accuracy.

### Gaps
- I found no published measurement of Gemma 4 (or Gemma 3) thinking-mode effects in SWE-bench-style loops, and no thinking-token budget sweeps for 4B-32B agentic models. A Zenodo report on Qwen3 thinking and SWE-bench was found but has unclear authorship and methodology, so it is excluded.
