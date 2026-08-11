from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import BridgePaths, atomic_write_json, contains_secret, read_json, redact


def _project(project_path: str) -> Path:
    raw = Path(project_path or "").expanduser()
    if not raw.is_absolute():
        raise ValueError("project_path must be absolute")
    resolved = raw.resolve()
    if not resolved.is_dir():
        raise ValueError(f"project_path is not a directory: {resolved}")
    value = str(resolved)
    if value == "/" or value.startswith(("/tmp/", "/private/tmp/", "/var/folders/")):
        raise ValueError("temporary or broad directories cannot receive durable checkpoints")
    return resolved


def _file(paths: BridgePaths, project: Path) -> Path:
    digest = hashlib.sha256(str(project).encode("utf-8")).hexdigest()[:24]
    return paths.checkpoints / f"{digest}.json"


def save(paths: BridgePaths, project_path: str, message: str, topic: str = "general") -> dict[str, Any]:
    project = _project(project_path)
    body = (message or "").strip()
    selected_topic = (topic or "general").strip()[:120]
    if not body:
        raise ValueError("message is required")
    if contains_secret(body):
        raise ValueError("checkpoint rejected: content resembles a credential or private key")
    path = _file(paths, project)
    document = read_json(path, {"project_path": str(project), "items": []})
    if document.get("project_path") != str(project):
        raise ValueError("checkpoint identity collision")
    items = document.get("items") if isinstance(document.get("items"), list) else []
    if items and items[-1].get("topic") == selected_topic and items[-1].get("message") == body:
        return {"status": "unchanged", "reason": "duplicate", "path": str(path)}
    item = {
        "id": f"cp_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}",
        "topic": selected_topic,
        "message": body,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    document = {"project_path": str(project), "items": [*items[-49:], item]}
    atomic_write_json(path, document)
    return {
        "status": "saved",
        "checkpoint": item,
        "path": str(path),
        "ownership": "bridge",
    }


def read(paths: BridgePaths, project_path: str, topic: str = "general", limit: int = 5) -> dict[str, Any]:
    project = _project(project_path)
    path = _file(paths, project)
    document = read_json(path, {"project_path": str(project), "items": []})
    selected_topic = (topic or "general").strip()
    items = [
        item for item in document.get("items", [])
        if selected_topic == "all" or item.get("topic") == selected_topic
    ]
    return {
        "project_path": str(project),
        "topic": selected_topic,
        "count": min(len(items), max(1, min(int(limit), 20))),
        "items": [
            {**item, "message": redact(str(item.get("message") or ""))}
            for item in items[-max(1, min(int(limit), 20)):]
        ],
        "ownership": "bridge",
    }
