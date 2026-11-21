# Where to Edit? Auditing and Repairing Code Graphs for Small Local Coding Agents (Kaggle write-up, M. Idris bin Yacoob, Oct 17 2026)

Source note: the only source is the user's paste of the Kaggle write-up page, `data/write_ups/raw/writeup3.md` (cited below as [Paste]). Canonical URL: https://www.kaggle.com/w/119938 (DOI 10.34740/kaggle/w/119938, CC BY 4.0). The page lists three "Project Links": the public notebooks "Gold-patch census of the public tasks" and "Where to Edit? Reproduce every number", and the public dataset "LocBench-129 Issue Localization Labels". The paste has no URLs for them. A WebFetch of the write-up URL returned no links (the page is rendered with JavaScript), and a web search found no indexed page for "LocBench-129". So no code, dataset card or notebook was read; everything below comes from the paper text. Four figures were placeholders in the paste ("UPLOAD IMAGE HERE"), so no figure content is available. Name clash: "LocBench-129" is not the same as Loc-Bench from LocAgent (arXiv 2503.09089), which the web search returned.

[Paste]: https://www.kaggle.com/w/119938

## 1. Audit of the provided code graphs: what is wrong, with counts

### Takeaway
The harness graphs have only one edge type (`calls`) and contain no async definitions. Their similarity search matches node names only. As a result, 12% of the definitions changed by reference fixes cannot be reached through them, including all 56 async targets. Retrieval over the graphs is weak (file@5 0.48, fn@5 0.29), and graph propagation (PPR) does not help.

### Cited Findings
- Scope: all 127 distinct graphs (one per base commit) were compared with the definitions the reference patches change. — [Paste]
- One edge type: "Every one of the 460,018 edges is of type calls." There are no import, containment, inheritance or module nodes, "although the harness documentation lists DEFINED_IN and IMPORTS as edge types." — [Paste]
- No async definitions: no `async def` function or method appears as a node, and the embedding archives use the same node set. This was first reported on the competition forum; the author quantifies the effect. — [Paste]
- Counts: of 526 labeled targets, 56 are async and none is reachable. 20 of 129 tasks change at least one async definition. 462 targets (88%) exist as graph nodes. For 6 tasks no changed definition is reachable. — [Paste]
- Name-only similarity search: offline, `search_similar_code` resolves the query against node names and returns that node's embedding neighbours, "so an agent must already know a symbol name to use it." — [Paste]
- Retrieval with the graph nodes as candidates: BM25 over node names and code gets file@5 = 0.48 and fn@5 = 0.29. Personalized PageRank over the `calls` edges, seeded by BM25, gets 0.46 / 0.27, so it does not help. — [Paste]
- Harness context: nine tools (shell, file read/edit/write, status, patch submission, and three graph tools). vLLM context is 32,768 tokens. The sandbox has 2 vCPUs, 4 GiB RAM and no network. — [Paste]

### Inferences
- This independently explains our finding that the provided graph and search tools did not help. The cause is structural (missing nodes and edge types, name-keyed search), not just the way we prompted. It supports removing them.
- Async code is common in FastAPI and HTTPX. Hidden private repos may have a different async share, but any repo with async code will have the same blind spot.

### Gaps
- No examples of specific unreachable definitions are given beyond the counts. Figure 1 (the audit bar chart) was not in the paste.
- No embedding-based baseline over a complete index is reported. "Embeddings" appear only through the name-keyed `search_similar_code`, and no dense-retrieval row is in Table 1.

## 2. LocBench-129: design, metrics, baselines, numbers

### Takeaway
LocBench-129 labels the files and innermost enclosing definitions touched by each public task's reference fix (526 targets, 121 tasks with definition-level targets). It scores "any gold in top-k" at file and function level. A complete in-sandbox index plus a library-code prior raises file@5 from 0.48 to 0.82 and fn@5 from 0.29 to 0.55. No learned components or LLM are involved.

