"""Runtime patches to the official harness (swegemma 0.2.11) for the local Docker sandbox.

This is the ONLY module that patches harness code. Applied through HarnessSession (session.py) via `apply()`. The
patches only change how dependencies get into a container and which network it joins; the agent loop, tools,
grading and patch handling are untouched. `self_check()` fails loudly if a harness upgrade removed a patched symbol.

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

4. (debugging only) `keep_containers`: never remove task containers, so they can be inspected after a run.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from local_eval import constants as C
from local_eval.wheelsets import norm

# (module, attribute) pairs this module replaces or relies on. Checked by self_check() and tests.
PATCHED_SYMBOLS = (
    ("swegemma.harness.container_setup", "_build_unpacked_wheels_tar"),    # patch 1
    ("swegemma.harness.container_setup", "_WHEEL_INDEX_CACHE"),            # patch 1 (cleared)
    ("swegemma.harness.container_setup", "install_test_dependencies"),     # patch 2
    ("swegemma.harness.verification", "install_test_dependencies"),        # patch 2 (imported copy)
    ("swegemma.harness.agent_runner", "install_test_dependencies"),        # patch 2 (imported copy)
)


@dataclass
class PatchState:
    """What the patches did during this process (recorded into run_info.json)."""

    applied: bool = False
    post_install_log: list[dict] = field(default_factory=list)
    kept_containers: list[str] = field(default_factory=list)


STATE = PatchState()


def self_check() -> list[str]:
    """Return the missing patched symbols (empty list = the installed harness still matches these patches)."""
    missing = []
    for mod, attr in PATCHED_SYMBOLS:
        try:
            if not hasattr(importlib.import_module(mod), attr):
                missing.append(f"{mod}.{attr}")
        except ImportError:
            missing.append(f"{mod} (module)")
    return missing


def apply() -> None:
    if STATE.applied:
        return
    missing = self_check()
    if missing:
        raise RuntimeError(f"harness changed; sandbox_patches no longer apply: {missing}")
    from swegemma.harness import agent_runner, container_setup, verification

    shutil.rmtree(Path(tempfile.gettempdir()) / C.HARNESS_WHEEL_CACHE, ignore_errors=True)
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
        if not wheels_dir or type(docker).__name__ in C.SUBPROCESS_SANDBOX_CLASSES:
            return
        res = docker.exec(container_id, "python -m pip list --format=json --disable-pip-version-check 2>/dev/null")
        try:
            have = {norm(p["name"]): p["version"] for p in json.loads(res.stdout or "[]")}
        except json.JSONDecodeError:
            have = {}
        todo = []
        for w in sorted(Path(wheels_dir).glob("*.whl")):
            name, ver = norm(w.name.split("-")[0]), w.name.split("-")[1]
            if name in C.KEEP_FROM_IMAGE:
                continue
            if name in C.HARNESS_SKIPPED or (name in have and have[name] != ver):
                todo.append(w.resolve())
        if not todo:
            return
        docker.exec(container_id, f"mkdir -p {C.CONTAINER_WHEEL_TMP}")
        for w in todo:
            docker.copy_to(container_id, w, f"{C.CONTAINER_WHEEL_TMP}/")
        r = docker.exec(container_id, "python -m pip install -q --no-index --no-deps --force-reinstall "
                                      f"--disable-pip-version-check --no-warn-conflicts {C.CONTAINER_WHEEL_TMP}/*.whl "
                                      f"&& rm -rf {C.CONTAINER_WHEEL_TMP}")
        STATE.post_install_log.append({"container": str(container_id)[:12], "wheels": [w.name for w in todo],
                                       "exit": r.exit_code, "stderr": (r.stderr or "")[-500:]})

    container_setup.install_test_dependencies = install_then_fix
    verification.install_test_dependencies = install_then_fix
    agent_runner.install_test_dependencies = install_then_fix
    STATE.applied = True


def ensure_offline_network(client) -> None:
    """Create the internal no-internet network once (see note 3)."""
    import docker
    try:
        client.networks.get(C.OFFLINE_NETWORK)
    except docker.errors.NotFound:
        client.networks.create(C.OFFLINE_NETWORK, driver="bridge", internal=True,
                               ipam=docker.types.IPAMConfig(pool_configs=[docker.types.IPAMPool(subnet=C.OFFLINE_SUBNET)]))


def use_offline_network(evaluator) -> None:
    """Make every container the evaluator starts join the internal offline network."""
    cfg = getattr(evaluator.docker, "config", None)
    if cfg is not None and hasattr(cfg, "network_mode"):
        cfg.network_mode = C.OFFLINE_NETWORK


def keep_containers(evaluator) -> None:
    """Debugging aid: never remove containers, so you can `docker exec -it <id> bash` into them after the run.
    Each task leaves two running containers (agent sandbox + grading sandbox) that use VM memory; remove them with
    `docker rm -f <id>` (ids are printed and saved in run_info.json). Use for single-task debugging only."""
    def stop(container_id, *args, **kwargs):
        STATE.kept_containers.append(str(container_id))
        print(f"  [keep-containers] kept {str(container_id)[:12]}  (docker exec -it {str(container_id)[:12]} bash)",
              flush=True)
    evaluator.docker.stop = stop

    async def stop_async(container_id, *args, **kwargs):
        stop(container_id)
    evaluator.docker.stop_async = stop_async
