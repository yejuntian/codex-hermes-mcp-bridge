from __future__ import annotations

import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import BridgePaths, atomic_write_json, atomic_write_text, contains_secret, read_json, redact


NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _frontmatter(content: str) -> tuple[str | None, str]:
    if not content.startswith("---\n"):
        return None, ""
    end = content.find("\n---\n", 4)
    if end < 0:
        return None, ""
    header = content[4:end]
    name_match = re.search(r"(?m)^name:\s*['\"]?([^'\"\s]+)", header)
    description_match = re.search(r"(?m)^description:\s*(.+)$", header)
    return (
        name_match.group(1).strip() if name_match else None,
        description_match.group(1).strip().strip("'\"") if description_match else "",
    )


def _validate_name(name: str) -> str:
    value = (name or "").strip()
    if not NAME_RE.fullmatch(value):
        raise ValueError("skill name must match ^[a-z0-9][a-z0-9-]{0,63}$")
    return value


def _bridge_target(paths: BridgePaths, name: str) -> Path:
    root = paths.bridge_skills.resolve()
    parent = root / _validate_name(name)
    if parent.is_symlink():
        raise ValueError("bridge Skill directory may not be a symbolic link")
    resolved_parent = parent.resolve()
    if root not in resolved_parent.parents:
        raise ValueError("bridge Skill path escapes bridge-owned storage")
    return resolved_parent / "SKILL.md"


def _skill_records(root: Path, source: str) -> list[dict[str, Any]]:
    records = []
    if not root.is_dir():
        return records
    for path in sorted(root.rglob("SKILL.md")):
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        if any(part.startswith(".") for part in relative.parts):
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        frontmatter_name, description = _frontmatter(content)
        name = frontmatter_name or path.parent.name
        records.append(
            {
                "id": f"{source}:{name}",
                "name": name,
                "description": description,
                "source": source,
                "ownership": "bridge" if source == "bridge" else "hermes-read-only",
                "path": str(path),
            }
        )
    return records


def catalog(paths: BridgePaths, query: str = "", source: str = "all") -> dict[str, Any]:
    normalized_source = (source or "all").strip().lower()
    if normalized_source not in {"all", "bridge", "hermes"}:
        raise ValueError("source must be all, bridge, or hermes")
    records = []
    if normalized_source in {"all", "bridge"}:
        records.extend(_skill_records(paths.bridge_skills, "bridge"))
    if normalized_source in {"all", "hermes"}:
        records.extend(_skill_records(paths.hermes_skills, "hermes"))
    needle = (query or "").casefold().strip()
    if needle:
        records = [
            item
            for item in records
            if needle in item["name"].casefold() or needle in item["description"].casefold()
        ]
    return {
        "count": len(records),
        "skills": records,
        "boundary": "Hermes Skills are read-only; approved Codex proposals live in bridge-owned storage.",
    }


def _resolve_skill(paths: BridgePaths, identifier: str) -> tuple[str, Path]:
    raw = (identifier or "").strip()
    if ":" in raw:
        source, name = raw.split(":", 1)
    else:
        source, name = "", raw
    _validate_name(name)
    candidates = []
    if source in {"", "bridge"}:
        candidates.extend(("bridge", Path(item["path"])) for item in _skill_records(paths.bridge_skills, "bridge") if item["name"] == name)
    if source in {"", "hermes"}:
        candidates.extend(("hermes", Path(item["path"])) for item in _skill_records(paths.hermes_skills, "hermes") if item["name"] == name)
    if not candidates:
        raise FileNotFoundError(f"skill not found: {identifier}")
    if not source and len(candidates) > 1:
        raise ValueError(f"skill name is ambiguous; use bridge:{name} or hermes:{name}")
    return candidates[0]


def view(paths: BridgePaths, identifier: str, file_path: str = "SKILL.md", max_chars: int = 50000) -> dict[str, Any]:
    source, skill_md = _resolve_skill(paths, identifier)
    source_root = (paths.bridge_skills if source == "bridge" else paths.hermes_skills).resolve()
    resolved_skill_md = skill_md.resolve()
    if source_root not in resolved_skill_md.parents:
        raise ValueError("selected Skill resolves outside its declared source root")
    skill_dir = resolved_skill_md.parent
    relative = Path(file_path or "SKILL.md")
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("file_path must stay inside the selected Skill directory")
    target = (skill_dir / relative).resolve()
    if target != skill_dir and skill_dir not in target.parents:
        raise ValueError("file_path escapes the selected Skill directory")
    if not target.is_file():
        raise FileNotFoundError(f"skill file not found: {file_path}")
    limit = max(100, min(int(max_chars), 100000))
    return {
        "identifier": identifier,
        "source": source,
        "ownership": "bridge" if source == "bridge" else "hermes-read-only",
        "path": str(target),
        "content": redact(target.read_text(encoding="utf-8", errors="replace")[:limit]),
    }


def _proposal_path(paths: BridgePaths, proposal_id: str) -> Path:
    if not re.fullmatch(r"sp_[0-9a-f]{16}", proposal_id or ""):
        raise ValueError("invalid proposal id")
    return paths.proposals / f"{proposal_id}.json"


