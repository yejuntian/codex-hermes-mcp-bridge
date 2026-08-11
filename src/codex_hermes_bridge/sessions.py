from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .config import redact


REQUIRED_SESSION_COLUMNS = {"id", "source", "started_at"}
REQUIRED_MESSAGE_COLUMNS = {"id", "session_id", "role", "content", "timestamp"}


def _readonly(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"Hermes session database not found: {path}")
    db = sqlite3.connect(f"file:{quote(str(path))}?mode=ro", uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only = ON")
    return db


def inspect_schema(path: Path) -> dict[str, Any]:
    try:
        with _readonly(path) as db:
            session_columns = {row[1] for row in db.execute("PRAGMA table_info(sessions)")}
            message_columns = {row[1] for row in db.execute("PRAGMA table_info(messages)")}
    except (OSError, sqlite3.Error, FileNotFoundError) as exc:
        return {"compatible": False, "error": str(exc)}
    missing = {
        "sessions": sorted(REQUIRED_SESSION_COLUMNS - session_columns),
        "messages": sorted(REQUIRED_MESSAGE_COLUMNS - message_columns),
    }
    return {
        "compatible": not any(missing.values()),
        "missing": missing,
        "mode": "sqlite-read-only",
    }


def search(
    path: Path,
    query: str = "",
    session_id: str = "",
    limit: int = 8,
    context_chars: int = 240,
) -> dict[str, Any]:
    needle = (query or "").strip()
    selected_session = (session_id or "").strip()
    if not needle and not selected_session:
        raise ValueError("query or session_id is required")
    schema = inspect_schema(path)
    if not schema.get("compatible"):
        return {"count": 0, "matches": [], "compatibility_error": schema}
    row_limit = max(1, min(int(limit), 20))
    context = max(40, min(int(context_chars), 1000))
    sql = """
        SELECT m.id AS message_id, m.session_id, m.role, m.content, m.timestamp,
               s.title, s.display_name, s.source, s.cwd
          FROM messages m
          JOIN sessions s ON s.id = m.session_id
         WHERE m.role IN ('user', 'assistant')
           AND LENGTH(TRIM(COALESCE(m.content, ''))) > 0
           AND COALESCE(s.source, '') NOT IN ('kanban', 'subagent', 'tool')
    """
    params: list[Any] = []
    if needle:
        sql += " AND m.content LIKE ? ESCAPE '\\'"
        escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params.append(f"%{escaped}%")
    if selected_session:
        sql += " AND m.session_id = ?"
        params.append(selected_session)
    sql += " ORDER BY m.timestamp DESC LIMIT ?"
    params.append(row_limit)
    try:
        with _readonly(path) as db:
            rows = db.execute(sql, params).fetchall()
    except sqlite3.Error as exc:
        return {"count": 0, "matches": [], "compatibility_error": str(exc)}

    matches = []
    for row in reversed(rows):
        content = redact(row["content"] or "")
        index = content.casefold().find(needle.casefold()) if needle else 0
        index = max(0, index)
        left = max(0, index - context)
        right = min(len(content), index + max(1, len(needle)) + context)
        matches.append(
            {
                "session_id": row["session_id"],
                "message_id": row["message_id"],
                "title": row["title"] or row["display_name"],
                "source": row["source"],
                "cwd": row["cwd"],
                "role": row["role"],
                "timestamp": row["timestamp"],
                "context": content[left:right],
            }
        )
    return {
        "query": needle or None,
        "session_id": selected_session or None,
        "count": len(matches),
        "matches": matches,
        "privacy": "Only user/assistant text is read; reasoning, prompts, and tool payloads are excluded.",
    }
