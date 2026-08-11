#!/usr/bin/env bash
set -euo pipefail

BRIDGE_SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BRIDGE_REPO_ROOT="$(dirname -- "$BRIDGE_SCRIPT_DIR")"
BRIDGE_INSTALL_ROOT="${CODEX_HERMES_BRIDGE_INSTALL_ROOT:-$HOME/.local/lib/codex-hermes-mcp-bridge}"
BRIDGE_BIN_DIR="${CODEX_HERMES_BRIDGE_BIN_DIR:-$HOME/.local/bin}"
BRIDGE_HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
BRIDGE_HERMES_PYTHON="$BRIDGE_HERMES_HOME/hermes-agent/venv/bin/python"
BRIDGE_PYTHON="${CODEX_HERMES_BRIDGE_PYTHON:-python3}"
BRIDGE_WRAPPER="$BRIDGE_BIN_DIR/codex-hermes-bridge"
BRIDGE_TOOLS_WRAPPER="$BRIDGE_BIN_DIR/codex-hermes-tools"

if ! "$BRIDGE_PYTHON" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' 2>/dev/null; then
  if [ -x "$BRIDGE_HERMES_PYTHON" ]; then
    BRIDGE_PYTHON="$BRIDGE_HERMES_PYTHON"
  else
    echo "Python 3.11+ is required; set CODEX_HERMES_BRIDGE_PYTHON." >&2
    exit 2
  fi
fi

if [ -e "$BRIDGE_INSTALL_ROOT" ] && [ ! -f "$BRIDGE_INSTALL_ROOT/.codex-hermes-bridge-owned" ]; then
  echo "Refusing to use unowned install directory: $BRIDGE_INSTALL_ROOT" >&2
  exit 2
fi
if [ -e "$BRIDGE_WRAPPER" ] && ! grep -q "codex-hermes-mcp-bridge-owned" "$BRIDGE_WRAPPER"; then
  echo "Refusing to replace unowned executable: $BRIDGE_WRAPPER" >&2
  exit 2
fi
if [ -e "$BRIDGE_TOOLS_WRAPPER" ] && ! grep -q "codex-hermes-mcp-bridge-owned" "$BRIDGE_TOOLS_WRAPPER"; then
  echo "Refusing to replace unowned executable: $BRIDGE_TOOLS_WRAPPER" >&2
  exit 2
fi

mkdir -p "$BRIDGE_INSTALL_ROOT" "$BRIDGE_BIN_DIR"
: > "$BRIDGE_INSTALL_ROOT/.codex-hermes-bridge-owned"

if [ -x "$BRIDGE_INSTALL_ROOT/venv/bin/python" ] && \
   ! "$BRIDGE_INSTALL_ROOT/venv/bin/python" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
  rm -rf -- "$BRIDGE_INSTALL_ROOT/venv"
fi
if [ ! -x "$BRIDGE_INSTALL_ROOT/venv/bin/python" ]; then
  "$BRIDGE_PYTHON" -m venv "$BRIDGE_INSTALL_ROOT/venv"
fi
"$BRIDGE_INSTALL_ROOT/venv/bin/python" -m pip install \
  --disable-pip-version-check --no-build-isolation --no-deps --upgrade "$BRIDGE_REPO_ROOT"

if ! "$BRIDGE_INSTALL_ROOT/venv/bin/python" -c 'from mcp.server.fastmcp import FastMCP' 2>/dev/null; then
  if [ ! -x "$BRIDGE_HERMES_PYTHON" ]; then
    echo "MCP SDK unavailable and no Hermes runtime exists for the offline snapshot fallback." >&2
    exit 2
  fi
  BRIDGE_SITE_PACKAGES="$($BRIDGE_INSTALL_ROOT/venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
  "$BRIDGE_HERMES_PYTHON" "$BRIDGE_SCRIPT_DIR/copy_runtime_deps.py" "$BRIDGE_SITE_PACKAGES"
fi
"$BRIDGE_INSTALL_ROOT/venv/bin/python" -c \
  'from mcp.server.fastmcp import FastMCP; from mcp.client.stdio import stdio_client'

cat > "$BRIDGE_WRAPPER" <<EOF
#!/usr/bin/env bash
# codex-hermes-mcp-bridge-owned
set -euo pipefail
exec "$BRIDGE_INSTALL_ROOT/venv/bin/codex-hermes-bridge" "\$@"
EOF
chmod 700 "$BRIDGE_WRAPPER"

BRIDGE_SITE_PACKAGES="$($BRIDGE_INSTALL_ROOT/venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
cat > "$BRIDGE_TOOLS_WRAPPER" <<EOF
#!/usr/bin/env bash
# codex-hermes-mcp-bridge-owned
set -euo pipefail
export HERMES_HOME="\${HERMES_HOME:-$BRIDGE_HERMES_HOME}"
export HERMES_QUIET="\${HERMES_QUIET:-1}"
export HERMES_REDACT_SECRETS="\${HERMES_REDACT_SECRETS:-true}"
export PYTHONPATH="$BRIDGE_SITE_PACKAGES\${PYTHONPATH:+:\$PYTHONPATH}"
cd "\$HERMES_HOME/hermes-agent"
exec "\$HERMES_HOME/hermes-agent/venv/bin/python" -m codex_hermes_bridge.cli tools-mcp "\$@"
EOF
chmod 700 "$BRIDGE_TOOLS_WRAPPER"

"$BRIDGE_WRAPPER" config-install --bin "$BRIDGE_WRAPPER" --tools-bin "$BRIDGE_TOOLS_WRAPPER"
"$BRIDGE_WRAPPER" doctor || true

echo "Installed bridge runtime: $BRIDGE_INSTALL_ROOT"
echo "Preserved bridge data: ${CODEX_HERMES_BRIDGE_DATA:-$HOME/.local/share/codex-hermes-mcp-bridge}"
