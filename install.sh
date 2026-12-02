#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${TABDECK_REPO:-https://github.com/guogxy/antigravity-tabdeck.git}"
PLUGIN_DIR="${HOME}/.gemini/config/plugins/tabdeck"
SCRIPT_DIR=""

if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

echo "==> Installing TabDeck plugin to: ${PLUGIN_DIR}"
mkdir -p "$(dirname "${PLUGIN_DIR}")"

copy_bundle() {
  local src="$1"
  rm -rf "${PLUGIN_DIR}"
  mkdir -p "${PLUGIN_DIR}"
  cp -R "${src}/plugin.json" \
        "${src}/mcp_config.json" \
        "${src}/hooks.json" \
        "${src}/README.md" \
        "${src}/LICENSE" \
        "${src}/assets" \
        "${src}/dist" \
        "${src}/scripts" \
        "${src}/skills" \
        "${PLUGIN_DIR}/"
}

if [ -n "${SCRIPT_DIR}" ] && [ -f "${SCRIPT_DIR}/plugin.json" ] && [ -f "${SCRIPT_DIR}/dist/app.html" ]; then
  copy_bundle "${SCRIPT_DIR}"
else
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "${TMP_DIR}"' EXIT
  git clone --depth 1 "${REPO_URL}" "${TMP_DIR}/repo"
  copy_bundle "${TMP_DIR}/repo"
fi

chmod +x "${PLUGIN_DIR}/scripts/mcp_server.py" \
         "${PLUGIN_DIR}/scripts/sync_ls_env.py" \
         "${PLUGIN_DIR}/scripts/desktop_bridge.py"

# Pre-compile native macOS standalone desktop window binary if swiftc is available
if [ "$(uname -s)" = "Darwin" ] && command -v swiftc >/dev/null 2>&1; then
  echo "==> Pre-compiling native macOS detached window host (TabDeckWindow)..."
  python3 -c "import sys; sys.path.insert(0, '${PLUGIN_DIR}/scripts'); from pathlib import Path; from desktop_bridge import DesktopBridge; b = DesktopBridge(Path.home()/'.gemini'/'antigravity'/'plugin_data'/'tabdeck'); p = b.ensure_macos_window_binary(); print('✓ Native window host ready:', p)" || true
fi

echo ""
echo "✓ TabDeck installed successfully!"
echo "  Open full-page in Antigravity: Left Sidebar -> Plugins -> TabDeck"
echo "  Or in chat, type: /tabdeck"
