# Competition notes: Gemma 4 Developer Agent Competition

Condensed from the Kaggle Overview, Data and Rules pages (copied Nov 6, 2026). If anything here conflicts with the Kaggle pages or `data/HARNESS_README.md`, the originals win.

## Goal
Post-train / configure an open Gemma 4 model into an autonomous coding agent that navigates a repository and drafts fixes for real software issues, running on consumer-class hardware (offline). There is also a separate paper track.

## Submission format
`submission.zip` with `agent.yaml` at the root:

```
submission.zip
├── agent.yaml                  # REQUIRED
├── eval_config.yaml            # optional per-task budgets
├── configs/sampling.yaml       # optional, loaded via !include
├── prompts/system.md          # optional, loaded via !include
├── sub_agents/*.yaml           # optional sub-agents / AgentTool configs
├── adapters/<name>/            # optional PEFT LoRA (adapter_config.json + adapter_model.safetensors)
└── skills/<name>/SKILL.md      # optional ADK skills (scripts/, resources/)
```

- Config language: Google ADK Agent Config, declarative YAML only (no Python entrypoints; `!include` for prompts; no path traversal or symlinks).
- Agent classes: LlmAgent (default), SequentialAgent, ParallelAgent, LoopAgent.
- One base model for the whole submission (every agent and sub-agent). Allowed: gemma-4-31b-it-qat-w4a16-ct, gemma-4-12b-it-qat-w4a16-ct, gemma-4-e4b-it-qat-w4a16-ct, gemma-4-e2b-it-qat-w4a16-ct. Different adapters per agent are allowed.
- Size: under 3 GiB unpacked, including adapters. Allowed extensions: yaml, yml, md, txt, py (skill scripts), json, safetensors. Pickle weights (.bin, .pt, .pth) are rejected.
- Generation limits: max_output_tokens and thinking_budget up to 32,768 (context window is 32,768 total).

## Scoring
- SWE-bench style PASS/FAIL per issue: the agent's patch is applied to the repo and the issue's validation tests are run. Score = percentage of tasks resolved.
- 12 hours total for all tasks, including sandbox setup, excluding patch validation. Per-task limits can be set in `eval_config.yaml`.
- Patches that touch test files or runner config (conftest.py, pytest.ini, pyproject.toml, tox.ini, setup.cfg, etc.) have those hunks stripped.

## Tools the agent can use (harness-provided only)
run_command, submit_patch (free, ends the session when the turn finishes), get_status (free), read_file, edit_file, write_file, get_code_neighbors, search_similar_code, get_code_subgraph. Custom subagents can be exposed as AgentTools. Skills run via run_skill_script / load_skill_resource.

## Dataset (22.42 GB, 524 files)
- `tasks.jsonl`: 129 public dev tasks (fastapi, rich, requests, httpx). Fields: instance_id, repo, base_commit, problem_statement, hints_text, patch (reference fix), test_patch, created_at.
- `snapshots/`: git repo snapshots at base_commit, one per task.
- `graphs/`: NetworkX call/dependency graphs (JSON). `embeddings/`: 256-dim node embeddings (npz).
- `wheels/`: offline Python wheels. `docker/`: sandbox Dockerfiles and shims. `sandbox/setup.py`: container init.
- `sample_submission/`: baseline ADK submission. `HARNESS_README.md`: full harness guide.
- The hidden test set has about 120 tasks, split between the public and private leaderboards, curated from private repositories.

## Compute
- Kaggle L4x4 machines (4 x 24 GB, 96 GB total). Quota burns at 2x the rate of T4x2/P100. Only for notebooks attached to this competition. Internet must be disabled.
- Scoring runs vLLM with tensor parallel 4, max_model_len 32768, one sandbox container at a time with 4 GiB RAM / 2 vCPUs and no network.

## Timeline (11:59 PM UTC)
- Sep 23, 2026: start
- Nov 12: optional paper deadline
- Nov 25: entry deadline and team merger deadline
- Dec 2: final submission deadline

