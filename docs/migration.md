# Migration from the local prototype

The earlier prototype registered `hermes-memory` and `hermes-tools` launchers
and added `skill_manage` to the Hermes checkout's
`agent/transports/hermes_tools_mcp_server.py`.

Migration is complete only when all of the following are true:

1. The bridge tests and both MCP handshakes pass.
2. Codex points to `codex-hermes-core` and `codex-hermes-tools`.
3. Legacy MCP entries are absent.
4. The Hermes checkout has no bridge-specific source diff.
5. Codex native Skill directories contain no bridge links.
6. Existing Hermes memory, sessions, Projects, Boards, and Skills remain.

Prototype memory is not copied into the repository. The core server continues
to read Hermes memory as a legacy read-only source. New writes use bridge-owned
storage. This prevents GitHub publication from including personal data.
