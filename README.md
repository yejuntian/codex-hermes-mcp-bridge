# Codex Hermes MCP Bridge

This repository gives local Codex clients selected Hermes-style long-term
context and optional Hermes tools without modifying either product's source or
native Skill directory.

## Isolation contract

- Codex connects only through two local stdio MCP registrations.
- Core writes go to `~/.local/share/codex-hermes-mcp-bridge`.
- `~/.hermes/memories`, `~/.hermes/state.db`, and `~/.hermes/skills` are read-only.
- `~/.codex/skills` and `~/.agents/skills` are never written or linked.
- Skill proposals can be created over MCP, but approval is local CLI-only.
- The optional Hermes tool adapter may use Hermes runtime APIs, but never edits
  the Hermes checkout. An incompatible update disables only that adapter.
- Uninstall removes only ownership-marked bridge code and MCP configuration;
  bridge data, Hermes data, and Codex data remain.

Absolute compatibility with unknown future releases cannot be guaranteed. The
enforced guarantee is narrower and testable: incompatibility fails closed,
does not corrupt data, and does not make Codex's native task loop required on
the bridge.

## Capabilities

The independent core MCP server provides:

- bridge-owned durable user and project memory;
- read-only recall from existing Hermes memory and user/assistant sessions;
- bridge-owned per-project checkpoints;
- read-only discovery and loading of Hermes Skills;
- isolated bridge Skills with create/patch/archive proposals;
- human-only Skill approval and rejection;
- bounded evolution recommendations and a compatibility doctor.

The optional adapter provides available Hermes web, browser, vision, image,
speech, and Kanban tools. Codex config marks this server non-required and
approval-gates all its tools.

## Install

Prerequisites: Python 3.11+, Codex, and a local Hermes installation. From a
clone of this repository:

```bash
git clone https://github.com/yejuntian/codex-hermes-mcp-bridge.git
cd codex-hermes-mcp-bridge
./scripts/install.sh
```

The installer creates an isolated virtual environment at
`~/.local/lib/codex-hermes-mcp-bridge`, adds one owned launcher under
`~/.local/bin`, adds a separate optional-adapter launcher, backs up
`~/.codex/config.toml`, and appends an ownership-marked MCP block. If the
configured package index has no MCP SDK, the installer copies a dependency
snapshot from the existing Hermes venv into the isolated core venv. The
optional adapter runs with Hermes' runtime without installing into or editing
that runtime. Restart Codex after installation.

Verify:

```bash
codex-hermes-bridge doctor
codex mcp list
```

## Skill approval

Codex can stage a candidate through `skill_propose`, but cannot approve it.
Review the exact payload locally:

```bash
codex-hermes-bridge proposal list
codex-hermes-bridge proposal show sp_0123456789abcdef
codex-hermes-bridge proposal approve sp_0123456789abcdef
```

Rejected candidates stay as audit records. Delete proposals archive a
bridge-owned Skill instead of permanently deleting it. Hermes Skills cannot be
patched or deleted through this bridge.

## Update and uninstall

Pull or check out the desired repository revision, then run:

```bash
./scripts/update.sh
```

The update replaces only the bridge environment and its owned MCP block. Run
`codex-hermes-bridge doctor` after any Hermes or Codex update.

```bash
./scripts/uninstall.sh
```

Uninstall preserves `~/.local/share/codex-hermes-mcp-bridge`. Remove that data
separately only if you intentionally want to erase bridge memory and Skills.

See [architecture](docs/architecture.md), [compatibility policy](docs/compatibility.md),
and [migration notes](docs/migration.md).
