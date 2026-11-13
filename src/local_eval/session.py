"""HarnessSession: the one place that sets up the official harness for local use.

Used by run_local.py (agent runs), calibrate.py and grade_patches.py (grading only), so Docker setup, harness patches,
EvalConfig settings and per-task wheel sets can never drift apart between them.

    session = HarnessSession.for_grading(PUBLIC, results_dir).start()     # or HarnessSession.for_agent(...)
    res = session.grade(task, patch)                                      # verify_task in a fresh container
    res = session.run_agent(task, index=1, total=12)                      # agent + grading (TaskResult)
    session.wheels_dir                                                    # wheel set of the last prepared task
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass, field
from pathlib import Path

from common.constants import EMBEDDINGS_DIR, GRAPHS_DIR, SUBMISSION_DIR
from local_eval import constants as C
from local_eval import sandbox_patches
from local_eval.task_source import TaskSource
from local_eval.wheelsets import WheelSetBuilder

DOCKER = "docker"


def configure_docker():
    """Point the docker SDK at Colima's socket, check the daemon, create the offline network. Returns the client."""
    sock = Path.home() / C.COLIMA_SOCKET
    if "DOCKER_HOST" not in os.environ and sock.exists():
        os.environ["DOCKER_HOST"] = f"unix://{sock}"
    import docker
    client = docker.from_env()
    client.ping()
    sandbox_patches.ensure_offline_network(client)
    return client


@dataclass
class AgentSettings:
    """Budgets from a bundle's eval_config.yaml section (+ local time override). Empty = harness defaults."""

    eval_section: dict = field(default_factory=dict)
    max_time_minutes: float | None = None          # local override (Mac hardware is slower than the scorer)

    @property
    def time_minutes(self) -> float:
        return self.max_time_minutes or float(self.eval_section.get("max_time_minutes", C.DEFAULT_MAX_TIME_MINUTES))

    @property
    def timeout_seconds(self) -> int:
        return int(self.eval_section.get("timeout_seconds", C.DEFAULT_TIMEOUT_SECONDS))

    @property
    def verification_timeout_seconds(self) -> int:
        return int(self.eval_section.get("verification_timeout_seconds", C.DEFAULT_VERIFICATION_TIMEOUT_SECONDS))

    @property
    def max_tool_calls(self) -> int:
        return int(self.eval_section.get("max_tool_calls", C.DEFAULT_MAX_TOOL_CALLS))

    @property
    def max_turns(self) -> int | None:
        v = self.eval_section.get("max_turns")
        return int(v) if v is not None else None