### Cited Findings
- Construction: the reference patch is parsed into old-file line numbers (removed lines, plus the anchor line of each pure insertion). Each changed non-test file is fetched at `base_commit`. Each touched line is mapped to its innermost enclosing definition with Python's `ast`. Targets are identified by dotted qualified names (e.g. `requests.models.RequestEncodingMixin._encode_files`). Test files are excluded, and files created by the patch are recorded separately. — [Paste]
- Data: 129 public tasks from FastAPI (67), Rich (48), Requests (13) and HTTPX (1). PRs date from July 2023 to June 2026, and 91 reference fixes touch a single file. — [Paste]
- Statistics: 121 tasks have at least one definition-level target. 8 change only module-level code or create new files. The 526 targets are 446 functions/methods (56 async) and 80 classes. Most tasks change one or two definitions; a few features change more than ten. — [Paste]
- Metrics: "fn@k is the fraction of tasks where any gold definition appears in the top k ranked definitions; file@k, where any gold file appears among the first k distinct files." This is hit@k ("any gold"), not recall of all gold targets. — [Paste]
- Label quality: a manual audit of 20 random tasks found no labeling errors. An automatic cross-check against git hunk headers agrees on 73% of headers, and "every disagreement we inspected was a header error". Scores are lower bounds because other valid fixes may edit different locations. — [Paste]
- Table 1 (121 tasks; fn@1 / fn@5 / fn@10 / file@1 / file@5 / file@10) — [Paste]:

  | Method | fn@1 | fn@5 | fn@10 | file@1 | file@5 | file@10 |
  |---|---|---|---|---|---|---|
  | Provided graph, BM25 | 0.12 | 0.29 | 0.33 | 0.21 | 0.48 | 0.59 |
  | Provided graph, BM25 + PPR | 0.08 | 0.27 | 0.34 | 0.21 | 0.46 | 0.61 |
  | codegraph index, lexical | 0.27 | 0.50 | 0.55 | 0.50 | 0.70 | 0.82 |
  | + library prior | 0.30 | 0.54 | 0.60 | 0.54 | 0.82 | 0.91 |
  | + file mentions (final) | 0.30 | 0.55 | 0.61 | 0.54 | 0.82 | 0.91 |
  | final + symbol-mention boosts | 0.27 | 0.53 | 0.61 | 0.48 | 0.79 | 0.90 |
  | final + graph propagation | 0.30 | 0.50 | 0.65 | 0.55 | 0.81 | 0.89 |

