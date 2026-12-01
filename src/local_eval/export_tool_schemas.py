"""Export the tool schemas a bundle's agent sends to vLLM, for LoRA training (same chat-template input as scoring).

Compiles the bundle exactly as the harness does (`compile_submission` with the harness tools), takes the agent's
canonical tools and converts each declaration with ADK's own LiteLLM converter
(`_function_declaration_to_tool_param`), which is what reaches vLLM's `tools=` at scoring time. No model is called.

Output: data/lora/tools.json (a list of OpenAI-style tool params, in agent.yaml order).

Usage (harness venv):
    data/local_eval/venv/bin/python src/local_eval/export_tool_schemas.py experiments/variants/v8r5c
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from adk_submission import compile_submission
from adk_submission.registry import ModelRegistry
from google.adk.models.lite_llm import LiteLlm, _function_declaration_to_tool_param
from swegemma.tools import create_tools

from common.constants import ALLOWED_MODELS
from local_eval import constants as C

_UNUSED_ENDPOINT = "http://127.0.0.1:1/v1"   # the registry needs a model object; it is never called


def tool_schemas(bundle: Path) -> list[dict]:
    registry = ModelRegistry()
    for name in ALLOWED_MODELS:
        registry.register(name, LiteLlm(model=f"openai/{name}", api_base=_UNUSED_ENDPOINT, api_key="EMPTY"))
    agent = compile_submission(str(bundle), tool_registry=create_tools(object()), model_registry=registry)

    async def declarations() -> list[dict]:
        return [_function_declaration_to_tool_param(t._get_declaration()) for t in await agent.canonical_tools()]

    return asyncio.run(declarations())


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    schemas = tool_schemas(Path(sys.argv[1]))
    C.LORA_DATA_DIR.mkdir(parents=True, exist_ok=True)
    out = C.LORA_DATA_DIR / C.LORA_TOOLS_FILE
    out.write_text(json.dumps(schemas, indent=1))
    print(f"wrote {out}: {[s['function']['name'] for s in schemas]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
