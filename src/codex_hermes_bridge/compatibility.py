from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from .config import BridgePaths
from .sessions import inspect_schema


def _command_version(command: list[str]) -> str | None:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (result.stdout or result.stderr).strip().splitlines()
    return text[0] if text else None


def hermes_adapter_probe(paths: BridgePaths) -> dict[str, Any]:
    agent = paths.hermes_agent
    if not agent.is_dir():
        return {"compatible": False, "error": f"Hermes agent directory not found: {agent}"}
    hermes_python = agent / "venv" / "bin" / "python"
    if not hermes_python.is_file():
        return {"compatible": False, "error": f"Hermes Python not found: {hermes_python}"}
    bridge_python_path = str(Path(__file__).resolve().parents[1])
    probe = """
import json
from model_tools import get_tool_definitions, handle_function_call
assert callable(handle_function_call)
names = sorted(
    item.get('function', {}).get('name')
    for item in (get_tool_definitions(quiet_mode=True) or [])
    if isinstance(item, dict) and item.get('type') == 'function' and item.get('function', {}).get('name')
)
print('__CODEX_HERMES_PROBE__' + json.dumps(names))
"""
    env = dict(os.environ)
    env["HERMES_QUIET"] = "1"
    env["HERMES_REDACT_SECRETS"] = "true"
    env["PYTHONPATH"] = bridge_python_path + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    try:
        result = subprocess.run(
            [str(hermes_python), "-c", probe],
            cwd=agent,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"compatible": False, "error": f"{type(exc).__name__}: {exc}"}
    marker = "__CODEX_HERMES_PROBE__"
    payload = next((line[len(marker):] for line in result.stdout.splitlines() if line.startswith(marker)), None)
    if result.returncode != 0 or payload is None:
        error = (result.stderr or result.stdout).strip().splitlines()
        return {"compatible": False, "error": error[-1] if error else f"probe exited {result.returncode}"}
    try:
        return {"compatible": True, "discovered_tools": json.loads(payload)}
    except json.JSONDecodeError as exc:
        return {"compatible": False, "error": f"invalid probe response: {exc}"}


def doctor(paths: BridgePaths) -> dict[str, Any]:
    codex_version = _command_version(["codex", "--version"])
    hermes_binary = paths.home / ".local" / "bin" / "hermes"
    hermes_version = _command_version([str(hermes_binary), "--version"]) if hermes_binary.exists() else None
    schema = inspect_schema(paths.hermes_state_db)
    adapter = hermes_adapter_probe(paths)
    config_path = paths.codex_home / "config.toml"
    config_text = config_path.read_text(encoding="utf-8", errors="replace") if config_path.is_file() else ""
    managed_config = "codex-hermes-mcp-bridge:begin" in config_text
    checks = {
        "codex": {"ok": bool(codex_version), "version": codex_version},
        "hermes": {"ok": paths.hermes_home.is_dir(), "version": hermes_version},
        "hermes_skills_read_only": {"ok": paths.hermes_skills.is_dir(), "path": str(paths.hermes_skills)},
        "session_schema": {"ok": bool(schema.get("compatible")), **schema},
        "optional_hermes_tool_adapter": {"ok": bool(adapter.get("compatible")), **adapter},
        "codex_config": {
            "ok": config_path.is_file() and managed_config,
            "path": str(config_path),
            "managed_block": managed_config,
        },
        "native_codex_skills_untouched": {
            "ok": True,
            "path": str(paths.codex_home / "skills"),
            "policy": "The bridge never writes or links this directory.",
        },
    }
    required = ("codex", "hermes", "hermes_skills_read_only", "session_schema", "codex_config")
    return {
        "healthy": all(checks[name]["ok"] for name in required),
        "checks": checks,
        "compatibility_policy": (
            "Unknown Hermes internals disable only the optional tool adapter. "
            "Core memory, Skill, checkpoint, and read-only session tools remain available."
        ),
    }
