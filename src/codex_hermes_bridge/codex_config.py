from __future__ import annotations

import json
import re
import shutil
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import BridgePaths, atomic_write_text


BEGIN = "# codex-hermes-mcp-bridge:begin (managed; do not edit inside)"
END = "# codex-hermes-mcp-bridge:end"
BLOCK_RE = re.compile(rf"(?ms)^\s*{re.escape(BEGIN)}\n.*?^\s*{re.escape(END)}\s*\n?")
HEADER_RE = re.compile(r"(?m)^\s*\[([^\]]+)\]\s*(?:#.*)?$")
OWNED_NAMES = ("codex-hermes-core", "codex-hermes-tools")


def _toml_string(value: str) -> str:
    return json.dumps(value)


def managed_block(bin_path: Path, tools_bin_path: Path | None = None) -> str:
    command = _toml_string(str(bin_path))
    tools_command = _toml_string(str(tools_bin_path or bin_path))
    return f"""{BEGIN}
[mcp_servers.codex-hermes-core]
command = {command}
args = ["core-mcp"]
startup_timeout_sec = 30
required = false
default_tools_approval_mode = "prompt"

[mcp_servers.codex-hermes-tools]
command = {tools_command}
args = []
startup_timeout_sec = 60
required = false
default_tools_approval_mode = "prompt"
{END}
"""


def _backup(path: Path) -> Path | None:
    if not path.exists():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.before-codex-hermes-bridge.{stamp}.bak")
    shutil.copy2(path, backup)
    return backup


def _remove_owned_tables(text: str, commands: dict[str, Path]) -> str:
    parsed = tomllib.loads(text) if text.strip() else {}
    servers = parsed.get("mcp_servers") if isinstance(parsed.get("mcp_servers"), dict) else {}
    for name, expected in commands.items():
        entry = servers.get(name) if isinstance(servers, dict) else None
        if entry is not None:
            actual = entry.get("command") if isinstance(entry, dict) else None
            if actual != str(expected):
                raise ValueError(
                    f"refusing to replace unowned mcp_servers.{name}: command is {actual!r}"
                )

    matches = list(HEADER_RE.finditer(text))
    remove_ranges = []
    roots = {f"mcp_servers.{name}" for name in commands}
    for index, match in enumerate(matches):
        header = match.group(1).strip()
        if not any(header == root or header.startswith(root + ".") for root in roots):
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        remove_ranges.append((match.start(), end))
    for start, end in reversed(remove_ranges):
        text = text[:start] + text[end:]
    text = re.sub(rf"(?m)^\s*(?:{re.escape(BEGIN)}|{re.escape(END)})\s*\n?", "", text)
    return text


def install(
    paths: BridgePaths,
    bin_path: Path,
    dry_run: bool = False,
    tools_bin_path: Path | None = None,
) -> dict[str, Any]:
    config_path = paths.codex_home / "config.toml"
    existing = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    if BEGIN in existing and END not in existing:
        raise ValueError("Codex config contains an incomplete bridge ownership marker")
    expected_tools = tools_bin_path or bin_path
    stripped = BLOCK_RE.sub("", existing)
    stripped = _remove_owned_tables(
        stripped,
        {"codex-hermes-core": bin_path, "codex-hermes-tools": expected_tools},
    ).rstrip()
    updated = stripped + ("\n\n" if stripped else "") + managed_block(bin_path, tools_bin_path)
    tomllib.loads(updated)
    if dry_run:
        return {"status": "dry-run", "path": str(config_path), "changed": updated != existing}
    backup = _backup(config_path)
    atomic_write_text(config_path, updated, mode=0o600)
    return {"status": "installed", "path": str(config_path), "backup": str(backup) if backup else None}


def uninstall(
    paths: BridgePaths,
    dry_run: bool = False,
    bin_path: Path | None = None,
    tools_bin_path: Path | None = None,
) -> dict[str, Any]:
    config_path = paths.codex_home / "config.toml"
    if not config_path.exists():
        return {"status": "unchanged", "reason": "config missing", "path": str(config_path)}
    existing = config_path.read_text(encoding="utf-8")
    core_command = bin_path or paths.home / ".local" / "bin" / "codex-hermes-bridge"
    tools_command = tools_bin_path or paths.home / ".local" / "bin" / "codex-hermes-tools"
    parsed = tomllib.loads(existing)
    servers = parsed.get("mcp_servers") if isinstance(parsed.get("mcp_servers"), dict) else {}
    has_owned_entry = any(name in servers for name in OWNED_NAMES)
    has_marker = BEGIN in existing or END in existing
    if not has_owned_entry and not has_marker:
        return {"status": "unchanged", "reason": "managed entries missing", "path": str(config_path)}
    updated = BLOCK_RE.sub("", existing)
    updated = _remove_owned_tables(
        updated,
        {"codex-hermes-core": core_command, "codex-hermes-tools": tools_command},
    ).rstrip() + "\n"
    tomllib.loads(updated)
    if dry_run:
        return {"status": "dry-run", "path": str(config_path), "changed": True}
    backup = _backup(config_path)
    atomic_write_text(config_path, updated, mode=0o600)
    return {
        "status": "removed",
        "path": str(config_path),
        "backup": str(backup) if backup else None,
        "data_preserved": str(paths.data_dir),
    }