def propose(
    paths: BridgePaths,
    action: str,
    name: str,
    summary: str,
    content: str = "",
    old_text: str = "",
    new_text: str = "",
) -> dict[str, Any]:
    normalized_action = (action or "").strip().lower()
    if normalized_action not in {"create", "patch", "delete"}:
        raise ValueError("action must be create, patch, or delete")
    skill_name = _validate_name(name)
    rationale = (summary or "").strip()
    if len(rationale) < 12:
        raise ValueError("summary must explain reusable evidence and be at least 12 characters")
    if contains_secret("\n".join((rationale, content, old_text, new_text))):
        raise ValueError("proposal rejected: content resembles a credential or private key")

    bridge_skill = _bridge_target(paths, skill_name)
    hermes_matches = [item for item in _skill_records(paths.hermes_skills, "hermes") if item["name"] == skill_name]
    if normalized_action == "create":
        if bridge_skill.exists() or hermes_matches:
            raise ValueError("a Skill with this name already exists; inspect it before proposing a distinct name")
        if not content.strip():
            raise ValueError("content is required for create")
        frontmatter_name, description = _frontmatter(content.strip() + "\n")
        if frontmatter_name != skill_name or not description:
            raise ValueError("content must contain SKILL.md frontmatter with matching name and a description")
    else:
        if not bridge_skill.is_file():
            raise ValueError("patch/delete may target only a bridge-owned Skill; Hermes Skills are read-only")
        if normalized_action == "patch":
            if not old_text or not new_text:
                raise ValueError("old_text and new_text are required for patch")
            existing = bridge_skill.read_text(encoding="utf-8", errors="replace")
            occurrences = existing.count(old_text)
            if occurrences != 1:
                raise ValueError(f"patch requires exactly one old_text match; found {occurrences}")

    paths.proposals.mkdir(parents=True, exist_ok=True)
    proposal_id = "sp_" + uuid.uuid4().hex[:16]
    record = {
        "id": proposal_id,
        "state": "pending",
        "action": normalized_action,
        "name": skill_name,
        "summary": rationale,
        "content": content,
        "old_text": old_text,
        "new_text": new_text,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "approved_at": None,
        "review_note": None,
    }
    atomic_write_json(_proposal_path(paths, proposal_id), record)
    return {
        "id": proposal_id,
        "state": "pending",
        "action": normalized_action,
        "name": skill_name,
        "next": f"Run codex-hermes-bridge proposal show {proposal_id}, then approve or reject it locally.",
        "may_self_approve": False,
    }


def list_proposals(paths: BridgePaths, state: str = "pending") -> list[dict[str, Any]]:
    records = []
    for path in sorted(paths.proposals.glob("sp_*.json")):
        record = read_json(path, {})
        if isinstance(record, dict) and (state == "all" or record.get("state") == state):
            records.append(record)
    return records


def get_proposal(paths: BridgePaths, proposal_id: str) -> dict[str, Any]:
    record = read_json(_proposal_path(paths, proposal_id), {})
    if not record:
        raise FileNotFoundError(f"proposal not found: {proposal_id}")
    return record


def review(paths: BridgePaths, proposal_id: str, decision: str, note: str = "") -> dict[str, Any]:
    record = get_proposal(paths, proposal_id)
    if record.get("state") != "pending":
        raise ValueError(f"proposal is already {record.get('state')}")
    normalized_decision = (decision or "").strip().lower()
    if normalized_decision not in {"approve", "reject"}:
        raise ValueError("decision must be approve or reject")

    name = _validate_name(str(record["name"]))
    target = _bridge_target(paths, name)
    if normalized_decision == "approve":
        action = record["action"]
        if action == "create":
            if target.exists():
                raise ValueError("approval stopped: target Skill now exists")
            atomic_write_text(target, str(record["content"]).rstrip() + "\n")
        elif action == "patch":
            if not target.is_file():
                raise ValueError("approval stopped: target Skill no longer exists")
            existing = target.read_text(encoding="utf-8", errors="replace")
            old_text = str(record["old_text"])
            if existing.count(old_text) != 1:
                raise ValueError("approval stopped: target changed since proposal creation")
            atomic_write_text(target, existing.replace(old_text, str(record["new_text"]), 1))
        else:
            if not target.is_file():
                raise ValueError("approval stopped: target Skill no longer exists")
            archive = paths.data_dir / "archive" / "skills" / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{name}"
            archive.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(target.parent), str(archive))

    record["state"] = "approved" if normalized_decision == "approve" else "rejected"
    record["approved_at"] = datetime.now(timezone.utc).isoformat()
    record["review_note"] = note.strip() or None
    atomic_write_json(_proposal_path(paths, proposal_id), record)
    return {
        "id": proposal_id,
        "state": record["state"],
        "action": record["action"],
        "name": name,
        "target": str(target),
        "isolation": "Only bridge-owned Skill storage was changed.",
    }


def health(paths: BridgePaths) -> dict[str, Any]:
    bridge = _skill_records(paths.bridge_skills, "bridge")
    hermes = _skill_records(paths.hermes_skills, "hermes")
    pending = list_proposals(paths, "pending")
    names: dict[str, list[str]] = {}
    for item in [*bridge, *hermes]:
        names.setdefault(item["name"], []).append(item["source"])
    return {
        "bridge_skills": len(bridge),
        "hermes_skills_read_only": len(hermes),
        "pending_proposals": len(pending),
        "name_conflicts": {name: sources for name, sources in names.items() if len(sources) > 1},
        "approval_boundary": "MCP can stage proposals but cannot approve, reject, patch, or delete a Skill.",
    }
