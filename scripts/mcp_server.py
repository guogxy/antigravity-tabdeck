#!/usr/bin/env python3
"""Zero-dependency stdio JSON-RPC 2.0 MCP Server for TabDeck MCP App.

Exposes:
- ui://tabdeck/app.html resource (MIME: text/html;profile=mcp-app)
- open_tabdeck tool with global (full-page sidebar) & aux_pane (side panel) entrypoints
- App-only tools (visibility: ["app"]) for live conversations, transcripts, layout persistence,
  creating conversations, updating annotations, and reading adaptive UI theme plugin settings.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import tabdeck_store as store  # noqa: E402
from desktop_bridge import DesktopBridge  # noqa: E402

APP_URI = "ui://tabdeck/app.html"
SERVER_NAME = "tabdeck"
SERVER_VERSION = "1.2.0"

_BRIDGE: Optional[DesktopBridge] = None


def get_bridge(data_dir: Path) -> DesktopBridge:
    global _BRIDGE
    if _BRIDGE is None:
        _BRIDGE = DesktopBridge(data_dir)
    return _BRIDGE

TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "open_tabdeck",
        "title": "TabDeck Multi-Tab Workspace",
        "description": (
            "Open TabDeck, a Chrome-style multi-conversation tab & drag-to-split/merge workspace "
            "for viewing and organizing multiple Antigravity conversations side by side."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "focusConversationId": {
                    "type": "string",
                    "description": "Optional conversation ID to open and focus in TabDeck.",
                }
            },
            "additionalProperties": False,
        },
        "_meta": {
            "ui": {"resourceUri": APP_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "global", "title": "TabDeck"},
                    {"type": "aux_pane", "title": "TabDeck"},
                ]
            },
        },
    },
    {
        "name": "app_bootstrap",
        "title": "Load TabDeck state",
        "description": "Internal app tool: returns conversations, saved split/tab layout, and detected UI theme.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "includeArchived": {"type": "boolean"},
                "pageSize": {"type": "integer"},
            },
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_get_transcript",
        "title": "Read conversation transcript",
        "description": "Internal app tool: returns parsed messages and live run state for a conversation.",
        "inputSchema": {
            "type": "object",
            "required": ["conversationId"],
            "properties": {
                "conversationId": {"type": "string"},
                "maxMessages": {"type": "integer"},
            },
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_save_layout",
        "title": "Save TabDeck layout",
        "description": "Internal app tool: persists split panes, open tabs, theme mode, and language.",
        "inputSchema": {
            "type": "object",
            "required": ["layout"],
            "properties": {
                "layout": {"type": "object"},
            },
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_create_conversation",
        "title": "Create conversation",
        "description": "Internal app tool: creates a new Antigravity conversation with optional initial prompt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "prompt": {"type": "string"},
                "projectId": {"type": "string"},
                "model": {"type": "string"},
            },
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_update_conversation",
        "title": "Update conversation metadata",
        "description": "Internal app tool: rename, pin, star, or archive a conversation.",
        "inputSchema": {
            "type": "object",
            "required": ["conversationId", "annotations"],
            "properties": {
                "conversationId": {"type": "string"},
                "annotations": {"type": "object"},
            },
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_open_os_window",
        "title": "Detach conversation into OS desktop window",
        "description": (
            "Internal app tool: spawns an independent standalone OS desktop window outside "
            "Antigravity's bounds for a conversation (draggable across monitors, always-on-top toggle)."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["conversationId"],
            "properties": {
                "conversationId": {"type": "string"},
                "title": {"type": "string"},
                "skin": {"type": "string"},
                "theme": {"type": "string"},
                "lang": {"type": "string"},
                "alwaysOnTop": {"type": "boolean"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "detachMode": {"type": "string"},
                "remoteControlUrl": {"type": "string"},
            },
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_send_message",
        "title": "Send follow-up or start conversation",
        "description": (
            "Internal app tool: sends a message via official ConversationService/CreateConversation "
            "(either continuing with recent conversation context or starting a fresh chat)."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["message"],
            "properties": {
                "message": {"type": "string"},
                "sourceConversationId": {"type": "string"},
                "mode": {"type": "string"},
                "model": {"type": "string"},
                "projectId": {"type": "string"},
            },
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
]


def load_app_html() -> str:
    override = os.environ.get("TABDECK_APP_HTML", "").strip()
    html_path = Path(override).expanduser() if override else (PLUGIN_ROOT / "dist" / "app.html")
    if not html_path.is_file():
        return (
            "<!doctype html><html><body><h2>TabDeck UI bundle not found</h2>"
            f"<p>Expected: {html_path}</p></body></html>"
        )
    return html_path.read_text(encoding="utf-8")


def make_tool_result(text: str, structured: Dict[str, Any], is_error: bool = False) -> Dict[str, Any]:
    res: Dict[str, Any] = {
        "content": [{"type": "text", "text": text}],
        "structuredContent": structured,
    }
    if is_error:
        res["isError"] = True
    return res


def handle_tool_call(name: str, args: Dict[str, Any], data_dir: Path) -> Dict[str, Any]:
    if name in ("open_tabdeck", "app_bootstrap"):
        include_archived = bool(args.get("includeArchived", False))
        page_size = int(args.get("pageSize", 60))
        conv_data = store.list_conversations(data_dir, page_size=page_size, include_archived=include_archived)
        layout = store.load_layout(data_dir, conv_data["conversations"])
        theme = store.detect_beautification_theme()
        focus_id = str(args.get("focusConversationId") or "").strip()
        bridge = get_bridge(data_dir)
        pending_docks = bridge.drain_pending_docks()
        remote_info = store.detect_remote_control_info()
        structured = {
            "conversations": conv_data["conversations"],
            "projects": conv_data["projects"],
            "apiConnected": conv_data["apiConnected"],
            "source": conv_data["source"],
            "layout": layout,
            "detectedTheme": theme,
            "remoteControl": remote_info,
            "focusConversationId": focus_id or None,
            "pendingDockIds": pending_docks,
            "osWindowSupported": True,
        }
        running = sum(1 for c in conv_data["conversations"] if c.get("runState") == "RUN_STATE_RUNNING")
        summary = (
            f"TabDeck workspace ready: {len(conv_data['conversations'])} conversations "
            f"({running} running), adaptive theme: {theme.get('displayName', 'Host Native')}."
        )
        return make_tool_result(summary, structured)

    if name == "app_get_transcript":
        cid = str(args.get("conversationId") or "").strip()
        if not cid:
            return make_tool_result("Missing conversationId", {"error": "Missing conversationId"}, is_error=True)
        max_msgs = int(args.get("maxMessages", 80))
        data = store.get_transcript(cid, data_dir, max_messages=max_msgs)
        return make_tool_result(
            f"Loaded {len(data['messages'])} messages for {cid}",
            data,
        )

    if name == "app_save_layout":
        layout = args.get("layout")
        if not isinstance(layout, dict):
            return make_tool_result("Invalid layout object", {"saved": False}, is_error=True)
        saved = store.save_layout(data_dir, layout)
        return make_tool_result("Layout saved", saved)

    if name == "app_create_conversation":
        res = store.create_conversation(
            data_dir,
            title=str(args.get("title") or ""),
            prompt=str(args.get("prompt") or ""),
            project_id=str(args.get("projectId") or ""),
            model=str(args.get("model") or "flash"),
        )
        return make_tool_result(
            "Conversation created" if res.get("ok") else str(res.get("error", "Failed")),
            res,
            is_error=not res.get("ok", False),
        )

    if name == "app_update_conversation":
        cid = str(args.get("conversationId") or "").strip()
        ann = args.get("annotations") or {}
        if not cid or not isinstance(ann, dict):
            return make_tool_result("Invalid parameters", {"ok": False}, is_error=True)
        res = store.update_conversation(data_dir, cid, ann)
        return make_tool_result(
            "Conversation updated" if res.get("ok") else str(res.get("error", "Failed")),
            res,
            is_error=not res.get("ok", False),
        )

    if name == "app_open_os_window":
        cid = str(args.get("conversationId") or "").strip()
        bridge = get_bridge(data_dir)
        layout = store.load_layout(data_dir, [])
        d_mode = str(args.get("detachMode") or layout.get("detachMode") or "auto")
        if not cid and d_mode not in ("remote_tab", "remote_app"):
            return make_tool_result("Missing conversationId", {"ok": False}, is_error=True)
        res = bridge.open_os_window(
            conv_id=cid,
            title=str(args.get("title") or "TabDeck"),
            skin=str(args.get("skin") or "crystal"),
            theme=str(args.get("theme") or "light"),
            lang=str(args.get("lang") or "zh"),
            always_on_top=bool(args.get("alwaysOnTop", False)),
            width=int(args.get("width") or 580),
            height=int(args.get("height") or 740),
            detach_mode=d_mode,
            remote_base_url=str(args.get("remoteControlUrl") or layout.get("remoteControlUrl") or ""),
        )
        return make_tool_result(
            f"Opened detached OS window ({res.get('mode', 'unknown')})" if res.get("ok") else str(res.get("error", "Failed")),
            res,
            is_error=not res.get("ok", False),
        )

    if name == "app_send_message":
        res = store.send_message_via_official_api(
            data_dir,
            message=str(args.get("message") or ""),
            source_conv_id=str(args.get("sourceConversationId") or ""),
            mode=str(args.get("mode") or "continue"),
            model=str(args.get("model") or "flash"),
            project_id=str(args.get("projectId") or ""),
        )
        return make_tool_result(
            "Message sent" if res.get("ok") else str(res.get("error", "Failed")),
            res,
            is_error=not res.get("ok", False),
        )

    return make_tool_result(f"Unknown tool: {name}", {"error": f"Unknown tool: {name}"}, is_error=True)


def handle_request(req: Dict[str, Any], data_dir: Path) -> Optional[Dict[str, Any]]:
    req_id = req.get("id")
    method = str(req.get("method") or "")
    params = req.get("params") or {}

    # Notifications have no id and expect no response
    if req_id is None and method.startswith("notifications/"):
        return None

    def ok(result: Any) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code: int, message: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        client_version = str(params.get("protocolVersion") or "2025-03-26")
        return ok(
            {
                "protocolVersion": client_version,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
            }
        )

    if method == "ping":
        return ok({})

    if method == "tools/list":
        return ok({"tools": TOOL_DEFINITIONS})

    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        tool_args = params.get("arguments") or {}
        if not isinstance(tool_args, dict):
            tool_args = {}
        try:
            res = handle_tool_call(tool_name, tool_args, data_dir)
            return ok(res)
        except Exception as exc:
            return ok(make_tool_result(f"Tool error: {exc}", {"error": str(exc)}, is_error=True))

    if method == "resources/list":
        return ok(
            {
                "resources": [
                    {
                        "uri": APP_URI,
                        "name": "TabDeck Multi-Tab Workspace",
                        "description": "Chrome-style multi-conversation tab & split-view workspace UI.",
                        "mimeType": "text/html;profile=mcp-app",
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            }
        )

    if method == "resources/read":
        uri = str(params.get("uri") or "")
        if uri != APP_URI:
            return err(-32002, f"Resource not found: {uri}")
        return ok(
            {
                "contents": [
                    {
                        "uri": APP_URI,
                        "mimeType": "text/html;profile=mcp-app",
                        "text": load_app_html(),
                        "_meta": {"ui": {"prefersBorder": False}},
                    }
                ]
            }
        )

    if req_id is None:
        return None
    return err(-32601, f"Method not found: {method}")


def main() -> int:
    parser = argparse.ArgumentParser(description="TabDeck MCP Server")
    parser.add_argument("--data-dir", dest="data_dir", default=None)
    args, _unknown = parser.parse_known_args()
    data_dir = store.resolve_data_dir(args.data_dir)

    # Standard MCP stdio transport: newline-delimited JSON-RPC 2.0 messages.
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        if not isinstance(req, dict):
            continue
        resp = handle_request(req, data_dir)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
