#!/usr/bin/env bash
set -euo pipefail

BRIDGE_INSTALL_ROOT="${CODEX_HERMES_BRIDGE_INSTALL_ROOT:-$HOME/.local/lib/codex-hermes-mcp-bridge}"
BRIDGE_BIN_DIR="${CODEX_HERMES_BRIDGE_BIN_DIR:-$HOME/.local/bin}"
BRIDGE_WRAPPER="$BRIDGE_BIN_DIR/codex-hermes-bridge"
BRIDGE_TOOLS_WRAPPER="$BRIDGE_BIN_DIR/codex-hermes-tools"

if [ -x "$BRIDGE_WRAPPER" ] && grep -q "codex-hermes-mcp-bridge-owned" "$BRIDGE_WRAPPER"; then
  "$BRIDGE_WRAPPER" config-remove --bin "$BRIDGE_WRAPPER" --tools-bin "$BRIDGE_TOOLS_WRAPPER"
  rm -f -- "$BRIDGE_WRAPPER"
elif [ -e "$BRIDGE_WRAPPER" ]; then
  echo "Leaving unowned executable untouched: $BRIDGE_WRAPPER" >&2
fi
if [ -e "$BRIDGE_TOOLS_WRAPPER" ] && grep -q "codex-hermes-mcp-bridge-owned" "$BRIDGE_TOOLS_WRAPPER"; then
  rm -f -- "$BRIDGE_TOOLS_WRAPPER"
elif [ -e "$BRIDGE_TOOLS_WRAPPER" ]; then
  echo "Leaving unowned executable untouched: $BRIDGE_TOOLS_WRAPPER" >&2
fi

if [ -f "$BRIDGE_INSTALL_ROOT/.codex-hermes-bridge-owned" ]; then
  rm -rf -- "$BRIDGE_INSTALL_ROOT"
elif [ -e "$BRIDGE_INSTALL_ROOT" ]; then
  echo "Leaving unowned install directory untouched: $BRIDGE_INSTALL_ROOT" >&2
fi

echo "Bridge code and managed MCP config removed."
echo "Data intentionally preserved at: ${CODEX_HERMES_BRIDGE_DATA:-$HOME/.local/share/codex-hermes-mcp-bridge}"
echo "Hermes and Codex native data were not modified."
