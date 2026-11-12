#!/usr/bin/env bash
# One-time (re-runnable) setup of the offline local eval harness on an Apple-silicon Mac.
# See experiments/local_eval_harness.md for the design. Run from anywhere:  bash src/local_eval/setup.sh
#
# Needs: Homebrew, the Kaggle CLI authenticated in .venv (kaggle auth login), the competition data in data/.
# Installs/creates (all outside git):
#   ollama, uv, colima, docker CLI                        (Homebrew)
#   data/local_eval/venv                                   Python 3.12 harness env (swegemma etc. from the wheelhouse)
#   data/local_eval/wheels/                                the 5 harness wheels
#   data/local_eval/zk_wheels/                             extra test wheels + gold_patch_check.csv (Zbigniew Kirchner)
#   Colima VM "default" (vz + Rosetta, 4 CPU, 5 GB)        Docker runtime
#   image swebench-sandbox:latest (linux/amd64)            scorer's sandbox image, pytest pinned
#   docker network swegemma-offline                        internal, no internet (see sandbox_patches.py note 3)
#   ollama model gemma4:e4b-it-qat                         Gemma 4 E4B QAT (6.1 GB)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LE="$ROOT/data/local_eval"
KAGGLE="$ROOT/.venv/bin/kaggle"
mkdir -p "$LE/logs" "$LE/wheels" "$LE/zk_wheels"

step() { printf '\n== %s\n' "$*"; }

step "Homebrew tools"
brew list ollama >/dev/null 2>&1 || brew install ollama
brew list uv >/dev/null 2>&1 || brew install uv
brew list colima >/dev/null 2>&1 || brew install colima
brew list docker >/dev/null 2>&1 || brew install docker

step "Harness wheels (official wheelhouse)"
for f in swegemma-0.2.11-py3-none-any.whl adk_submission-0.2.13-py3-none-any.whl adk_eval_core-0.1.0-py3-none-any.whl \
         google_adk-1.36.1-py3-none-any.whl google_genai-2.11.0-py3-none-any.whl; do
  [ -f "$LE/wheels/$f" ] || "$KAGGLE" datasets download metric/gemma-4-developer-agent-wheelhouse -f "$f" -p "$LE/wheels" -q
done

step "Harness venv (Python 3.12)"
uv python install 3.12 >/dev/null
[ -x "$LE/venv/bin/python" ] || uv venv "$LE/venv" --python 3.12 -q
uv pip install -q --python "$LE/venv/bin/python" "$LE"/wheels/*.whl litellm docker pytest
uv pip install -q --python "$LE/venv/bin/python" -e "$ROOT"            # our packages: common, local_eval
[ -x "$ROOT/.venv/bin/python" ] && uv pip install -q --python "$ROOT/.venv/bin/python" -e "$ROOT" pytest ruff
git -C "$ROOT" config core.hooksPath .githooks                          # pre-commit: no data/ or secrets
"$LE/venv/bin/python" -c "import swegemma, adk_submission, docker, local_eval; print('harness ok')"

step "Extra test wheels (zbigniewkirchner/gemma-4-agent-local-eval-wheels)"
[ -f "$LE/zk_wheels/gold_patch_check.csv" ] || "$KAGGLE" datasets download zbigniewkirchner/gemma-4-agent-local-eval-wheels -p "$LE/zk_wheels" --unzip -q

step "Colima VM (Rosetta for linux/amd64 containers)"
colima status >/dev/null 2>&1 || colima start --vm-type vz --vz-rosetta --arch aarch64 --cpu 4 --memory 5 --disk 40
docker run --rm --platform linux/amd64 python:3.13-slim python -c "import platform; assert platform.machine()=='x86_64'; print('rosetta ok')"

step "Sandbox image swebench-sandbox:latest"
docker build -q --platform linux/amd64 -f "$ROOT/src/local_eval/docker/Dockerfile.sandbox" -t swebench-sandbox:latest "$ROOT/data/docker" >/dev/null
docker run --rm swebench-sandbox:latest python -c "import sys, pytest, imp, telnetlib; assert sys.version_info[:2]==(3,13) and pytest.__version__=='8.4.2'; print('image ok')" 2>/dev/null

step "Offline network swegemma-offline"
docker network inspect swegemma-offline >/dev/null 2>&1 || docker network create --internal --subnet 10.0.0.0/8 swegemma-offline >/dev/null
echo "network ok"

step "Model server (Ollama) + Gemma 4 E4B"
if ! curl -s localhost:11434/api/version >/dev/null; then
  OLLAMA_CONTEXT_LENGTH=32768 OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_NUM_PARALLEL=1 OLLAMA_KEEP_ALIVE=30m \
    nohup ollama serve > "$LE/logs/ollama_serve.log" 2>&1 &
  sleep 3
fi
ollama list | grep -q 'gemma4:e4b-it-qat' || ollama pull gemma4:e4b-it-qat
echo "model ok"

printf '\nSetup complete.\n'
printf 'Calibrate:  %s src/local_eval/calibrate.py --tasks rich_3905 --name smoke\n' "$LE/venv/bin/python"
printf 'Run agent:  %s src/local_eval/run_local.py --bundle submission --model-alias gemma-4-e4b-it-qat-w4a16-ct --tasks rich_3905 --run-name try1\n' "$LE/venv/bin/python"
printf 'Note: Ollama must run with OLLAMA_CONTEXT_LENGTH=32768 (this script starts it that way if it is not running).\n'
