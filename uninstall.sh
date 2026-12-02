#!/usr/bin/env bash
set -euo pipefail

PLUGIN_DIR="${HOME}/.gemini/config/plugins/tabdeck"
DATA_DIR="${HOME}/.gemini/antigravity/plugin_data/tabdeck"
PURGE=false

if [ "${1:-}" = "--purge" ]; then
  PURGE=true
fi

if [ -d "${PLUGIN_DIR}" ]; then
  rm -rf "${PLUGIN_DIR}"
  echo "✓ Removed plugin directory: ${PLUGIN_DIR}"
else
  echo "Plugin directory not found: ${PLUGIN_DIR}"
fi

if [ "${PURGE}" = true ]; then
  if [ -d "${DATA_DIR}" ]; then
    rm -rf "${DATA_DIR}"
    echo "✓ Purged saved TabDeck layouts and data: ${DATA_DIR}"
  fi
else
  echo "  (Preserved your saved layout in ${DATA_DIR}. Pass --purge to delete it.)"
fi