class HarnessSession:
    def __init__(self, source: TaskSource, results_dir: Path, settings: AgentSettings, models,
                 submission_dir: Path = SUBMISSION_DIR, sandbox: str = DOCKER, image: str = C.SANDBOX_IMAGE,
                 keep_containers: bool = False, agent_mode: bool = False) -> None:
        self.source = source
        self.results_dir = Path(results_dir)
        self.settings = settings
        self.models = models
        self.submission_dir = Path(submission_dir)
        self.sandbox = sandbox
        self.image = image
        self.keep_containers = keep_containers
        self.agent_mode = agent_mode
        self.wheels = WheelSetBuilder(source)
        self.config = None
        self.evaluator = None
        self._prepared: str | None = None      # task whose wheel set is currently configured

    # ---- constructors ---------------------------------------------------------------------------------------------
    @classmethod
    def for_grading(cls, source: TaskSource, results_dir: Path, image: str = C.SANDBOX_IMAGE) -> HarnessSession:
        from adk_submission import ModelRegistry
        return cls(source, results_dir, AgentSettings(), ModelRegistry(), image=image)

    @classmethod
    def for_agent(cls, source: TaskSource, results_dir: Path, bundle: Path, models, settings: AgentSettings,
                  sandbox: str = DOCKER, image: str = C.SANDBOX_IMAGE, keep_containers: bool = False) -> HarnessSession:
        return cls(source, results_dir, settings, models, submission_dir=bundle, sandbox=sandbox, image=image,
                   keep_containers=keep_containers, agent_mode=True)

    @property
    def is_docker(self) -> bool:
        return self.sandbox == DOCKER

    @property
    def wheels_dir(self) -> Path | None:
        return Path(self.config.wheels_dir) if self.config is not None and self._prepared else None

    # ---- setup ---------------------------------------------------------------------------------------------------
    def build_config(self):
        """The swegemma EvalConfig for this session (no Docker needed)."""
        from swegemma.config import EvalConfig
        s = self.settings
        kwargs = dict(tasks_path=self.source.tasks_file, snapshots_dir=self.source.snapshots_dir,
                      results_dir=self.results_dir, submission_dir=self.submission_dir, sandbox=self.sandbox,
                      image=self.image, models=self.models, timeout_seconds=s.timeout_seconds,
                      verification_timeout_seconds=s.verification_timeout_seconds)
        if self.agent_mode:  # agent budgets and the official notebook's ADK settings (unused when only grading)
            from google.adk.agents.context_cache_config import ContextCacheConfig
            from google.adk.apps._configs import EventsCompactionConfig
            from swegemma.config import build_submission_limits
            limits, gen_constraints = build_submission_limits()
            kwargs.update(
                max_time_minutes=s.time_minutes, max_tool_calls=s.max_tool_calls, max_turns=s.max_turns,
                limits=limits, generation_constraints=gen_constraints,
                context_cache_config=ContextCacheConfig(**C.CONTEXT_CACHE),
                events_compaction_config=EventsCompactionConfig(**C.EVENTS_COMPACTION),
                graph_dir=str(GRAPHS_DIR), embeddings_dir=str(EMBEDDINGS_DIR),
                wheels_dir=self.source.primary_wheels_dir, verbose=True,
            )
        return EvalConfig(**kwargs)

    def start(self) -> HarnessSession:
        """Docker + harness patches + Evaluator. Idempotent."""
        if self.evaluator is not None:
            return self
        from swegemma.evaluate import Evaluator
        # the harness finds setup.py next to the tasks file by default; sources outside data/ need it pointed out
        os.environ[C.SANDBOX_DIR_ENV] = str(self.source.sandbox_dir)
        if self.is_docker:
            configure_docker()
            sandbox_patches.apply()
        self.config = self.build_config()
        self.evaluator = Evaluator(self.config)
        if self.is_docker:
            sandbox_patches.use_offline_network(self.evaluator)
            if self.keep_containers:
                sandbox_patches.keep_containers(self.evaluator)
        return self

    # ---- per task -------------------------------------------------------------------------------------------------
    def prepare_task(self, task) -> Path | None:
        """Build the task's wheel set and point the harness at it (Docker only; reused if already prepared)."""
        if not self.is_docker:
            return None
        if self._prepared != task.instance_id:
            self.config.wheels_dir = self.wheels.build(task.instance_id, task.repo,
                                                       self.source.snapshot(task.instance_id))
            self._prepared = task.instance_id
        return self.wheels_dir

    def grade(self, task, patch: str):
        """Run the hidden tests on `patch` in a fresh container (swegemma verify_task). Returns its result."""
        from swegemma.harness.verification import verify_task
        self.start()
        self.prepare_task(task)
        return asyncio.run(verify_task(self.evaluator.docker, self.config, task,
                                       self.source.snapshot(task.instance_id), agent_patch=patch.rstrip("\n") + "\n"))

    def run_agent(self, task, index: int, total: int):
        """Agent phase + grading for one task (swegemma evaluate_task). Returns the TaskResult."""
        self.start()
        self.prepare_task(task)
        return asyncio.run(self.evaluator.evaluate_task(task=task, task_index=index, total_tasks=total))

    def patch_state(self) -> dict:
        """What the harness patches did (post-install wheels, kept containers), for run_info.json."""
        if not self.is_docker:
            return {}
        return {"post_install": sandbox_patches.STATE.post_install_log,
                "kept_containers": sandbox_patches.STATE.kept_containers}