## Prizes
- Main track: $37k / $18k / $10k.
- Paper track: $35k.
- Small-model bonus: $10k for the highest-ranking submission using Gemma E2B or E4B (must be one of the two selected final submissions).

## Rules that matter day to day
- 1 submission per day; up to 2 final submissions; max team size 5; one Kaggle account per person.
- No private sharing of competition code or data outside the team. Public sharing is allowed but must be on Kaggle (forum or competition notebooks). Shared code is deemed licensed under an OSI-approved, commercial-use-friendly license.
- Competition data may be used for any purpose, but must not be redistributed to anyone who has not accepted the rules.
- External data and tools are allowed if reasonably accessible and low cost to all participants.
- Winners must license the winning submission and source under an OSI-approved license (Apache 2.0 expected), deliver training and inference code, and document how to reproduce it.

## Harness gotchas (details in data/HARNESS_README.md)
- Do not edit `/workspace/pytest.ini` or `/workspace/conftest.py`; they are committed into the baseline.
- Untracked scratch files inside `/workspace` get included in the patch. Use `/tmp` for repro scripts.
- Keep edit_file / write_file payloads small, to avoid output truncation cutting off tool calls.
- Delegating code search to a read-only sub-agent (AgentTool) keeps the main context small.
- Call `submit_patch()` as the final action.

## Open questions to confirm on the Kaggle site
- Exact upload/submit flow for `submission.zip` (Submit tab vs notebook vs CLI).
- Current GPU quota and whether the L4x4 machines have enough weekly hours for my plans.
- Whether LoRA training is realistic within quota for the model size I choose.

