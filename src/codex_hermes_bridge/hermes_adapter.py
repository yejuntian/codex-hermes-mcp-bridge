from __future__ import annotations

import inspect
import json
import logging
import os
import sys
from typing import Any, Optional

from .config import BridgePaths


logger = logging.getLogger(__name__)

EXPOSED_TOOLS = (
    "web_search",
    "web_extract",
    "browser_navigate",
    "browser_click",
    "browser_type",
    "browser_press",
    "browser_snapshot",
    "browser_scroll",
    "browser_back",
    "browser_get_images",
    "browser_console",
    "browser_vision",
    "vision_analyze",
    "image_generate",
    "text_to_speech",
    "kanban_complete",
    "kanban_block",
    "kanban_comment",
    "kanban_heartbeat",
    "kanban_show",
    "kanban_list",
    "kanban_create",
    "kanban_unblock",
    "kanban_link",
)

JSON_TO_PY = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}


def _signature(schema: dict[str, Any] | None) -> tuple[inspect.Signature, dict[str, Any]]:
    properties = (schema or {}).get("properties") or {}
    required = set((schema or {}).get("required") or [])
    params = []
    annotations: dict[str, Any] = {}
    for name, spec in properties.items():
        if name.startswith("_"):
            continue
        python_type = JSON_TO_PY.get((spec or {}).get("type"), Any)
        annotation = python_type if name in required else Optional[python_type]
        default = inspect.Parameter.empty if name in required else None
        annotations[name] = annotation
        params.append(
            inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, annotation=annotation, default=default)
        )
    return inspect.Signature(params, return_annotation=str), annotations


def _load_hermes(paths: BridgePaths):
    if not paths.hermes_agent.is_dir():
        raise FileNotFoundError(f"Hermes agent directory not found: {paths.hermes_agent}")
    agent_path = str(paths.hermes_agent)
    if agent_path not in sys.path:
        sys.path.insert(0, agent_path)
    from model_tools import get_tool_definitions, handle_function_call

    if not callable(get_tool_definitions) or not callable(handle_function_call):
        raise RuntimeError("Hermes model_tools adapter functions are unavailable")
    return get_tool_definitions, handle_function_call


def build_server():
    from mcp.server.fastmcp import FastMCP

    paths = BridgePaths.from_env()
    mcp = FastMCP(
        "codex-hermes-tools",
        instructions=(
            "Optional compatibility adapter for selected Hermes tools. Every call may have network, browser, "
            "messaging, image, audio, or Kanban effects and should remain approval-gated by Codex. This process "
            "does not modify Hermes source or Codex native Skills. If a Hermes update changes internal APIs, "
            "the adapter reports incompatibility and core Codex/bridge capabilities continue independently."
        ),
    )
    status: dict[str, Any] = {"compatible": False, "registered": [], "missing": []}

    try:
        get_tool_definitions, handle_function_call = _load_hermes(paths)
        definitions = {
            item["function"]["name"]: item["function"]
            for item in (get_tool_definitions(quiet_mode=True) or [])
            if isinstance(item, dict)
            and item.get("type") == "function"
            and isinstance(item.get("function"), dict)
            and item["function"].get("name")
        }
        status["compatible"] = True
        for tool_name in EXPOSED_TOOLS:
            spec = definitions.get(tool_name)
            if spec is None:
                status["missing"].append(tool_name)
                continue
            description = spec.get("description") or f"Hermes {tool_name} tool"
            schema = spec.get("parameters") or {"type": "object", "properties": {}}

            def make_handler(name: str, tool_description: str, tool_schema: dict[str, Any]):
                signature, annotations = _signature(tool_schema)

                def dispatch(**kwargs: Any) -> str:
                    try:
                        arguments = {key: value for key, value in kwargs.items() if value is not None}
                        return handle_function_call(name, arguments)
                    except Exception as exc:
                        logger.exception("Hermes adapter tool %s failed", name)
                        return json.dumps({"error": str(exc), "tool": name})

                dispatch.__name__ = name
                dispatch.__doc__ = tool_description
                dispatch.__signature__ = signature
                dispatch.__annotations__ = {**annotations, "return": str}
                return dispatch

            mcp.add_tool(make_handler(tool_name, description, schema), name=tool_name, description=description)
            status["registered"].append(tool_name)
    except Exception as exc:
        status["error"] = f"{type(exc).__name__}: {exc}"
        logger.warning("Hermes optional adapter disabled: %s", status["error"])

    @mcp.tool()
    def hermes_adapter_status() -> str:
        """Report which optional Hermes tools survived compatibility probing."""
        return json.dumps(
            {
                **status,
                "hermes_agent": str(paths.hermes_agent),
                "failure_mode": "adapter-only; Codex and bridge core remain usable",
            },
            ensure_ascii=False,
            indent=2,
        )

    return mcp


def run() -> None:
    os.environ.setdefault("HERMES_QUIET", "1")
    os.environ.setdefault("HERMES_REDACT_SECRETS", "true")
    build_server().run()
