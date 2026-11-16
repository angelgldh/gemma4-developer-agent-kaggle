#!/usr/bin/env bash
# Run before every commit and before any long local run:  bash src/check.sh
#   1. ruff (lint): src, tests, and the skill scripts shipped in bundles   .venv
#   2. unit tests: utils + llm_judge + bundles (skill scripts) in .venv, local_eval in the harness venv
#   3. bundle validation: submission/ and every experiments/variants/*
#   4. harness self-check: every swegemma symbol sandbox_patches.py patches still exists
# Exits non-zero on the first failing step.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VENV=.venv/bin/python
HARNESS=data/local_eval/venv/bin/python

step() { printf '\n== %s\n' "$*"; }

step "ruff"
.venv/bin/ruff check src tests submission experiments/variants

step "unit tests (utils + llm_judge + bundles, .venv)"
$VENV -m pytest tests/utils tests/llm_judge tests/bundles -p no:warnings

step "unit tests (local_eval, harness venv)"
$HARNESS -m pytest tests/local_eval -p no:warnings

step "bundle validation"
for b in submission experiments/variants/*/; do
  [ -f "$b/agent.yaml" ] || continue
  printf '%s: ' "$b"
  $VENV src/utils/package.py --check-only --src "$b" | tail -1
done

step "harness self-check"
$HARNESS -c "from local_eval import sandbox_patches as s; m = s.self_check(); assert not m, m; print('sandbox_patches: ok')"

printf '\nAll checks passed.\n'
