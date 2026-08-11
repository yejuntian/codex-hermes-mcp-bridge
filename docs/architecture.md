# Architecture

```text
Codex desktop / CLI / IDE
  |
  +-- stdio MCP: codex-hermes-core (required=false)
  |     +-- bridge memory, checkpoints, proposals, approved Skills (read/write)
  |     +-- Hermes memory, sessions, Skills (read-only)
  |
  +-- stdio MCP: codex-hermes-tools (required=false, prompt approval)
        +-- runtime discovery of selected Hermes tools
        +-- compatibility failure returns adapter status only
```

The core server does not import Hermes Python modules. It accesses explicit
files with bounded reads, opens the session database with SQLite `mode=ro` and
`PRAGMA query_only`, and writes only bridge-owned data with atomic replacement.

The optional adapter is the only runtime coupling. It discovers tool schemas
from the installed Hermes runtime instead of copying schemas. Missing modules
or tools are handled as a compatibility result, not by patching Hermes.

Codex configuration is additive and enclosed by ownership markers. Updating or
uninstalling the bridge replaces/removes only that marked block. Both MCP
servers set `required=false`, so a bridge failure cannot block native Codex
startup.
