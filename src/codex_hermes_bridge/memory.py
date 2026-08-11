from __future__ import annotations

import fcntl
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import BridgePaths, atomic_write_text, contains_secret, redact


SOURCE_NAMES = (
    "bridge_user",
    "bridge_memory",
    "hermes_user",
    "hermes_memory",
)


def memory_files(paths: BridgePaths) -> dict[str, Path]:
    return {
        "bridge_user": paths.bridge_memories / "USER.md",
        "bridge_memory": paths.bridge_memories / "MEMORY.md",
        "hermes_user": paths.hermes_memories / "USER.md",
        "hermes_memory": paths.hermes_memories / "MEMORY.md",
    }


def _sources(source: str) -> list[str]:
    normalized = (source or "all").strip().lower()
    if normalized == "all":
        return list(SOURCE_NAMES)
    aliases = {
        "user": "bridge_user",
        "memory": "bridge_memory",
        "bridge": None,
        "hermes": None,
    }
    if normalized == "bridge":
        return ["bridge_user", "bridge_memory"]
    if normalized == "hermes":
        return ["hermes_user", "hermes_memory"]
    normalized = aliases.get(normalized, normalized)
    if normalized not in SOURCE_NAMES:
        raise ValueError(f"source must be one of: all, bridge, hermes, {', '.join(SOURCE_NAMES)}")
    return [normalized]


def status(paths: BridgePaths) -> dict[str, Any]:
    items = []
    for source, path in memory_files(paths).items():
        exists = path.is_file()
        stat = path.stat() if exists else None
        items.append(
            {
                "source": source,
                "ownership": "bridge" if source.startswith("bridge_") else "hermes-read-only",
                "path": str(path),
                "exists": exists,
                "bytes": stat.st_size if stat else 0,
                "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat() if stat else None,
            }
        )
    return {
        "bridge_data": str(paths.data_dir),
        "hermes_home": str(paths.hermes_home),
        "files": items,
        "write_boundary": "Codex writes only bridge-owned memory; Hermes memory is read-only.",
    }


def read(paths: BridgePaths, source: str = "all", max_chars: int = 20000) -> dict[str, Any]:
    limit = max(100, min(int(max_chars), 100000))
    result: dict[str, Any] = {}
    files = memory_files(paths)
    for name in _sources(source):
        path = files[name]
        try:
            content = redact(path.read_text(encoding="utf-8", errors="replace")[:limit])
        except OSError:
            content = ""
        result[name] = {
            "ownership": "bridge" if name.startswith("bridge_") else "hermes-read-only",
            "path": str(path),
            "content": content,
        }
    return result


def search(
    paths: BridgePaths,
    query: str,
    source: str = "all",
    max_matches: int = 20,
    context_chars: int = 160,
) -> dict[str, Any]:
    needle = (query or "").strip()
    if not needle:
        raise ValueError("query is required")
    count_limit = max(1, min(int(max_matches), 100))
    context = max(40, min(int(context_chars), 1000))
    matches = []
    for name, item in read(paths, source, 100000).items():
        content = item["content"]
        start = 0
        folded = content.casefold()
        target = needle.casefold()
        while len(matches) < count_limit:
            index = folded.find(target, start)
            if index < 0:
                break
            left = max(0, index - context)
            right = min(len(content), index + len(needle) + context)
            matches.append({"source": name, "context": content[left:right]})
            start = index + max(1, len(needle))
        if len(matches) >= count_limit:
            break
    return {"query": needle, "count": len(matches), "matches": matches}


def write(
    paths: BridgePaths,
    action: str,
    target: str,
    content: str,
    old_text: str | None = None,
) -> dict[str, Any]:
    normalized_target = (target or "").strip().lower()
    aliases = {"user": "bridge_user", "memory": "bridge_memory"}
    normalized_target = aliases.get(normalized_target, normalized_target)
    if normalized_target not in {"bridge_user", "bridge_memory"}:
        raise ValueError("target must be user, memory, bridge_user, or bridge_memory")
    if contains_secret(content or "") or contains_secret(old_text or ""):
        raise ValueError("write rejected: content resembles a credential or private key")

    normalized_action = (action or "append").strip().lower()
    if normalized_action not in {"append", "replace"}:
        raise ValueError("action must be append or replace")
    value = (content or "").strip()
    if not value:
        raise ValueError("content is required")

    path = memory_files(paths)[normalized_target]
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".lock")
    with lock_path.open("a+", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        existing = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        if normalized_action == "append":
            if value.casefold() in existing.casefold():
                return {"status": "unchanged", "reason": "duplicate", "path": str(path)}
            updated = existing.rstrip() + ("\n\n" if existing.strip() else "") + value + "\n"
        else:
            expected = old_text or ""
            if not expected:
                raise ValueError("old_text is required for replace")
            occurrences = existing.count(expected)
            if occurrences != 1:
                raise ValueError(f"replace requires exactly one old_text match; found {occurrences}")
            updated = existing.replace(expected, value, 1)
        if len(updated) > 100000:
            raise ValueError("write rejected: bridge memory limit is 100000 characters per file")
        atomic_write_text(path, updated)

    return {
        "status": "written",
        "action": normalized_action,
        "target": normalized_target,
        "path": str(path),
        "written_at": datetime.now(timezone.utc).isoformat(),
        "isolation": "No Hermes or Codex native file was modified.",
    }