- Coverage matters most: a complete index (with async code and body identifiers) raises file@5 from 0.48 to 0.70 with the same lexical ranker. — [Paste]
- Library prior: preferring the importable package over scripts, examples and benchmarks adds 12 points of file@5. Without it, "maintenance scripts and example apps match the vocabulary of pull-request descriptions." — [Paste]
- Graph edges do not help ranking: one-hop propagation raises fn@10 (0.61 to 0.65) but lowers fn@5 (0.55 to 0.50). Over the provided calls-only graph it hurts slightly at every cutoff. — [Paste]
- Symbol-mention boosts hurt: "issues often name the API a user calls, not the internal function that must change." — [Paste]
- Failure cases: near-empty issues ("preserve newlines"), features spread over a large class (FastAPI's 4,000-line `APIRouter`), and fixes in helpers far from the issue's wording. — [Paste]
- Test-file selection: 90 tasks have hidden tests that modify an existing test file, out of about 235 test files per snapshot. Name matching (`models.py` to `test_models.py`) ranks the right test file first in 58% of tasks and in the top 5 in 81%. Walking codegraph's test-to-source edges gives 51% and 73%. Static calls miss FastAPI's request dispatch (`client.get` to router to endpoint). — [Paste]
- Significance (paired bootstrap, 10,000 resamples, gain over provided-graph BM25): file@5 +0.34 [95% CI +0.25, +0.43]; fn@5 +0.26 [+0.17, +0.34]; file@1 +0.32 [+0.23, +0.41]; fn@1 +0.17 [+0.08, +0.26]. — [Paste]
- Sensitivity: file@5 stays at 0.79 to 0.82 for graph weights 0 to 1.0, library-prior strengths 0.1 to 0.6 and documentation priors 0.25 to 1.0. Removing the prior gives 0.76. — [Paste]
- Leave-one-repository-out (grid over graph weight, prior strength, symbol-mention and file-mention boosts, tuned on two repos and tested on the third): FastAPI file@5 0.83, fn@5 0.52 (fixed config 0.53); Rich (0.76, 0.51); Requests (1.00, 0.73). The tuning switched symbol-mention boosts and graph propagation off in every fold. — [Paste]

### Inferences
- The metric is close to our "file/function recall against the reference fix", but it is hit@k (any gold), not recall over all gold targets. For multi-location fixes our recall would be stricter. If we want comparability, we can report both on the same labels.
- Their labelling (innermost enclosing `ast` definition of removed lines plus insertion anchors, tests excluded, new files recorded separately) can serve as a reference spec for our own localization labels.
- They report no LLM-based localization baseline. The only "agent" numbers are end to end (section 4 below).

### Gaps
- No grep baseline and no complete-index embedding baseline are reported in Table 1. Grep appears only as the strategy of the strongest public agent, measured end to end.
- The per-task labels and scorer live in the Kaggle dataset, which was not accessible here (no URL in the paste, not indexed).
- Per-repo numbers for the final fixed config are given only through the LORO comparison, partly: Rich and Requests fixed-config values are not all stated.

## 3. The codegraph skill: algorithm, output, runtime, packaging, agent effect

### Takeaway
codegraph is a single standard-library Python script packaged as an ADK skill. It re-indexes the repo inside the sandbox on every call (about 1 s on FastAPI's 1,118 files) and returns the top 5 files and 8 definition candidates, each with its neighbourhood, in about 1 to 2k tokens. It works only when it is the fixed first step of a single solver. Even then it improved localization but not resolution (20 vs 19 resolved on 46 solvable tasks, p = 1.0).

### Cited Findings
- Packaging and runtime: "one standard-library Python script packaged as an ADK skill and run inside the task sandbox". It re-indexes on each call (about 1 s for FastAPI's 1,118 Python files), needs no precomputed artifacts, and runs in one `run_skill_script` call. — [Paste]
- Index: every class, function and method, including async and nested ones, becomes a node with its qualified name, line span, signature, first docstring line and body identifiers. Edges are calls (resolved through imports or to a same-file definition, with ambiguous names dropped), containment, inheritance, and test to source. On FastAPI: 5,282 definitions (914 async), 3,259 call, 554 containment, 100 inheritance and 1,484 test edges. — [Paste]
- Ranking (`locate`):
  1. Strip URLs and PR-template comments from the issue.
  2. Score each non-test definition with BM25 over name (weighted x3), qualified name, signature, docstring and body identifiers.
  3. Apply a 0.8x boost when the issue names the definition's file. The paper says "0.8× boost"; whether that means multiply by 0.8 or add 0.8 is ambiguous in the paste.
  4. Apply a location prior: 1.0 for importable packages, 0.5 for documentation examples (1.0 if the issue mentions docs), 0.3 for scripts, examples, benchmarks and tools.

  Symbol-mention boosts and one-hop propagation are implemented but disabled. — [Paste]
- Output: top five files and eight candidates, each with `path:start-end`, signature, docstring line, callers, callees, subclasses and covering test files (about 1 to 2k tokens). `show` returns one symbol's full neighbourhood. `--code N` appends the source of the top N candidates. — [Paste]
- Agent setup: official harness and verifier on Kaggle 4xL4, per-task caps of 4.5 to 8 minutes, a 40-task dev split, then 46 solvable tasks after the census. — [Paste]
- Optional skill is skipped: a coder with codegraph as an optional skill, whose prompt said to run `locate` first, still opened with grep in 8 of 10 tasks. Making `locate` the fixed first step of a single solver raised adoption to 37 of 40. — [Paste]
- Restrictive steps are ignored: a separate locator agent told to run `locate` once and stop went on to fix the issue itself in 16 of 40 tasks, and in 35 of 40 once thinking was capped at 256 tokens per step. "The harness's task message tells every agent to fix the issue, and the model follows it over the system instruction." The author therefore merged locator and coder into one solver. — [Paste]
- Sandbox path bug: one version resolved 2 of 40 because "the sandbox maps the repository to /workspace only inside shell commands", so the skill indexed an empty directory and the model retried `locate` until it ran out of tool calls. Resolving the root from `PYTHONPATH` fixed it. "Skills must be tested inside the real sandbox." — [Paste]
- Failures move from where to how: across the solver's 33 non-Requests dev tasks, 8 were resolved and only one patch edited a wrong file. 9 edited the reference fix's own lines but failed, 6 edited the right file elsewhere, and 9 ran out of time before any edit. — [Paste]
- Headline end-to-end result: on 46 solvable tasks the best codegraph agent resolves 20 and "the strongest public agent, which uses grep" resolves 19, with 18 in common (McNemar p = 1.0). "Both are limited by fix correctness and time, not by finding the code." — [Paste]

### Inferences
- Drop-in feasibility: the design (stdlib only, no precomputed artifacts, one script call, about 1 s on 2 vCPUs) fits our skills format (SKILL.md plus helper scripts run in the sandbox) and the offline rule. But the code was not available to read here, and per our rules we would not run downloaded code without review anyway. Reimplementing it from the spec above is small: `ast` walk, BM25, path prior. Doing that would also avoid licence and provenance questions (the paper says Apache 2.0).
- The library prior (package over scripts, examples, benchmarks, tools) depends on repo layout. Hidden repos are private and different, so the prior should be computed from what is importable (packages with `__init__.py`, or the `src/` layout), not from FastAPI-specific paths.
- "9 ran out of time before any edit" out of 33 matches our over-exploration finding: about 27% of tasks died before editing even with good localization. That supports a hard early-edit budget in our staged-localization plan.
- The "mandatory first step is honored, mandatory stop is not" result argues against a separate locator sub-agent that is supposed to stop. A single solver whose first step is a deterministic localization script fits better with how Gemma follows the task message.
- The /workspace mapping bug is directly relevant to any skill script we ship. Resolve the repo root robustly (PYTHONPATH, cwd, /workspace) and test inside the real sandbox.

### Gaps
- The SKILL.md text, the script's CLI and exact budgets (tool-call limits, thinking caps other than the 256-token experiment, max steps) are not in the paste.
- No end-to-end ablation of codegraph vs no codegraph inside the same agent is given. The 20 vs 19 comparison is against a different public agent.
- "The strongest public agent" is not named.

## 4. Solvability census of the public tasks

### Takeaway
With the official verifier in the starter notebook's sandbox, only 71 of 129 public tasks are solvable. 55 fail with their own reference fix and 3 pass with no patch. In 410 agent attempts no task outside the 71 was ever resolved. Stand-ins for `inline_snapshot` / `dirty_equals` plus an importable Requests `src/` make 106 solvable.

### Cited Findings
- Method: the official verifier was run on the reference patch and on an empty patch of every public task, in the starter notebook's sandbox. — [Paste]
- Table 3 — [Paste]:

  | Repo | Tasks | Solvable | Ref fix fails | Passes unpatched |
  |---|---|---|---|---|
  | FastAPI | 67 | 29 | 36 | 2 |
  | Rich | 48 | 42 | 6 | 0 |
  | Requests | 13 | 0 | 12 | 1 |
  | HTTPX | 1 | 0 | 1 | 0 |
  | All | 129 | 71 | 55 | 3 |

- Stability: two re-runs on the October 12 harness match the table, except one Rich task whose Pygments lexer-guess test passed in one of three runs. That task is flaky, but it is not named. — [Paste]
- Causes: the tests of 28 FastAPI tasks import `inline_snapshot` or `dirty_equals`, which the sandbox lacks. Requests uses a `src/` layout that the sandbox neither installs nor puts on PYTHONPATH, so its tests import the system Requests instead of the patched copy. — [Paste]
- Repair: stand-ins for both libraries (matching the real ones on 4,380 probes) plus an importable `src/` raise the solvable count to 106 without breaking any solvable task. "the stand-ins alone resolve nothing." — [Paste]
- Agreement with agents: in 410 task attempts by 15 agent runs, no task outside the 71 was ever resolved. Two patches equivalent to the reference fix failed (fastapi_14303, fastapi_14360). Some solvable tasks stay hard because their tests demand messages the issue never states (fastapi_14258). — [Paste]
- Consequence: the author's 40-task dev split held only 23 solvable tasks. They measure on the 71 and release each task's status and cause. "43% of the public tasks fail their own reference fix in the provided sandbox." — [Paste]
- Caveat: "The census describes the sandbox given to participants; the hidden scorer may be provisioned differently." — [Paste]

### Inferences
- This bears directly on our dev-set validity. We should cross-check our own local gradability calibration against these counts: 71 solvable, 55 reference-fix failures with 36 FastAPI, 6 Rich, 12 Requests and 1 HTTPX, and 3 tasks that pass unpatched (2 FastAPI, 1 Requests). Any task we count as gradable that falls in their 55 or 3, or the reverse, deserves a look. In particular, if our local wheelsets install `inline_snapshot` / `dirty_equals` or fix the Requests `src/` path, our local grading would count up to 106 as gradable, while the Kaggle sandbox would fail them. That is a source of local vs Kaggle disagreement.
- Since Requests is 0/13 solvable in the given sandbox, any Requests "resolution" on Kaggle is impossible, and Requests tasks only add noise to Kaggle debug-run comparisons.
- fastapi_14303 and fastapi_14360 (equivalent patch fails) and fastapi_14258 (tests demand unstated messages) are worth tagging in our task sets as "hard for grading reasons".

### Gaps
- The per-task list (which 55 fail, which 3 pass unpatched, which 28 FastAPI tasks need the missing libraries, the flaky Rich task id) is only in the released dataset or notebook, which was not accessible from the paste.
- The 6 Rich and 1 HTTPX failures have no stated cause beyond the flaky Pygments note.

## 5. Links, reusability and portable ideas (ranked)

### Takeaway
All artifacts (LocBench-129 labels plus scorer, the codegraph skill, census statuses and stand-ins, two CPU notebooks) are said to be public under Apache 2.0 on Kaggle, but no URLs were in the paste. The most portable ideas, ranked, are: validate our dev set against the census; make localization a deterministic mandatory first step in a single solver; build a complete `ast` index with BM25 and a library prior; use graph edges only as output context; use the test-file name heuristic; harden root resolution.

### Cited Findings
- Release: "The dataset LocBench-129 holds the labels and scorer (no issue text or patches), the codegraph skill, and the census with causes and stand-ins. A CPU notebook rebuilds LocBench and reproduces every localization number, table and figure; a second reruns the census." — [Paste]
- Project links named on the page: notebook "Gold-patch census of the public tasks", notebook "Where to Edit? Reproduce every number", dataset "LocBench-129 Issue Localization Labels" (Usability 6.9). — [Paste]
- Conclusion: "Complete coverage of the repository and a simple prior toward library code beat the provided graph by 34 points of file@5, with no learned components; graph structure earns its place as context, not as a ranking signal." — [Paste]
- Limitations: four public repos only (the hidden tasks use other, private repos); one reference fix per task; end-to-end comparisons rest on 10 to 46 tasks per run, reported "as evidence, not proof". — [Paste]

### Inferences (ranked for our bundle)
1. Census cross-check of our gradable set: cheap, and it protects every metric we report. Pay special attention to whether our local environment provides `inline_snapshot` / `dirty_equals` or the Requests `src/` path when the Kaggle sandbox does not.
2. A single solver whose fixed first step is a deterministic localization script. This matches the evidence that optional steps get skipped (grep in 8/10 tasks) and stop instructions get ignored (16/40, 35/40). It fits our staged-localization plan: the script output (top files plus candidate definitions with line spans) can be the "skeletons" stage.
3. Complete `ast` index plus BM25 (name x3, qualname, signature, docstring, body identifiers), file-mention boost and importable-package prior. Expected file@5 is about 0.82 on the public repos. It is stdlib only and about 1 s, so it is safe offline. Leave symbol-mention boosts and graph propagation off.
4. Put callers, callees, subclasses and covering tests in the output as context, and keep the output to about 1 to 2k tokens. That suits a 32k context.
5. A test-file name heuristic for choosing which tests to run (top-1 58%, top-5 81%), better than graph test edges (51% / 73%).
6. Resolve the repo root robustly in every skill script (the /workspace-only-in-shell trap) and test inside the real sandbox.
7. Do not expect better localization alone to raise resolution. Their own result is 20 vs 19 (p = 1.0), with time-outs before any edit (9/33) and wrong fixes in the right place (15/33) dominating. Gains have to come from time budgeting and fix correctness.

### Gaps
- Direct URLs for the dataset and notebooks were not available. The repro notebooks and skill code were not read or verified.
- Whether codegraph works unchanged in our sandbox setup (the skill script invocation path, `run_skill_script` semantics) cannot be confirmed without the code.
