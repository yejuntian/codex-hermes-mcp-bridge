#!/usr/bin/env bash
set -euo pipefail

BRIDGE_SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
exec "$BRIDGE_SCRIPT_DIR/install.sh"
