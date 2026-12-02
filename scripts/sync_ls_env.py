#!/usr/bin/env python3
"""Sync Antigravity Language Server address/CSRF env for TabDeck MCP Server.

Runs on SessionStart and PreInvocation hooks; writes 0600 JSON to $PLUGIN_DATA/ls_env.json
and always returns valid empty JSON {} with exit code 0.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


def resolve_data_dir() -> Path:
    explicit = os.environ.get("TABDECK_DATA_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    plugin_data = os.environ.get("PLUGIN_DATA", "").strip()
    if plugin_data:
        return Path(plugin_data).expanduser()
    return Path.home() / ".gemini" / "antigravity" / "plugin_data" / "tabdeck"


def main() -> int:
    try:
        ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
        csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
        project_id = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
        conv_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
        if ls_addr and csrf:
            data_dir = resolve_data_dir()
            data_dir.mkdir(parents=True, exist_ok=True)
            out_path = data_dir / "ls_env.json"
            tmp_path = data_dir / "ls_env.json.tmp"
            payload = {
                "lsAddress": ls_addr,
                "csrfToken": csrf,
                "lastProjectId": project_id,
                "lastConversationId": conv_id,
                "updatedAt": int(time.time()),
            }
            fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f)
            os.replace(tmp_path, out_path)
    except Exception:
        pass

    sys.stdout.write("{}")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
