from __future__ import annotations

import json
from typing import Any

from . import checkpoints, memory, sessions, skills
from .compatibility import doctor
from .config import BridgePaths, redact


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def build_server():
    from mcp.server.fastmcp import FastMCP

    paths = BridgePaths.from_env()
    mcp = FastMCP(
        "codex-hermes-core",
        instructions=(
            "Isolated long-term context for Codex. At the start of substantial code, configuration, "
            "diagnosis, or project work, call hermes_task_context with scoped terms. Before finishing "
            "such verified work, call hermes_evolution_review; skip both for greetings and simple "
            "context-free questions. Codex writes only bridge-owned memory, checkpoints, proposals, "
            "and approved Skills. Hermes memory, sessions, and Skills are read-only. Search before "
            "writing. Stage a Skill proposal only after verified repeated success or an explicit user "
            "request. MCP cannot approve a Skill; human CLI review is mandatory. Never store credentials."
        ),
    )

    @mcp.tool()
    def hermes_memory_status() -> str:
        """Show bridge-owned memory and read-only Hermes memory status."""
        return _json(memory.status(paths))

    @mcp.tool()
    def hermes_memory_read(source: str = "all", max_chars: int = 20000) -> str:
        """Read bridge memory and optionally legacy Hermes memory without modifying Hermes."""
        try:
            return _json(memory.read(paths, source, max_chars))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def hermes_memory_search(
        query: str,
        source: str = "all",
        max_matches: int = 20,
        context_chars: int = 160,
    ) -> str:
        """Search bridge and read-only Hermes memory for stable preferences or facts."""
        try:
            return _json(memory.search(paths, query, source, max_matches, context_chars))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def hermes_memory_write(
        action: str,
        target: str,
        content: str,
        old_text: str | None = None,
    ) -> str:
        """Append or exactly replace bridge-owned memory; Hermes memory is never writable.

        Use target=user for stable user preferences or target=memory for durable facts.
        Search first and do not write secrets, raw logs, or temporary task state.
        """
        try:
            return _json(memory.write(paths, action, target, content, old_text))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def hermes_session_search(
        query: str = "",
        session_id: str = "",
        limit: int = 8,
        context_chars: int = 240,
    ) -> str:
        """Search only user/assistant text in the Hermes session database using read-only SQLite."""
        try:
            return _json(sessions.search(paths.hermes_state_db, query, session_id, limit, context_chars))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def skills_list(query: str = "", source: str = "all") -> str:
        """List bridge-owned Skills and read-only Hermes Skills using progressive disclosure."""
        try:
            return _json(skills.catalog(paths, query, source))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def skill_view(name: str, file_path: str = "SKILL.md", max_chars: int = 50000) -> str:
        """Read a Skill file. Prefix names with bridge: or hermes: when ambiguous."""
        try:
            return _json(skills.view(paths, name, file_path, max_chars))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def skill_propose(
        action: str,
        name: str,
        summary: str,
        content: str = "",
        old_text: str = "",
        new_text: str = "",
    ) -> str:
        """Stage a create, patch, or delete proposal for a bridge-owned Skill.

        This tool cannot approve its own proposal. Creation requires a complete SKILL.md.
        Patch and delete are limited to bridge-owned Skills; Hermes Skills stay read-only.
        """
        try:
            return _json(skills.propose(paths, action, name, summary, content, old_text, new_text))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def hermes_skill_health() -> str:
        """Audit Skill counts, pending proposals, ownership boundaries, and name conflicts."""
        try:
            return _json(skills.health(paths))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def hermes_project_checkpoint_save(project_path: str, message: str, topic: str = "general") -> str:
        """Save a deduplicated project checkpoint in bridge-owned storage."""
        try:
            return _json(checkpoints.save(paths, project_path, message, topic))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def hermes_project_checkpoint_read(project_path: str, topic: str = "general", limit: int = 5) -> str:
        """Read recent bridge-owned project checkpoints."""
        try:
            return _json(checkpoints.read(paths, project_path, topic, limit))
        except Exception as exc:
            return _json({"error": str(exc)})

    @mcp.tool()
    def hermes_task_context(query: str, project_path: str = "", max_matches: int = 8) -> str:
        """Load bounded memory, history, and optional project checkpoint context before substantial work."""
        result: dict[str, Any] = {"query": query, "memory": {}, "sessions": {}, "checkpoints": None}
        try:
            result["memory"] = memory.search(paths, query, "all", max_matches, 200)
        except Exception as exc:
            result["memory"] = {"error": str(exc)}
        try:
            result["sessions"] = sessions.search(paths.hermes_state_db, query, "", max_matches, 200)
        except Exception as exc:
            result["sessions"] = {"error": str(exc)}
        if project_path:
            try:
                result["checkpoints"] = checkpoints.read(paths, project_path, "all", 5)
            except Exception as exc:
                result["checkpoints"] = {"error": str(exc)}
        result["boundary"] = "Context is evidence for recovery, not a substitute for current verification."
        return _json(result)

    @mcp.tool()
    def hermes_evolution_review(
        verified: bool,
        persistent_changes: bool = False,
        reusable_lesson: str = "",
        stable_preference: str = "",
        repeated_successes: int = 0,
        tool_calls: int = 0,
        user_requested_skill: bool = False,
    ) -> str:
        """Recommend bounded memory, checkpoint, or Skill-candidate actions after verified work."""
        actions = []
        if verified and stable_preference.strip():
            actions.append(
                {
                    "type": "memory_candidate",
                    "content": redact(stable_preference.strip())[:500],
                    "next": "Search memory first; write only if stable and non-duplicative.",
                }
            )
        threshold = bool(user_requested_skill) or max(0, int(repeated_successes)) >= 2 or max(0, int(tool_calls)) >= 5
        if verified and reusable_lesson.strip() and threshold:
            actions.append(
                {
                    "type": "skill_candidate",
                    "lesson": redact(reusable_lesson.strip())[:1000],
                    "next": "Inspect existing Skills, then stage with skill_propose. Human CLI approval is mandatory.",
                }
            )
        if verified and persistent_changes:
            actions.append(
                {
                    "type": "checkpoint_candidate",
                    "next": "Save one deduplicated checkpoint only for a durable project change.",
                }
            )
        return _json(
            {
                "verified": bool(verified),
                "actions": actions,
                "may_self_approve_skill": False,
                "ordinary_questions_create_checkpoints": False,
            }
        )

    @mcp.tool()
    def hermes_bridge_doctor() -> str:
        """Report isolation, compatibility, schema, and optional Hermes adapter health."""
        return _json(doctor(paths))

    return mcp


def run() -> None:
    build_server().run()
