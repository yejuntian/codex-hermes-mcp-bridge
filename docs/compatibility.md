# Compatibility policy

## Stable boundary

- MCP transport: stdio.
- Codex config: `mcp_servers` entries documented by OpenAI.
- Hermes Skills: read-only `SKILL.md` files discovered under `HERMES_HOME/skills`.
- Hermes history: read-only SQLite with schema introspection.
- Bridge state: private versioned directory outside both products.

## Unstable boundary

The optional tool adapter currently discovers `get_tool_definitions` and
`handle_function_call` from Hermes `model_tools`. These are runtime internals.
The bridge probes them on startup and skips absent tool definitions. If the
entry points disappear, `codex-hermes-tools` exposes status only; it does not
attempt an automatic rewrite or modify Hermes.

Run the doctor before and after updating either product. A future release is
supported only after the doctor and protocol tests pass. "Safe" means no data
or native configuration damage, not that every unknown future tool remains
available.

Codex 0.139.0 accepts `auto`, `prompt`, and `approve` for MCP approval mode,
while newer official documentation also lists `writes`. The generated config
uses the conservative cross-version value `prompt` for both bridge servers.

## Verified baseline

- Codex CLI: 0.139.0
- Hermes Agent: 0.20.0 (2026.8.3)
- Python: 3.11
- MCP SDK: 1.28.1