## tasks.jsonl fields (added Nov 9, 2026)
- Agent sees: `repo`, `problem_statement`, `hints_text` (empty for all 129 public tasks; the `{hints}` state key only exists when non-empty, so do not reference it in instructions).
- Harness uses: `instance_id` (links to `snapshots/<instance_id>.tgz`), `base_commit` (selects snapshot and `graphs/<repo>_<commit>.json`, `embeddings/<repo>_<commit>.npz`).
- Answer key, never shown to the agent: `patch` (reference fix; agent's patch need not match; removed in hidden set), `test_patch` (validation tests; private in hidden set).
- `created_at`: metadata; older tasks (rich 2023–24) may be in Gemma's training data.

## Scoring flow per task (HARNESS_README §8)
1. Snapshot unpacked into `/workspace`; agent runs; patch = `git add -N . && git diff` (new files included).
2. In a fresh container: protected test/config hunks stripped, agent patch applied (4 fallback passes; fail to apply = unresolved).
3. Files in `test_patch` and any protected files reset to baseline, `test_patch` applied, pytest runs on the target tests.
4. Resolved iff exit code 0, passed > 0, no failures/errors, every required test (FAIL_TO_PASS / PASS_TO_PASS / test fns from test_patch) passed without skip.
5. If the agent never calls `submit_patch()`, the harness still captures the working-tree diff and scores it.

## What the model sees at the start (HARNESS_README §5.2)
1. System instruction = our `prompts/system.md` (we control).
2. Tool declarations for every tool in `agent.yaml` (we choose; each costs context).
3. Harness-built first user message (we do not control): repo + problem statement, hints if any, budget, env rules (300 s command timeout, 5k-char output cap, read_file 150 lines / 10k chars, offline), standard instructions 0–5, graph-tool help, workspace tree (≤200 entries, depth 3, tests/docs pruned).
- Sample setup ≈ 970 tokens system + ≈ 1.8k first message; the rest of the 32k context is shared by all tool calls, outputs and thoughts.
- A prompt-rebuild cell (system prompt + tools + first message for any TASK_ID, reading the snapshot tarball the way the harness does) was written on Nov 9; if it is not in notebooks/01_eda.ipynb, regenerate it from the §5.2 templates.

## EDA findings (notebooks/01_eda.ipynb, Nov 9, 2026)
- Repos: fastapi 67, rich 48, requests 13, httpx 1. Hidden set = other private repos, so avoid repo-specific prompt rules.
- Problem statements: median ~420 chars (rich ~140); mostly PR titles/descriptions with template noise; some link GitHub issues the offline agent cannot open; some contain the fix verbatim (e.g. requests_7433), some are nearly unguessable (e.g. rich_3942 checks exact style values).
- Fixes: median 1 file / 12 lines; 58 tasks are 1 file ≤10 lines; 27 "hard" (>3 files or >60 lines, up to ~12k lines); 49/278 changed files are new files.
- Tests: 22 tasks only modify existing tests (finding and running the related existing test file is a good verification step).
- Graphs: present for all tasks, only `calls` edges, 740–4.4k nodes; 20–77% of nodes are tests/docs. Cover 91–100% of existing modules touched by fixes; misses are constant-only modules (`rich/default_styles.py`) and `docs_src`. `search_similar_code` resolves a symbol name (multi-word = lexical fallback); all graph tools count toward the tool-call budget.
- Budget math: 12 h / ~120 tasks ≈ 6 min per task.
- Sample submission adapters are dummies (r=4, layer 0, 217 KB, 31B-shaped); sample eval_config (1 min, 10 calls) is a smoke-test setting, not realistic.
- Debug set (8 tasks, stratified by repo and difficulty, seed 0): requests_7505 requests_7433 fastapi_13207 fastapi_14186 rich_3905 httpx_3672 fastapi_14297 rich_3675.
- Per-task features saved to `data/derived/task_features.csv` (gitignored).

## Running end to end
- The harness packages (`swegemma`, `adk-submission`) are not on PyPI; they come from the Kaggle dataset `metric/gemma-4-developer-agent-wheelhouse`. No Docker or NVIDIA GPU on the Mac, so full runs happen on Kaggle.
- Starting point: official notebook `ryanholbrook/getting-started-gemma-4-developer-agent` (env setup, vLLM server, Phase 1 + 2 eval, validate + zip). Machine: NvidiaL4, internet off.

## Task provenance (checked Nov 10, 2026)
- Every public task = one merged GitHub PR. `problem_statement` = PR title + body written by the fixer (not the issue reporter); `patch` = PR code diff; `test_patch` = PR test diff (written by the same author); `instance_id` number = PR number; original issue only linked (offline, unreachable).
- Heuristic split: 77/129 statements have PR markers ("This PR", "Fixes #", repo PR templates, "I/we added"); 1 looks issue-like; 52 are bare titles (often repeated). All fastapi titles use gitmoji (🐛/✨/🔊…).
- Differs from original SWE-bench (issue text). Makes some tasks near-giveaways (requests_7433, rich_3905) and others unguessable (title only). Odd ones exist (requests_6757 is CI/test-focused; fastapi_15280 `@app.vibe()` looks like an April Fools PR).
- Prompt implication: tell the model to treat the statement as a spec of an existing change, skip template noise and links, trust named files/functions/flags. Hidden set probably same pipeline but unconfirmed; stay robust to issue-style statements.

## First user message, section by section (what we can influence)
1. Header with repo: no control. 2. Problem statement verbatim: no control except how system prompt says to read it. 3. Hints: only if non-empty (never in public set).
4. Task budget: from OUR eval_config.yaml (model sees the numbers and paces itself). 5. Env rules: fixed, except command timeout = eval_config `timeout_seconds` (sample sets 60; the Nov 9 rebuild cell wrongly hardcoded 300).
6. Instructions 0–5: fixed; tool-specific lines dropped for undeclared tools. 7. Code intelligence help: only if graph tools declared. 8. Workspace layout: no control; noisy; tests/docs collapsed; ≤200 entries so big repos truncate.

## Community findings (public Kaggle notebooks, read Nov 10, 2026; claims by others, verify before relying)
Sources: zhukovoleksiy/gemma-4-walkthrough-findings-submission, verracodeguacas/gemma-4-agent-budget-fit-single-agent, dmitriigluzdov "Measure Before You Tune", forum thread 746250 (129-task study).
- Graph tools: no measured benefit (single agent with/without analyzer and graph tools ~equal); "discouraged" in the Budget-Fit recipe. Only `calls` edges; **async functions missing entirely** (most of fastapi's request path); `edge_type` exact-match lowercase; embeddings dominated by one direction (we confirmed: random-pair cosine median 0.94).
- **Danger (older harness)**: `search_similar_code` returned full node source uncapped (100k+ chars for e.g. `FastAPI`), overflowing context and losing the patch. In swegemma 0.2.11 (our wheelhouse, checked in `swegemma/tools/graph.py` on Nov 16, 2026) every graph tool caps its output at `max_stdout_chars` (5,000).
- Thinking on is the biggest single effect: 23/129 resolved with thinking off vs 48-51 with thinking on (budgets 2k/4k/6k similar; temp 0.4 and 1.0 best). Only `thinking_budget: 0` disables thinking (since wheelhouse 29); a default 4096 budget is merged in.
- Budgets: tasks run sequentially; 12 h overrun = submission error. Per-task caps 5-9 min measure flat. Public recipe: ~7-8 min, 28 tool calls, edit by call ~12 (no edit by call 12 -> 87% fail), submit by ~20.
- `timeout_seconds` is ALSO the scoring pytest timeout (Phase 2) -> keep >= ~240 s or slow test files (requests ~100 s) fail correct patches.
- `max_output_tokens` 8192 recommended: vLLM rejects prompt + max_output > 32,768, and that error kills the task.
- `run_command` keeps the FIRST 5,000 chars (pytest verdict is at the end): redirect to a file, then `tail`.
- Context compaction drops old tool outputs, keeps model text; re-state `{problem_description}` at end of instruction; have the agent write short notes.
- File tools reject paths outside /workspace: create /tmp scratch files via `run_command`, not write_file. No `rg`/`tree` in sandbox; use `git grep`.
- Sample adapters: every lora_B is zero (no-ops). Unmodified starter kit errored on submit; with fixes + 5 min it scored 0.00.
- Patches in tasks.jsonl lack the final newline; add one before `git apply`.
- Leaderboard noise: public LB is ~58-60 tasks; byte-identical submissions scored 0.12/0.10/0.06. One score is not a comparison. Best public notebook scores seen: ~0.18-0.24 (31B).

## Snapshots (checked rich_3905 and httpx_3672, Nov 10, 2026)
- Size is mostly `.git` (rich: 78 of 98 MB, 4,340 commits, ~550 files). fastapi bigger due to docs/translations. httpx snapshot is tiny (74 files, 4 commits, v1 rewrite).
- Full git history is available to the agent: `git log -S`, `git log -p`, `git blame`, `git grep` are useful (rich_3905: an older commit added the same `if not self.disable` guard to `start()`).
- No leakage found in the two checked: HEAD predates the PR, fix not in any commit, clean working tree.
- The task's `base_commit` SHA does NOT exist in the snapshot (history re-exported with different SHAs); harness uses its own baseline commit, so never `git checkout/diff <base_commit>`.
- Repo sizes vary a lot; prompt should not assume layout; exclude docs in big-repo searches (`git grep ... -- ':!docs'`) to stay within 5k-char output.

## Reading the forum (Nov 11, 2026)
- CLI can read discussions: `kaggle competitions topics list gemma-4-developer-agent -s top -p N --format csv` and `kaggle competitions topics show gemma-4-developer-agent <topic_id> --format json --page-size 200` (opening post content comes back empty; replies are complete).
- Thread 742882 (harness for local eval): the public notebook/subprocess sandbox fails many GOLD patches: missing test deps (`dirty_equals`, `inline_snapshot`, `typing-inspection`, `pytest-httpbin`), and the repo's own released package in site-packages can shadow /workspace (requests tests run the installed `requests`, not the patched code; some pass even unpatched); httpx_3672 fails collection (installed httpx lacks `Stream`). Host: private scorer uses a Docker sandbox with the same base image but different deps (tasks come from other repos); metric validates gold at 100%.
- => Our v1 debug-run exit codes 1/2 on requests_*, fastapi_14297, fastapi_13207, httpx_3672 are consistent with this environment problem, not (only) the agent.
- Thread 751487: Zbigniew Kirchner's "scorer-like sandbox" makes 127/129 gold patches pass locally (plain notebook: 52). Notebook `zbigniewkirchner/gemma-4-agent-run-your-agent-locally` (Apache 2.0) + datasets `zbigniewkirchner/gemma-4-agent-local-eval-wheels` and `.../gemma-4-agent-local-eval-pythons` (unmodified PyPI wheels; python-build-standalone 20261013). Unknown whether the real scorer uses Docker or subprocess.
- Other threads worth reading: 750573 OOD-45 (45 post-release held-out tasks), 744354 thinking drops thoughts between tool calls (vLLM ignores reasoning_content), 750974 31B vs 12B vs E4B comparison, 747923 robust-edit skill, 745774 baseline repeats commands, 745855 / 746944 unsolvable tasks, 751339 "Notebook Threw Exception" on submit, 744807 submission errors after wheelhouse update.

## OOD-45 on Kaggle (dataset README, read Nov 13, 2026)

- `rodrigospalma/ood45-bugfix-split` ships `tools/ood45_harness.py` (MIT) and a public notebook "Evaluate your agent on
  OOD-45". The add-on: per-repo wheel dirs, wheels for the notebook's Python (`x86_64-cp312`; `x86_64-cp313` matches
  the Docker image), and task-dependency installs in the subprocess sandbox (the harness installs none there).
  Pinned to swegemma 0.2.7 / 0.2.11.
- `urllib3_5279` needs Python 3.13 (test server `quart-trio`): skip on Kaggle.
- The subprocess sandbox does not confine shell commands: an agent can read the dataset, gold patch included. Audit.
- Report OOD-45 with and without the 14 `env_overlay` tasks, with and without the 9 `interface_hint`/`spec_added`
  tasks, and as a macro average per repo (great-tables holds 12 of 45). Cite the author's paper-track writeup.

## Local eval on the Mac (feasibility spike, Nov 11, 2026)
- Hardware: MacBook Air M4, 16 GB, macOS 15.5. 31B does not fit; E4B/E2B do.
- Model server: Ollama 0.40.16 (brew), model `gemma4:e4b-it-qat` (6.1 GB, QAT build). Start with
  `OLLAMA_CONTEXT_LENGTH=32768 OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_NUM_PARALLEL=1 ollama serve`
  (default context is far below 32k and would silently truncate the agent).
- Tool calls parse correctly through Ollama's OpenAI endpoint (`tool_calls` with JSON args; thinking in `reasoning`); prompt caching works.
- Speed: ~400 tok/s prefill cold, ~21 tok/s generation; a 13k-token prompt ~33 s cold. Agent turn ~10-15 s (no long thinking).
- Harness: 5 pure-Python wheels from the wheelhouse (swegemma 0.2.11, adk_submission 0.2.13, adk_eval_core 0.1.0, google_adk 1.36.1, google_genai 2.11.0) + litellm from PyPI, in `data/local_eval/venv` (Python 3.12 via uv). No vLLM/CUDA needed.
- Runner: `src/local_eval/run_local.py` (mirrors official notebook EvalConfig; Ollama via models.yaml; saves bundle copy, run_info, summary.csv, full TaskResult per task incl. `test_output`, patches, traces).
- First run: rich_3905 with v1 bundle retargeted to E4B: 16 calls, 4.4 min, CORRECT patch; graded fail only because the sandbox venv had no pytest.
- Why: SubprocessManager creates the per-task venv from the HOST interpreter with `system_site_packages=True` (inherits the harness env), and `install_test_dependencies` returns immediately for subprocess sandboxes. The real (Docker) sandbox = python:3.13-slim + `pytest pytest-timeout==2.1.0 typer pdm-backend setuptools wheel poetry-core hatchling flit-core editables` + shims imp.py/telnetlib.py + `data/sandbox/setup.py --fast-path <repo>` (deps from pyproject/requirements, editable install, pytest.ini/conftest). That is the gap to close for a scorer-like local sandbox.

- Full plan and status of the offline eval harness: `experiments/local_eval_harness.md`.

## Skills at runtime (google-adk 1.36 / swegemma 0.2.11, read Nov 16, 2026)
- `skills: [skills/<name>]` in an agent YAML. ADK requires frontmatter `name` = folder name, lowercase kebab-case,
  <= 64 chars; `description` 1-1024 chars. The model sees only name + description (`<available_skills>`) and calls
  `load_skill` / `load_skill_resource` / `run_skill_script` (added automatically).
- `run_skill_script(skill_name, file_path, args=[...])` accepts `scripts/x.py` or `x.py`. Python scripts run via
  `python3` in the task sandbox through the normal command path, but ADK's wrapper first `chdir`s into a temp dir
  holding the skill files: scripts must locate the repo themselves (`$PWD` still points at the workspace).
  The executor checks the budget before running; the wrapper writes `.adk_exec_<id>.py` into the workspace for the
  duration of the call (removed afterwards).
- `.sh` scripts are supported by ADK but `.sh` is not an allowed bundle file type: Python only.

## Public 0.22 configs and two harness facts (Repair Lab notebook, read Nov 16, 2026)
- `denpugovkin/gemma-4-repair-lab-compare-before-you-submit` (Apache 2.0) is a CPU packaging/audit notebook, not an
  evaluator. Its incumbent (exp021, public 0.22) is the unchanged "Patchsmith" runtime (hanifnoerrofiq, Kaggle V7),
  from the Budget-Aware V2 lineage (flexonafft, also badged 0.22). Settings: **temperature 0.2**, top_p 0.95,
  thinking 4096, `max_time_minutes: 8`, `max_tool_calls: 28` (40 in the unscored exp025), `timeout_seconds: 60`,
  6 basic tools (graph tools removed on purpose), no skills, one ~4.9k-char prompt: 80-120-line reads, batched
  `git grep -e` anchors, reserve of 4 calls + 75 s for finishing, after 4 minutes only corrections/verification,
  compile after the last edit, fall back to direct Python assertions if pytest is disabled, diff vs `_swegemma_baseline`.
- Their log: two small changes to the 0.22 config each scored 0.12; another public notebook reports different scores
  for identical files. Consistent with our noise estimate.
- Harness (swegemma 0.2.11 source): the patch is `git add -N . && git diff --binary _swegemma_baseline` (tag set after
  container setup; falls back to HEAD), so untracked files are included. `disable_test_runners_in_sandbox` masks pytest
  in the agent's container when `enable_sandbox_testing` is false (default true; the scorer's value is unknown): the
  shim prints "pytest is disabled in this environment ..." and exits 1. Grading (container B) always has pytest.

## 12 h budget: calibration from our own submissions (Nov 17, 2026)
- v3: ~252 s/task on our Kaggle 31B dev24 bench (8.4 h projected for 120 tasks): finished, scored 0.13.
- v4: ~321 s/task (10.7 h projected): **timed out** (submission completed with no score).
- => real scoring time is ~1.12x-1.43x our bench projection (more tasks and/or slower per-task setup on the scorer).
  Submit only configs that project <= ~8.4 h on the bench (mean <= ~250 s/task) until a tighter bound is known.

