# Gemma 4 Developer Agent: a SWE-bench-style coding agent on Gemma 4 31B

My solo entry for Kaggle's [Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent)
(hosted by Google DeepMind, ended Dec 2, 2026).

**The task.** Build an autonomous agent that fixes real bugs in Python repositories. The deliverable is not a model or
a CSV but a declarative [Google ADK](https://google.github.io/adk-docs/) agent config (`agent.yaml` + prompts, skills,
sub-agents, optional LoRA adapters) around one Gemma 4 model, running **offline** in a sandbox. Score = share of
~120 hidden tasks (from private repos) whose hidden tests pass after the agent's patch, all within 12 hours.

**Result.** Final picks v8 and v9: **0.15 public / 0.15 private** (no medal). Every scored variant landed at
0.12–0.15, inside leaderboard noise. That outcome is itself the main finding: see [Lessons](#lessons).

## Approach

Rather than tuning prompts against the leaderboard (1 submission/day, ~60 public tasks, identical bundles scored
0.06–0.12), I built measurement infrastructure first and treated every change as an experiment.

1. **Local evaluation harness** (`src/local_eval/`). Runs the official harness on a Mac against Docker sandboxes, with
   numbered, documented patches. Kaggle's notebook grading under-counted solves (2/12 vs 6/12 after local Docker
   re-grading), so every Kaggle run was re-graded locally (`grade_patches.py`).
2. **31B experiment ladder on Kaggle** (`kaggle_notebooks/ladder/`). Several variants run in one GPU session on the
   same task set, tasks interleaved, so comparisons share hardware and timing.
3. **Behaviour metrics + LLM judge.** `src/utils/analyze_run.py` measures what the agent did (malformed calls,
   repeat submits, first edit call, compaction, time per task). `src/llm_judge/` labels each trace's failure mode
   with a codebook (`fix_incomplete`, `misread_spec`, `budget_timeout`, …), checked against hand-labelled seeds.
   Solve counts were too noisy to steer by; behaviour and failure-mode deltas were not.
4. **One change per variant** (`experiments/variants/<name>/NOTES.md`: parent, change, hypothesis, metric), git tag
   `exp/<name>`, results in [`experiments/submissions_tracker.md`](experiments/submissions_tracker.md). Only winners
   became submissions (`v1`…`v11`).
5. **Held-out discipline.** Tuning on public dev tasks; an out-of-distribution set (OOD-45, post-release tasks)
   reserved for reporting only.

## Iterations

| Tag | Main idea | Public |
|---|---|---|
| v1 | grep-first single agent, thinking on, 28 calls, 7 min | 0.13 |
| v2 | visible pytest exit code in the verify step | 0.15 |
| v3 | tool call every turn, narrow reads, small edits | 0.13 |
| v4 | 60 calls, five-step routine as on-demand skills | timed out |
| v5 | v4 fitted to time (thinking 2048, 40 calls, 6 min) | 0.12 |
| v6 | Agentless-style: analyst, two parallel fixers, selector | timed out |
| v7 | best public recipe (0.22) with more calls and minutes | timed out |
| v8 / v9 | heredoc edits, patch hygiene, "show the bug first"; 5 / 6 min cap | **0.15** |
| v10 | + test cases that state the expected value | 0.15 |
| v11 | v10 + self-distilled LoRA adapter | 0.13 |

Full per-variant evidence: [`experiments/reports/Retrospective of all variants.md`](experiments/reports/Retrospective%20of%20all%20variants.md).

**What moved behaviour** (measured in traces, not just score):
- Edits as a Python heredoc with `assert s.count(old) == 1`: malformed calls 0.62 → 0.12 per task.
- `echo PYTEST_EXIT=$?` after tests: v1's `; tail` always reported success, so patches broke 20–63 tests.
- Patch hygiene (scratch files in `/tmp`, one submit): repeat submits 4.38 → 0 per task.
- Cases written as `CASE .. -> FAIL` with the expected value: each was followed by the edit that made it PASS.
- A computed `NEXT:` line at the end of a tool's output: obeyed 5/5 times.

**What did not:** rules and budgets written in the prompt (first edit at calls 13–41 despite "edit by call 12"),
notes files to survive context compaction (read back 0 times in 67 compactions), skill scripts with nested or list
arguments (the model mangled them every time), multi-agent pipelines and extra calls (timed out).

### LoRA self-distillation (v11)
- **Data.** Successful 31B trajectories, plus a teacher run with privileged hints (gold file names). A first teacher
  prompt also listed test names and the model quoted them ("But the hint says…"), so hints were cut to files only.
  23 clean trajectories, 332k tokens.
- **Training.** QLoRA (NF4, rank 16, α 32) on Kaggle's 4×L4: chunked MLP, activations on CPU, loss only at trained
  positions to fit 16k-token sequences. 1 epoch, ~97 min.
- **Result.** The adapter removed format-error loops: every call was well formed. On 10 held-out tasks it solved
  7/10 vs 4/10, with no losses. On the leaderboard it scored 0.13/0.10. The held-out tasks shared repositories with
  the training data, so the gain was mostly leakage. Lesson: split held-out sets by repository, not by task.

## Lessons
1. **The channel matters more than the content.** Instructions that arrive as tool output change behaviour.
   Sentences in the system prompt mostly do not.
2. **Tool-argument fidelity caps clever tools.** The one tool a 4-bit 31B model used reliably was `run_command` with
   a flat string, so every working mechanism rides on it.
3. **Time is a hard wall.** The scorer ran 1.1–1.4× slower than my bench; anything above ~250 s/task timed out.
4. **Remaining failures are fix quality, not mechanics:** under-scoped fixes, or details the hidden tests check but
   the issue never states. Prompt hygiene has hit its ceiling there.
5. **Measure before you tune.** With ~60 noisy leaderboard tasks, behaviour metrics, a judge and local re-grading
   were the only reliable signal. The eight gold-medal write-ups reached the same conclusion: no harness, prompt or
   LoRA change moved Gemma 31B clearly beyond noise.

## Repository
`submission/` final bundle · `experiments/` variants, tracker, reports, task-id lists · `src/` local harness,
analysis, LLM judge · `kaggle_notebooks/` ladder, LoRA training, submit · `tests/` unit tests.
Setup and commands: [USAGE.md](USAGE.md).

Competition data (tasks, snapshots, harness) is not included and is not redistributed: get it from the
competition page after accepting its rules. LoRA weights are not included.

## License
[Apache 2.0](LICENSE).
