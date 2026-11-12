"""Runtime patches to the official harness (swegemma 0.2.11) for the local Docker sandbox.

Applied by run_local.py and calibrate.py via `apply()`. They only change how dependencies get into a container;
the agent loop, tools, grading and patch handling are untouched.

1. Per-wheel-set cache key. `_build_unpacked_wheels_tar` caches its tar under a fixed name (`sp_base`) in the
   temp dir and reuses it for every later task, whatever `config.wheels_dir` says. With one wheel set per task
   that silently installs the first task's packages everywhere (e.g. starlette 1.6.0 into fastapi tasks that need
   0.50.0). We add a hash of the selected wheel names to the cache name.

2. Proper installs after the harness injection. The harness (a) never injects pytest plugins it lists as
   "skip_base_pkgs" (pytest_httpbin, pytest_asyncio, pytest_xdist), so `httpbin` fixtures are missing, and
   (b) unpacks wheels on top of packages the image already ships (pygments, rich, pydantic, ...) without removing
   them. After every `install_test_dependencies` call we pip-install, offline and without dependencies, the
   task's wheels for those plugins and for every package whose version differs from what the container has.
   Image-provided test tooling (pytest 8.4.2, pytest-timeout 2.1.0, pip, setuptools, ...) is kept as is.

3. Offline network with normal offline behaviour (local deviation from the scorer's `network_mode=none`).
   With `none` a connection to an unroutable address fails instantly ("Network is unreachable"), so tests that
   expect a connect *timeout* (requests' TestTimeout, connecting to 10.255.255.1) fail even with the reference fix.
   We use an internal Docker network `swegemma-offline` (no route out, no DNS, subnet 10.0.0.0/8): internet stays
   unreachable, but such connections time out like on an ordinary offline machine. See `use_offline_network`.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

KEEP_FROM_IMAGE = {"pytest", "pytest_timeout", "pluggy", "pip", "setuptools", "wheel", "packaging", "iniconfig"}
HARNESS_SKIPPED = {"pytest_httpbin", "pytest_asyncio", "pytest_xdist"}
NETWORK = "swegemma-offline"
_applied = False
POST_INSTALL_LOG: list[dict] = []


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def apply(clear_cache: bool = True) -> None:
    global _applied
    if _applied:
        return
    from swegemma.harness import agent_runner, container_setup, verification

    if clear_cache:
        shutil.rmtree(Path(tempfile.gettempdir()) / "swegemma_sp_cache_v8", ignore_errors=True)
    container_setup._WHEEL_INDEX_CACHE.clear()

    orig_build = container_setup._build_unpacked_wheels_tar

    def build_keyed(selected_wheels, cache_name, marker_name):
        key = hashlib.sha1("|".join(sorted(Path(w).name for w in selected_wheels)).encode()).hexdigest()[:12]
        return orig_build(selected_wheels, f"{cache_name}_{key}", marker_name)

    container_setup._build_unpacked_wheels_tar = build_keyed

    orig_install = container_setup.install_test_dependencies

    def install_then_fix(docker, container_id, repo="", **kwargs):
        orig_install(docker, container_id, repo, **kwargs)
        config = kwargs.get("config")
        wheels_dir = getattr(config, "wheels_dir", None)
        if not wheels_dir or type(docker).__name__ in {"SubprocessManager", "SubprocessSandbox"}:
            return
        res = docker.exec(container_id, "python -m pip list --format=json --disable-pip-version-check 2>/dev/null")
        try:
            have = {_norm(p["name"]): p["version"] for p in json.loads(res.stdout or "[]")}
        except json.JSONDecodeError:
            have = {}
        todo = []
        for w in sorted(Path(wheels_dir).glob("*.whl")):
            name, ver = _norm(w.name.split("-")[0]), w.name.split("-")[1]
            if name in KEEP_FROM_IMAGE:
                continue
            if name in HARNESS_SKIPPED or (name in have and have[name] != ver):
                todo.append(w.resolve())
        if not todo:
            return
        docker.exec(container_id, "mkdir -p /tmp/_local_wheels")
        for w in todo:
            docker.copy_to(container_id, w, "/tmp/_local_wheels/")
        r = docker.exec(container_id, "python -m pip install -q --no-index --no-deps --force-reinstall "
                                      "--disable-pip-version-check --no-warn-conflicts /tmp/_local_wheels/*.whl "
                                      "&& rm -rf /tmp/_local_wheels")
        POST_INSTALL_LOG.append({"container": str(container_id)[:12], "wheels": [w.name for w in todo],
                                 "exit": r.exit_code, "stderr": (r.stderr or "")[-500:]})

    container_setup.install_test_dependencies = install_then_fix
    verification.install_test_dependencies = install_then_fix
    agent_runner.install_test_dependencies = install_then_fix
    _applied = True


def ensure_offline_network(client) -> None:
    """Create the internal no-internet network once (see note 3)."""
    import docker
    try:
        client.networks.get(NETWORK)
    except docker.errors.NotFound:
        client.networks.create(NETWORK, driver="bridge", internal=True,
                               ipam=docker.types.IPAMConfig(pool_configs=[docker.types.IPAMPool(subnet="10.0.0.0/8")]))


def use_offline_network(evaluator) -> None:
    """Make every container the evaluator starts join the internal offline network."""
    cfg = getattr(evaluator.docker, "config", None)
    if cfg is not None and hasattr(cfg, "network_mode"):
        cfg.network_mode = NETWORK


KEPT_CONTAINERS: list[str] = []


def keep_containers(evaluator) -> None:
    """Debugging aid: never remove containers, so you can `docker exec -it <id> bash` into them after the run.
    Each task leaves two running containers (agent sandbox + grading sandbox) that use VM memory; remove them with
    `docker rm -f <id>` (ids are printed and saved in run_info.json). Use for single-task debugging only."""
    def stop(container_id, *args, **kwargs):
        KEPT_CONTAINERS.append(str(container_id))
        print(f"  [keep-containers] kept {str(container_id)[:12]}  (docker exec -it {str(container_id)[:12]} bash)", flush=True)
    evaluator.docker.stop = stop

    async def stop_async(container_id, *args, **kwargs):
        stop(container_id)
    evaluator.docker.stop_async = stop_async
