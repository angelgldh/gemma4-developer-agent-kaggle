# "Moving Failures Around" companion repo (lspecian/gemma4-moving-failures): technical inventory

Repo read as data from a local clone on 2026-11-20 (nothing in it was run). Base URL for the sources below: `R = https://github.com/lspecian/gemma4-moving-failures/blob/main/`. The links point at files in that repo.

## 1. Repo layout: the submitted bundle vs the tooling, and dates

### Takeaway
`agent/` is the paper's agent (agent-v24). It is a single-agent ADK bundle: `agent.yaml`, `eval_config.yaml`, `configs/sampling.yaml`, `prompts/system.md` and one skill, `skills/repo-tools/`, with 21 stdlib Python scripts of about 12k lines. Everything else is evaluation and training tooling that never ships. The public history is a 7-commit export: first commit 2026-11-05, last commit 2026-11-09 (paper files only). The internal `agent-vN` tags the docs mention are not in the export.

### Cited Findings
- README: "`agent/` | The paper's agent (agent-v24): a declarative Google ADK agent with one skill of stdlib scripts (`agent/skills/repo-tools/scripts`): `locate.py`, `show.py`, `search.py`, `edit.py`, `run.py`, `check_patch.py`, and `flow.py`, the flow engine that writes the footer under every result" — [README.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/README.md)
- Bundle files: `agent/agent.yaml`, `agent/eval_config.yaml`, `agent/configs/sampling.yaml`, `agent/prompts/system.md`, `agent/skills/repo-tools/SKILL.md`, and `agent/skills/repo-tools/scripts/*.py`. The scripts are argfix, callers, check_patch, create, edit (2462 lines), flow (2569 lines), guards, history, hypothesis, kb (948), locate (656), names (761), outline, repro/reproduce_bug/reproduce_issue (13-line aliases), run (573), search (490), show (970), status and tests_for: 11,983 lines in total. The bundle has no sub_agents, adapters or LoRA files — [agent/](https://github.com/lspecian/gemma4-moving-failures/tree/main/agent)
- Tooling lives outside the bundle:
  - `scripts/`: about 60 files. They include `slow_proxy.py` (the pacing proxy), `task_env.py` (per-task envs), `swegemma_local.py`, `run_ab.sh`, `run_chunked.sh`, `replay_server.py` / `replay_tools.py` (replay and handoff), `summarize.py`, `trace.py`, `verify_gold.py`, `check_submission.py`, `fit_ctx.py` / `fit_ctx_sawtooth.py` (the context-size fit), `locate_bench.py`, `toolbench.py`, `lora_train.py`, `rft*_build.py`, `ds_sft_build.py`, and `vast_*` / `nebius_session.sh` (GPU rental).
  - `tests/`: 40 unit-test files for the scripts.
  - `outcomes/`: one CSV per run plus `runs.tsv`.
  - `experiments/`: `eval113.txt`, `unseen100.txt`, `unseen100_ids.txt`.
  - `results/_analysis/`: the paper analysis scripts.
  - `paper/`: `draft.md`, `outline.md`, `writeup_body.md`, figures.
  - `docs/`: `architecture.md`, `lora.md`.
  — [README.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/README.md)
- Not included: competition data and raw traces ("Results' raw traces are not included because they embed the tasks' problem statements"). Also not included: the later leaderboard agents (v30+), which are "the community's public 'Budget-Fit' stock-tools agent with small configuration changes: thinking budget 4,096 → 1,024 or 512 tokens and 28 → 36 or 44 tool calls … That agent is not ours and is not redistributed here." — [README.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/README.md)
- License is MIT according to the README. The write-up itself is CC BY 4.0 — [README.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/README.md)
- Git log, latest first:
  - `40cc8d4 2026-11-09 paper: card image for thumbnail crop`
  - `8f8f072 2026-11-09 paper: Kaggle writeup body`
  - `751c851 2026-11-08 paper: draft 7`
  - `78aa54b 2026-11-07 paper: leaderboard results through 11-07`
  - The last commit touching `agent/` is dated 2026-11-05.
  — local clone of [the repo](https://github.com/lspecian/gemma4-moving-failures)

### Inferences
- The shipped bundle is the v24 the paper evaluates, not the authors' best leaderboard bundle. Their best public LB (0.24) came from a modified public stock-tools "Budget-Fit" agent, which is not in this repo.
- `docs/architecture.md` is partly stale. It describes 4.0 min / 40 calls / 180 s, a 1536-token output cap and a 256-token thinking budget (the v20b era). The actual v24 config files say 8 min / 28 calls / 240 s, 8192 output tokens and 4096 thinking tokens. Trust the config files.

### Gaps
- The internal experiment log (`experiments/LOG.md`, `research/notes/*`, `SPEND.md`) is referenced throughout the code comments, but none of it is in the export.

## 2. Agent structure: agents, tools, instructions, sampling, budgets

### Takeaway
There is one `LlmAgent` with no sub-agents. Its only built-in tools are `get_status` and `submit_patch`. Everything else goes through `run_skill_script` on the `repo-tools` skill: no raw shell, `read_file` or `edit_file`. Sampling is temperature 0.2, top_p 0.95, thinking on with a hard 4096-token budget and 8192 max output tokens. Budgets are 8 min, 28 tool calls, 80 turns and a 240 s test timeout. The bundle does not use `include_contents`, `output_key` or `{state}` beyond `{problem_description}`.

### Cited Findings
- `agent.yaml` (verbatim):
  ```yaml
  name: swe_agent_v24
  description: Single issue-fixing agent with a narrow interface - bounded helper scripts only, no raw shell or file reader.
  model: gemma-4-31b-it-qat-w4a16-ct
  instruction: !include prompts/system.md
  skills:
    - skills/repo-tools
  tools:
    - get_status
    - submit_patch
  generate_content_config: !include configs/sampling.yaml
  ```
  — [agent/agent.yaml](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/agent.yaml)
- `eval_config.yaml`: `timeout_seconds: 240`, `max_tool_calls: 28`, `max_time_minutes: 8`, `max_turns: 80`. The file's comment says "Read by Kaggle's scorer only (local `swegemma eval` uses CLI flags)" and "timeout_seconds is also the timeout for the hidden tests in verification". — [agent/eval_config.yaml](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/eval_config.yaml)
- `sampling.yaml` sets `temperature: 0.2`, `top_p: 0.95`, `max_output_tokens: 8192`, `thinking_config: {include_thoughts: true, thinking_budget: 4096}`. Its comments:
  - "Thinking ON: with thinking off the model loops on the same command and never edits (L001: 0/3 edits, up to 53 identical calls)"
  - "Hard thinking budget: vLLM ends the thinking after 512 tokens (thinking_token_budget, forwarded by adk_submission >= 0.2.12 …). P016: stuck edit turns 17/105 -> 1/105"
  - "v22: 4096, max_output 8192 (the public 0.18 bundle; forum 746250: full thinking solves 47-51/129 vs 35 with thoughts hidden; 256 was chosen at the wrong 12 tok/s emulation)"
  - "prompt + max output must fit 32,768, so flow.CTX_LIMIT_TOKENS = 24,576"
  — [agent/configs/sampling.yaml](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/configs/sampling.yaml)
- Key passages of the system prompt (about 80 lines, issue placed at the end as `{problem_description}`), verbatim:
  - "You have about 8 minutes and at most 28 calls; each call takes 10-40 seconds: aim for 6-8 calls."
  - "Your first call is always\n    locate.py  query=<the issue title verbatim + every identifier, path and error message in the statement>"
  - "The scripts remember what you did. Each result ends with a NEXT: line giving the recommended next call with its values filled in: follow it unless you have a concrete reason not to."
  - "Usual path: locate.py, one or two reads, then edit.py by line numbers as soon as you know the change, even if you are not fully sure; then run.py, check_patch.py, submit_patch. Edits are cheap to redo, and an imperfect change in the right place beats no change: the working tree is graded even without submit_patch."
  - "A line starting with MEMO: means earlier results may be gone from your context: trust its files, lines and state."
  - "Names, values and messages in the statement are what the hidden tests use: match them character for character."
  - "Before every call, write one short sentence: what the last result told you and what this call is for."
  - "Once you have read the code that needs to change, the next call is edit.py … Do not keep reading to be sure: edit, then check."
  - "Reproduce the issue's own example through the public entry point it uses, with native types … not by calling the helper you suspect."
  - "Before your first edit, read one existing test of the code you will change (tests_for.py, then show.py) and mirror how it checks this kind of behaviour: exception types, message wording, output format."
  - "When the issue does not say exactly how something should look … copy how the nearest similar feature in the same module does it."
  - "Change only what the issue asks for … Reuse the repo's own helpers, warning classes and patterns"
  - "Results are JSON-encoded: every backslash of a file is shown doubled."
  - "Never repeat a call. A check runs at most twice."
  - "Submit once the main behaviour is fixed and checked; skip changelogs, docs and pre-commit."
  — [agent/prompts/system.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/prompts/system.md)
- The prompt also teaches the `run_skill_script` call shape: "Every script call is run_skill_script with exactly three parameters: skill_name: always repo-tools, file_path: the script, args: an object … every value is a plain string". It adds a recovery rule for "Argument 'skill_name' is required" / "Skill '...' not found": "Never send a rejected call unchanged." — [agent/prompts/system.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/prompts/system.md)
- The SKILL.md body is very short; call formats live in the system prompt: "edit.py with start and no end replaces that one line … run.py: tests 90 s, snippets 15 s … check_patch.py clean=yes reverts stray files and test edits." The 15 s snippet timeout in SKILL.md conflicts with `run.py`'s `SNIPPET_TIMEOUT = 60` ("v23: 60 s with the 8-minute budget"). — [SKILL.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/SKILL.md), [run.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/run.py)
- Why the interface is narrow: "Early versions with the stock tools … looped. For example, with thinking off, v7 sent the same command 29 and 53 times. Edits also failed often (up to 70% 'old_string not found', because tool results arrive JSON-escaped)." Staff confirmed custom tools are allowed "as 'scripts in a skill' (forum thread 743573)". — [docs/architecture.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/docs/architecture.md)
- Scripts not listed in the prompt are still callable: "`callers.py`, `outline.py`, `tests_for.py`, `history.py`, `status.py` | Extra lookups, still callable but no longer listed in the prompt (fewer choices helped)" (tests_for.py is listed in v24's prompt). `repro.py` / `reproduce_*.py` are "Aliases for script names the model invents". — [docs/architecture.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/docs/architecture.md)
- Compaction in the scorer, as the authors describe it: "Context: 32,768 tokens; at 14,336 tokens ADK replaces all but the last 5 events with a model-written summary of their text (tool calls and results are dropped)." The bundle does not configure compaction; they treat it as a scorer setting. — [paper/draft.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/paper/draft.md), [docs/architecture.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/docs/architecture.md)

### Inferences
- This is a monolithic agent: all control lives in sandbox-side scripts plus their persistent sqlite state. Nothing uses ADK's multi-agent or state features (`output_key`, `include_contents`). A sub-agent "scouts" variant (v38) was tried on the stock-tools agent and lost; see section 4.

### Gaps
- The repo does not show which ADK compaction parameters the scorer uses, beyond the authors' "14,336" and "last 5 events".

## 3. Context management: what is injected or retrieved, and how

### Takeaway
Context control is done entirely by the skill scripts:
- Every result is bounded in size (show ≤ 3,500 chars, run ≤ 25 tail lines, search ≤ 10 hits, locate 4 files × 3 functions plus a ≤ 25-line preview).
- Reads are enriched so they answer the next question in the same call (a `names:` line with definitions, tests hint, enclosing function per search hit).
- Docstrings and long signatures are folded.
- Every result gets a ≤ 3-line footer (BUDGET + NEXT calls with arguments pre-filled).
- A fitted token estimator (`5240 + 0.2953·chars + 336·calls`) predicts the prompt size without seeing it. It drives a "compact" output mode from about 14k tokens, a MEMO line (≤ 250 chars) that re-states the task state after the presumed ADK compaction, and refusals of reads near the context limit.

### Cited Findings
**Persistent state (two sqlite stores)**
- Task memory lives at `<workspace>/.git/repo_tools/state.sqlite`, "inside `.git` so it never shows up in the patch". The code explains why it is per task: "A shared /tmp let the working memory of one task leak into the next under the subprocess sandbox (L4 probe: call 52/~20 at a task's first call, every read refused as 'context nearly full')." Tables: actions, viewed, candidates, hypotheses, edits, checks, meta. — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- The code KB (`kb.py`) is one sqlite file built lazily on first use, with these tables: `files`, `symbols(qualname, kind, start, end, signature, doc, parent)`, `refs` (names loaded in each symbol), `assigns` (incl. `self.X` stores), `imports`, `tests(test_symbol, test_path, target_name)`, FTS5 `fts`/`fts_files`, `commits`, `commit_files`, `cochange(a,b,n)` and `fts_commits(subject)`. It is keyed by repo root plus `git rev-parse HEAD` and re-indexed incrementally. Caps: `MAX_BYTES = 400_000` per file, `MAX_PY_FILES = 6000`, `MAX_COMMITS = 2000`. — [kb.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/kb.py)

**locate.py (mandatory first call)**
- Ranking: "BM25 over identifiers, plus its best function's BM25, a BM25 of the query over the file's own path …, and boosts for files that define identifiers named in the issue, mentioned paths …, traceback frames, error/quoted text found in string literals, and files changed by past commits whose subject resembles the issue. Tests, docs, examples and vendored code are down-weighted". Weights: `FN_WEIGHT = 0.5`, `PATH_WEIGHT = 0.5`, `MENTION_WEIGHT = 2.0`, `DEFINES_WEIGHT = 0.6`, `AUX_FACTOR = 0.3`, `HISTORY_WEIGHT = 0.5`, `TITLE_WEIGHT = 0.8`, `LOW_CONF_RATIO = 1.2`. — [locate.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/locate.py)
- Output, the "lean" form:
  - the ranked list (`K_DEFAULT = 4` files × `FNS_PER_FILE = 3` functions with line ranges, or up to 5 functions the issue names);
  - one meta line: `low confidence: the top files score close`, `past commit "<subject>" touched <file>`, or `tests: run.py  test=<file>`;
  - then, "only when confident", a preview of the best function (`PREVIEW_LINES = 25`) with docstrings and long signatures folded.

  Line formats: `f'{score:.2f} {path}  [{why}]'`, `'      {qualname}  L{start}-{end}'`, `'--- best match: {rel} {qn} L{start}-{end} (named in the issue)'`. — [locate.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/locate.py)
- Example output (a synthetic test fixture, in an older format):
  ```
  1.50 pay/invoice.py  [defines total]
        Invoice.total  L8-11
        Invoice.__init__  L5-6
  0.80 pay/http.py
        send  L5-6
  --- best match: pay/invoice.py Invoice.total L8-11
      8      def total(self, tax=0.1):
  ```
  — [tests/test_flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/tests/test_flow.py)
- Measured accuracy (locate_bench, v18d → v19): "gold file first on 299 SWE-bench-train tasks 48.5% -> 53.8%, on the 112 local tasks 54.5% -> 58.0% (queries built from the statement) and 66.1% -> 68.8% (the model's queries)". Preview precision went from 42% to 51%. The preview gate rationale: "always printed … a gold function in 38%; with the v18 gate printed in ~49% and right in ~58% (named: 77%)". — [locate.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/locate.py)

**show.py (bounded reads with definitions attached)**
- Limits:
  - `MAX_LINES = 150` (a symbol printed whole); `RANGE_LINES = 100`;
  - `LONG_FN = 60`: longer functions print a head plus an `FN_WINDOW = 40` window "around the lines that match the issue's terms (the locate query), then `rest: show.py ...`";
  - `LONG_CLASS = 100`: longer classes print their method list (up to 40) plus the first 20 lines;
  - `CAP = 3500` characters ("the harness cuts results at 5,000; flow appends the footer"); `EXPLICIT_CAP = 4200` for an explicit range.

  Docstrings longer than `DOC_KEEP = 8` lines are folded to `... (docstring lines a-b)`. Signatures longer than `SIG_MAX = 8` are folded. — [show.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/show.py)
- The names line: "Under the code at most NAMES_MAX [3] names on one `names:` line: names the shown lines use that are defined elsewhere and relate to the task (issue identifiers, words of the task, self.attr), never one printed earlier in the task". Rationale in names.py: "before a read the model's thinking asks targeted questions: 'where is is_interactive set?', 'does APIRouter have a mount method?' … These helpers answer them inside the read that is already happening". `symbol=Class.attr` resolves to its assignment or a base-class member, or prints "Class has no attr" with the members. — [show.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/show.py), [names.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/names.py)
- Intent repair: a symbol without a target is looked up in the repository; a target alone gives its outline; a non-existent target whose file name is unique is resolved. Each repair prints one NOTE line. — [show.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/show.py)

**search.py**
- `MAX_HITS = 10` ("v18: was 15 (search output ~1,100 characters typical)"), `HIT_CHARS = 110`, ≤ 3 hits get `CONTEXT = 2` lines each. Each hit names its enclosing function. When nothing matches an identifier it lists `SIMILAR = 3` close definitions. Locale/translated docs are skipped. — [search.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/search.py)

**run.py (test and output trimming)**
- "Prints the exit status and the last 25 lines of output; on a timeout also where the code was (file:line function: source) … Tests run with --tb=short; pytest's separator lines, progress dots and warnings summary are dropped, and runs of library frames (site-packages, the standard library) are collapsed to one line". Further behaviour from the same docstring:
  - "a snippet whose output equals an earlier snippet's says 'same output as call N'";
  - a snippet that prints nothing shows the `repr()` of its last expression;
  - snippets run from a temp file outside /workspace;
  - a faulthandler wrapper dumps stacks at the timeout.

  `TIMEOUT = 90`, `SNIPPET_TIMEOUT = 60`, `TAIL = 25`. — [run.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/run.py)

**Footer (BUDGET, NEXT and MEMO), from flow.py**
- Rule 8: "at most 3 lines … with pre-filled calls in the quote-free notation … Never JSON and never arrays: copied JSON quotes and array args break Kaggle's vLLM Gemma 4 tool parser (hang, or file_path/skill_name swallowed into args)." `FOOTER_LINES = 3`, `LINE_CHARS = 480`. — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- Example footer: `BUDGET: call 11 of 40 | 1m56s of 3m40s used | edit now` / `NEXT: edit your best candidate now: edit.py  target=fastapi/dependencies/models.py  start=105  end=118  new=<...>` / `NEXT: or by text: edit.py  target=...  old=<exact current lines>  new=<new lines>` (from the 40-call era). — [docs/architecture.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/docs/architecture.md)
- Context estimator, rule 10. Code comment: "Least squares over the 5570 model calls of E041 + E042 …: prompt_tokens ~ 5200 + 0.2953 * chars + 336 * calls … Residual sd 1109, p95 +1948. Right after a compaction the prompt is ~3380 + the same two terms over the last 3 calls". Constants:
  - `CTX_BASE_TOKENS = 5240`, `CTX_TOKENS_PER_CHAR = 0.2953`, `CTX_TOKENS_PER_CALL = 336`, `CTX_MARGIN_TOKENS = 2000`;
  - `COMPACT_AT = 14336`, `CTX_POST_BASE_TOKENS = 3420`, `CTX_KEEP_CALLS = 3`, `CTX_VISIBLE_CALLS = 2`;
  - `CTX_LIMIT_TOKENS = 24576`, `CTX_WARN_TOKENS = 20500`, `CTX_STOP_TOKENS = 22500`;
  - `COMPACT_FROM_TOKENS = 14000` ("show.py/search.py print compact output"), `FOOTER_COMPACT_FROM_TOKENS = 15000`, `COMPACT_NEXT_LINES = 2`, `COMPACT_LINE_CHARS = 260`.

  Comment on the overflow risk: "A context overflow (CTX_LIMIT_TOKENS) is graded with an EMPTY patch (8 runs of E036/E037 lost their edits)." — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- Compact mode in show/search (`COMPACT = {1: (30, 15, 12, 20, 12, 2), 2: (24, 10, 6, 12, 8, 1)}` in show.py) narrows windows and names and prints "compact: context is large; ask for a narrower range if needed". The code also notes: "footers were 20% of all tool output". — [show.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/show.py), [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- MEMO, rule 13: when a compaction is presumed, "results of calls before n - CTX_VISIBLE_CALLS + 1 are presumed gone … MEMO: a line of <= MEMO_CHARS [250] characters built from sqlite with current line numbers (the code to change, or the edited ranges from git diff; the last repro/test verdict; patch READY or not)". It is printed above the footer of the first result after compaction, and also once per cycle when the estimate reaches `MEMO_AT_TOKENS = 12500`. Rule 2 (repeat replay) then lets an identical call run again if its result is gone, and such "recovery" calls do not count toward the exploration budget. check_patch reprints the full diff (≤ 30 lines) if the last edit's output was compacted away. Examples from the tests:
  - `MEMO: no edit yet. Code to change: pay/text.py Text.append L6-11 (read at call 2); …`
  - `MEMO: edited pay/text.py L9 at call 3; repro (call 4) exit 0; …`
  - `MEMO: edited pay/text.py L9 at call 2; not run since the edit; patch not checked`

  — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py), [tests/test_v18c_flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/tests/test_v18c_flow.py)
- Backslash note, rule 11: results are JSON-encoded, so when a result contains backslashes a `BACKSLASH_NOTE` is printed, at most 2 times per task. — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)

**Edit and patch hygiene (keeps failed edits from wasting context)**
- edit.py matching cascade: "exact text, then with literal escapes (\n \t \" \') decoded (up to two layers), then line by line ignoring indentation differences (NEW is re-indented), then line-number prefixes copied from show.py removed, then a near-identical block".
- Refusals and undos: syntax errors and test edits are refused; an edit is undone "when the module no longer imports"; edits that delete a still-used def are refused.
- Up to 4 hunks per call.
- On failure it prints `CLOSEST: FILE START END` (similarity ≥ 0.6).

— [edit.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/edit.py), [guards.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/guards.py)
- check_patch.py "flags … test files and runner config (the grader resets them), scratch files (repro*, scratch*, tmp*, debug*, *.log, new test files, new .py files at the root)", compiles and imports changed modules, warns on `while True:` loops without an exit, "Ends with READY or a list of problems". From v21 it reports "NOT VERIFIED until a relevant check ran after the last edit". — [check_patch.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/check_patch.py), [docs/architecture.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/docs/architecture.md)
- argfix.py repairs malformed arguments ("a JSON list packed into one string, the whole command in one string, a flag glued to its value, placeholders copied from a usage line, /workspace/ prefixes"). It prints one NOTE line, or exits 2 with a corrected example call. — [argfix.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/argfix.py)

### Inferences
- The central design idea is "the model is good at local decisions … and bad at global ones (when to stop reading, when to submit, remembering what it saw). The scripts carry the global part" ([docs/architecture.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/docs/architecture.md)). The paper's F5 finding qualifies this: the model follows "read" suggestions 70% of the time but "edit" pushes only 0–9%, so the pre-filled NEXT calls help mainly with what to read.
- The estimator constants (5240 base, 0.2953 tokens/char) were fitted on their prompt and their tools' output. Another bundle would need to refit them, for example from its own traces' `prompt_tokens`.

### Gaps
- No real (non-synthetic) script outputs are in the repo. Raw traces are excluded, so the examples above come from test fixtures and docs.

## 4. Evaluation tooling and logged results

### Takeaway
They emulate the scorer locally: a pacing proxy at 35 tok/s decode and 1,400 tok/s uncached prefill, per-task Python environments (115/129 gold patches pass, against 52 in the shared environment), and the scorer's compaction and template. They report per-task pass/wrong/empty. On eval113, v24 scores 45–47/113 (about 40–42%), with a median of about 280–305 s and about 21 tool calls per task. On 99 unseen repositories v24 scores 34/99 in both runs, tied with the public Budget-Fit stock-tools agent. Most interventions move tasks between "wrong" and "empty" without changing solves.

### Cited Findings
- `runs.tsv` rows for v22–v27:
  - E069 and E070 (v22): 46/113 each.
  - E072 (v23b): 49/113.
  - E073 (v24): 47/113.
  - E075 (v24, Nebius): 45/113.
  - E076 and E081 (v24, unseen): 34/99 each.
  - E067 (public Budget-Fit bundle, LB 0.18/0.17/0.15/0.12): 40/113.
  - E080 (the same bundle, unseen): 34/99.
  - E086 (v27): 46/113. E087 (v27, unseen): 35/99.

  Strong-model rows:
  - E082 (DeepSeek V4 Pro driving v24, paced): 49.
  - E083 (V4.1 Flash, paced): 50.
  - E084 (Flash, 30 min / 100 calls): 67.
  - E085 (Flash, stock bundle, 30 min / 100 calls): 75.

  — [outcomes/runs.tsv](https://github.com/lspecian/gemma4-moving-failures/blob/main/outcomes/runs.tsv)
- Per-task statistics computed from the outcome CSVs (columns `repeat, instance_id, outcome, patch_size, duration_s, tool_calls, llm_calls, error`):

  | Run | Pass / wrong / empty | Median / mean duration (s) | Median tool calls | Median patch (chars) |
  |---|---|---|---|---|
  | E073 (v24) | 47 / 42 / 24 | 282 / 297 | 21 | 671 |
  | E075 (v24) | 45 / 50 / 18 | 306 / 313 | 21 | — |
  | E081 (v24, unseen) | 34 / 49 / 16 | 337 / 334 | — | — |
  | E067 (public Budget-Fit) | 40 / 68 / 5 | 280 / 296 | 26 | 1178 |
  | E111 (v38 scouts) | 13 / 7 / 18 of 38 | — | 40 | — |
  | E110 (v37 stock) | 15 / 19 / 4 of 38 | — | — | — |

  E076 has a median of 600 s, which matches the "loaded host" pitfall. — computed from [outcomes/*.csv](https://github.com/lspecian/gemma4-moving-failures/tree/main/outcomes)
- Paper F1 table (harness changes conserve solves):
  - E064 → E065, time-only budget plus verify gate: 43 → 43 passes, wrong 55 → 41, empty 15 → 29.
  - E065 → E066, early "edit now": 43 → 42.
  - E069/70 → E073, grounded review plus read a test first: 46 → 47, wrong 52 → 42, empty 15 → 24.
  - E110 → E111, two parallel search sub-agents first: 15 → 13, wrong 19 → 7, empty 4 → 18.

  — [paper/draft.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/paper/draft.md)
- Wrong-patch taxonomy, F6: "of 134 wrong patches … 49% miss a name, message or behaviour the hidden tests expect but the issue does not state; wrong logic 19%, wrong location 14%, incomplete 11%, tooling 1.5%". Fix size: "no gold patch longer than 80 lines was solved in any run (0/9; ≤ 10 lines 19/38 in E081)". — [paper/draft.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/paper/draft.md)
- Delivered tests (v27, not the shipped v24): v27 printed the repository's own tests at no call cost and "showed a file the hidden tests modify in 64% of findable tasks, yet scored 46 vs 45 and 35 vs 34". — [paper/draft.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/paper/draft.md)
- Evaluation pitfalls the authors report:
  - The 12 tok/s emulation was wrong (the measured speed is 35 tok/s).
  - vLLM's prefix cache served 90% of prompt tokens.
  - A loaded host inflated tool time (about 130 s per task against 13–25 s normally).

  — [paper/draft.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/paper/draft.md)
- Leaderboard history in the docs: v5 0.05, v7 0.00, v14 0.10, v16 0.06, v18d 0.10, then "system error (probably the 12 h limit)" for v18d+rft2 and v19b. — [docs/architecture.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/docs/architecture.md)
- Tools: `slow_proxy.py` ("paces responses to a target decode speed (35 tok/s) and uncached prefill speed (1,400 tok/s), charging only the prompt tokens the server reports as uncached"), `task_env.py`, and `replay_server.py` (replay or handoff with `--strip-reasoning`). `results/_analysis/reads/compaction.py` detects compaction from a drop of more than 20% in prompt tokens per trace. — [README.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/README.md), [compaction.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/results/_analysis/reads/compaction.py)

### Inferences
- The shared-environment fact matters for any local eval. Gold patches pass on only 52/129 tasks without per-task envs, so a local harness without them under-counts heavily. That is their claim; worth comparing with our own gold-patch calibration.
- Their scripted v24 does not clearly beat the public stock-tools Budget-Fit bundle: 46 vs 40 on eval113 (p = 0.24) and a 34:34 tie on unseen repositories. The bundle produces fewer empty patches but more wrong ones.

### Gaps
- No Kaggle-side score is logged for v24 itself. The leaderboard numbers in the paper are for "four submissions of our agent and a stock-tools variant", at 0.12–0.13.

## 5. Time management, nudges, early exits

### Takeaway
The harness gives the model no clock on `run_skill_script` results, so `flow.py` is the clock. Progress is `max(elapsed/460 s, calls/24)`. From 0.5 with no edit, every footer says "edit your best candidate now" with a pre-filled line-range edit. From 0.8 it says check_patch then submit. Soft exploration caps and hard refusals (repeats, the snippet gate, the check cap, context-full) bound loops, and never two refusals in a row.

### Cited Findings
- "The harness never shows budget warnings on run_skill_script results, so the flow engine is the agent's only clock. Progress = max(elapsed / TIME_BUDGET_S, calls / TARGET_CALLS)". Constants: `TARGET_CALLS = 24` ("v22: 24 of the 28-call cap: edit now at call 12, finish at ~19, as the public 0.18 bundle's prompt: edit by call 12, no exploring after 20"), `TIME_BUDGET_S = 460` ("8 = 480 s … minus ~20 s the harness clock runs before the first script call"), `BUDGET_EDIT_FRAC = 0.5`, `BUDGET_FINISH_FRAC = 0.8`, `BUDGET_SHOW_FROM_CALL = 3`. Budget line format: `BUDGET: call {n} of ~24 | {m}m{ss}s of 7m40s used | edit your best candidate now`. — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- Exploration caps:
  - `N_EXPLORE_FIRST = 3` look-around calls after locate before the first edit; `N_EXPLORE = 4` after an edit. Past these the call still runs, but the first NEXT becomes the pre-filled edit of the best region.
  - `MAX_LOCATES = 2`.
  - `MAX_RUNS_BEFORE_EDIT = 2`.
  - `NOREPRO_NUDGE = 2` non-reproducing snippets, then "sweep the invariant over many inputs in ONE snippet, or edit the most suspicious line now".
  - `MAX_SNIPPETS_BEFORE_EDIT = 5`: snippets are then refused until an edit. The rationale: "v16 refused once per task; the model then sent 12-20 snippets and never edited".

  — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- Refusals:
  - Identical repeats replay the stored output ("already done at call N"), `REPLAY_LINES = 25`.
  - `MAX_CHECKS_PER_EDIT = 2` (soft) and `MAX_CHECKS_HARD = 3` (refused).
  - `MAX_FAILED_EDITS = 2`, then the exact line-number edit.
  - "3b. Never refuse twice in a row … So refusal streaks cannot happen" (except for the context-stop guard).

  — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- After an edit (rule 12): the footer suggests re-running the pre-edit repro, then the existing tests that mention the edited function (a scan of at most 0.5 s and 1500 files, combined into a `k=` expression of up to 4 names), then check_patch and submit_patch. This applies only when ≥ 45 s are left (`POST_EDIT_TEST_LEFT_S = 45`). — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- Early "edit" suggestion (rule 8): "after a confident locate that printed its best function in full …, and after a show.py of a region in one of locate's top files, the first NEXT is the line-range edit of that region". When locate printed no code, the first NEXT is a show.py read, "never an edit of code the model has not seen". — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- Why timing matters: "When it fires matters a lot: too early gives premature, wrong submits; too late gives empty patches (E064–E066)". — [docs/architecture.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/docs/architecture.md)
- A phase hook supports multi-agent variants: an optional sibling `phase.py` with `before()` and `footer()` can steer the flow. It is absent in v24. — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- Hypothesis mode (rule 7) is disabled: `HYPOTHESIS_MODE = False`. The comment says "E053-E056 (300 runs): thin -> hypothesis mode in 42% of runs …", with the remainder truncated in the grep. — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)

### Inferences
- Per the paper, the edit nudges mostly shift failures between "empty" and "wrong" rather than adding solves. Their value is protecting against overruns and empty patches, not raising the ceiling.

### Gaps
- None material.

## 6. Portability to another declarative ADK bundle

### Takeaway
Almost all of this is portable, because it is skill scripts plus prompt text, which a skills-based ADK bundle already supports. The scripts are stdlib-only and keep their state in `/workspace/.git`. The non-portable parts are their calibration (token-estimator constants, the 14,336-token compaction threshold, timing constants tied to 8 min / 28 calls) and anything outside the bundle (pacing proxy, per-task envs, LoRA, the replay harness).

### Cited Findings
- The scripts are stdlib-only and import each other from their own directory ("Scripts import this module from their own directory … and must disable bytecode first, or __pycache__ lands in agent/"). — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- The footer only works if every call goes through the scripts: "Every call must go through the hook, or budgets and repeat detection undercount." — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- Tool-parser constraint: footers use the quote-free `script  key=value` notation, "Never JSON and never arrays", because of the Kaggle vLLM Gemma 4 tool parser. — [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- The scorer-side dependencies they rely on are thinking_budget forwarding ("adk_submission >= 0.2.12") and the 14,336 compaction threshold, configurable locally via `REPO_TOOLS_COMPACT_AT`. — [sampling.yaml](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/configs/sampling.yaml), [flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)
- A stronger model does better with stock tools than with these scripts ("do not help a strong model search (75 vs 67, p = 0.06)"). — [paper/draft.md](https://github.com/lspecian/gemma4-moving-failures/blob/main/paper/draft.md)

### Inferences
Directly portable:
1. **locate.py plus kb.py** as a first-call localizer: BM25 over identifiers, paths, string literals, traceback frames and git history; a lean ranked list; a confident-only preview.
2. **show.py's bounded reads**: docstring and signature folding, a long-function window around the issue terms, a `names:` line resolving up to 3 related definitions, a 3,500-char cap.
3. **run.py's output trimming**: last 25 lines, `--tb=short`, pytest noise dropped, library frames collapsed, "same output as call N" dedup, stack dump on timeout.
4. **A persistent task memory in `.git/`** that powers repeat replay and a post-compaction MEMO line. This directly addresses ADK compaction dropping tool results.
5. **A budget footer** that is the model's only clock. It is relevant to our 6 min / 40 calls; recompute `TARGET_CALLS` and `TIME_BUDGET_S`.
6. **Prompt passages**: the hidden tests use the statement's names character for character; read one existing test first and mirror its style; copy the nearest similar feature when unspecified; reproduce through the public entry point.

   These address our "misread specs" failure mode: their 49% "unstated requirement" share is the same phenomenon.
7. **edit.py's escape and indentation tolerant matching** and **check_patch.py's scratch and test-file hygiene**.

Needs care:
- The token estimator must be refit on our own traces.
- The MEMO timing assumes their compaction model (last 5 events kept).
- The 0.5 / 0.8 budget fractions were tuned for their budget.
- The authors' own evidence says these mechanisms mostly move failures between empty and wrong. Expect fewer empty patches and less over-exploration, not necessarily more solves.

Not portable (outside the bundle): `slow_proxy.py`, `task_env.py`, replay and handoff, vast.ai scripts, LoRA training (adapters are allowed in the bundle, but their adapters did not help: F2).

### Gaps
- Effort: the scripts are about 12k lines with many internal cross-dependencies (flow ↔ locate/show/edit via facts). Taking single scripts (e.g. run.py trimming) without flow.py requires stripping the `flow.main` hook; this was not attempted, so the effort is unknown.
