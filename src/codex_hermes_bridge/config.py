from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class BridgePaths:
    home: Path
    hermes_home: Path
    codex_home: Path
    data_dir: Path

    @classmethod
    def from_env(cls) -> "BridgePaths":
        home = Path(os.environ.get("HOME") or Path.home()).expanduser()
        xdg_data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
        data_dir = Path(
            os.environ.get("CODEX_HERMES_BRIDGE_DATA")
            or xdg_data / "codex-hermes-mcp-bridge"
        ).expanduser()
        return cls(
            home=home,
            hermes_home=Path(os.environ.get("HERMES_HOME") or home / ".hermes").expanduser(),
            codex_home=Path(os.environ.get("CODEX_HOME") or home / ".codex").expanduser(),
            data_dir=data_dir,
        )

    @property
    def bridge_memories(self) -> Path:
        return self.data_dir / "memories"

    @property
    def bridge_skills(self) -> Path:
        return self.data_dir / "skills"

    @property
    def proposals(self) -> Path:
        return self.data_dir / "proposals"

    @property
    def checkpoints(self) -> Path:
        return self.data_dir / "checkpoints"

    @property
    def hermes_skills(self) -> Path:
        return self.hermes_home / "skills"

    @property
    def hermes_memories(self) -> Path:
        return self.hermes_home / "memories"

    @property
    def hermes_agent(self) -> Path:
        return self.hermes_home / "hermes-agent"

    @property
    def hermes_state_db(self) -> Path:
        return self.hermes_home / "state.db"


SECRET_PATTERNS = (
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(
        r"(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|password|secret|private[_-]?key)\b"
        r"\s*[:=]\s*[^\s,;]+"
    ),
    re.compile(r"\b(?:sk|pk)-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"-----BEGIN [^-]+-----.*?-----END [^-]+-----", re.DOTALL),
)


def contains_secret(value: str) -> bool:
    return any(pattern.search(value or "") for pattern in SECRET_PATTERNS)


def redact(value: str) -> str:
    text = value or ""
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return "".join(ch for ch in text if ch in "\n\t" or ord(ch) >= 32)


def atomic_write_text(path: Path, content: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default
