"""Spec for export_tool_schemas: the OpenAI tool params LiteLLM sends for a bundle, in agent.yaml order."""

from __future__ import annotations

import yaml

from common.constants import REPO_ROOT
from local_eval.export_tool_schemas import tool_schemas

BUNDLE = REPO_ROOT / "experiments" / "variants" / "v8r5c"


class _Inc(yaml.SafeLoader):
    pass


_Inc.add_constructor("!include", lambda loader, node: None)


def test_schemas_follow_the_declared_tools_in_order() -> None:
    declared = yaml.load((BUNDLE / "agent.yaml").read_text(), Loader=_Inc)["tools"]
    schemas = tool_schemas(BUNDLE)
    assert [s["function"]["name"] for s in schemas] == declared
    run = schemas[0]["function"]
    assert run["parameters"]["required"] == ["command"] and "shell command" in run["description"]
    assert all(s["type"] == "function" for s in schemas)
