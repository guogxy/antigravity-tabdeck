#!/usr/bin/env python3
"""Comprehensive verification suite for TabDeck MCP App plugin."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import tabdeck_store as store  # noqa: E402


class TestTabDeckManifestAndDocs(unittest.TestCase):
    def test_plugin_json_schema_compliance(self) -> None:
        manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        allowed = {
            "$schema", "name", "displayName", "description", "version",
            "disabled", "logo", "suggestedPrompts", "skills", "author",
            "homepage", "repository", "license", "keywords", "extensions",
        }
        self.assertTrue(set(manifest.keys()).issubset(allowed))
        self.assertRegex(manifest["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        for bad in ("antigravity", "gemini", "claude", "cursor"):
            self.assertFalse(manifest["name"].lower().startswith(bad))
            self.assertFalse(manifest["displayName"].lower().startswith(bad))
        self.assertTrue((ROOT / manifest["logo"]).is_file())
        self.assertEqual(len(manifest["suggestedPrompts"]), 3)

    def test_mcp_config_and_hooks_json(self) -> None:
        mcp = json.loads((ROOT / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertIn("workspace", mcp["mcpServers"])
        srv = mcp["mcpServers"]["workspace"]
        self.assertEqual(srv["command"], "python3")
        self.assertIn("${PLUGIN_ROOT}/scripts/mcp_server.py", srv["args"])
        self.assertIn("${PLUGIN_DATA}", srv["args"])

        hooks = json.loads((ROOT / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("tabdeck-env-sync", hooks)
        for ev in ("SessionStart", "PreInvocation"):
            self.assertIsInstance(hooks["tabdeck-env-sync"][ev], list)
            cmd = hooks["tabdeck-env-sync"][ev][0]["command"]
            self.assertIn("./scripts/sync_ls_env.py", cmd)
            self.assertNotIn("${PLUGIN_ROOT}", cmd)

    def test_skill_and_bundled_app_html(self) -> None:
        text = (ROOT / "skills" / "tabdeck" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: tabdeck", text)
        app_html = ROOT / "dist" / "app.html"
        self.assertTrue(app_html.is_file())
        html_bytes = app_html.read_bytes()
        self.assertGreater(len(html_bytes), 10_000)
        self.assertLess(len(html_bytes), 10 * 1024 * 1024)
        self.assertNotIn(b"/*__TABDECK_JS__*/", html_bytes)
        self.assertNotIn(b"/*__TABDECK_CSS__*/", html_bytes)

    def test_nine_language_readmes_and_links(self) -> None:
        files = [
            ROOT / "README.md",
            ROOT / "docs" / "README.zh-CN.md",
            ROOT / "docs" / "README.fr.md",
            ROOT / "docs" / "README.it.md",
            ROOT / "docs" / "README.es.md",
            ROOT / "docs" / "README.de.md",
            ROOT / "docs" / "README.ru.md",
            ROOT / "docs" / "README.ja.md",
            ROOT / "docs" / "README.ko.md",
        ]
        for rf in files:
            self.assertTrue(rf.is_file(), f"Missing {rf}")
            content = rf.read_text(encoding="utf-8")
            for href in re.findall(r'href="([^"]+\.md)"', content):
                self.assertTrue((rf.parent / href).resolve().is_file(), f"Broken link {href} in {rf}")


class TestMcpServerStdioProtocol(unittest.TestCase):
    def test_mcp_roundtrip_initialize_tools_resources_and_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            requests = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "resources/list"},
                {"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "ui://tabdeck/app.html"}},
                {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "open_tabdeck", "arguments": {}}},
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {
                        "name": "app_save_layout",
                        "arguments": {
                            "layout": {
                                "version": 1,
                                "workspaceMode": "chrome-tabs",
                                "themeMode": "auto",
                                "language": "zh",
                                "root": {"type": "pane", "id": "pane-1", "tabs": ["c1", "c2"], "activeTab": "c1"},
                                "activePaneId": "pane-1",
                            }
                        },
                    },
                },
            ]
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "mcp_server.py"), "--data-dir", tmp],
                input="\n".join(json.dumps(r) for r in requests) + "\n",
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = [json.loads(l) for l in proc.stdout.splitlines() if l.strip()]
            by_id = {r["id"]: r["result"] for r in lines if "id" in r}

            # Verify capabilities
            self.assertIn("resources", by_id[1]["capabilities"])
            self.assertIn("tools", by_id[1]["capabilities"])

            # Verify open_tabdeck entrypoints & resourceUri
            tools = {t["name"]: t for t in by_id[2]["tools"]}
            self.assertIn("open_tabdeck", tools)
            meta = tools["open_tabdeck"]["_meta"]
            self.assertEqual(meta["ui"]["resourceUri"], "ui://tabdeck/app.html")
            ep_types = [e["type"] for e in meta["com.google.antigravity/ui"]["entrypoints"]]
            self.assertIn("global", ep_types)
            self.assertIn("aux_pane", ep_types)
            self.assertEqual(tools["app_save_layout"]["_meta"]["ui"]["visibility"], ["app"])

            # Verify UI resource MIME type
            res_list = by_id[3]["resources"]
            self.assertEqual(res_list[0]["mimeType"], "text/html;profile=mcp-app")
            content = by_id[4]["contents"][0]
            self.assertEqual(content["mimeType"], "text/html;profile=mcp-app")
            self.assertIn("<!doctype html>", content["text"].lower())

            # Verify open_tabdeck structuredContent & layout persistence
            boot = by_id[5]["structuredContent"]
            self.assertIn("conversations", boot)
            self.assertIn("detectedTheme", boot)
            self.assertTrue(by_id[6]["structuredContent"]["saved"])
            self.assertTrue((Path(tmp) / "layout.json").is_file())

    def test_sync_ls_env_hook_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            env["TABDECK_DATA_DIR"] = tmp
            env["ANTIGRAVITY_LS_ADDRESS"] = "localhost:59999"
            env["ANTIGRAVITY_CSRF_TOKEN"] = "test-csrf-token-123"
            proc = subprocess.run(
                [sys.executable, "./scripts/sync_ls_env.py"],
                cwd=str(ROOT),
                env=env,
                input="{}",
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout), {})
            saved = json.loads((Path(tmp) / "ls_env.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["lsAddress"], "localhost:59999")
            self.assertEqual(saved["csrfToken"], "test-csrf-token-123")

    def test_desktop_bridge_auth_and_dock_roundtrip(self) -> None:
        import urllib.error
        import urllib.request
        from desktop_bridge import DesktopBridge

        with tempfile.TemporaryDirectory() as tmp:
            os.environ["TABDECK_DRY_RUN"] = "1"
            try:
                bridge = DesktopBridge(Path(tmp))
                res = bridge.open_os_window("conv-abc", title="Test Window")
                self.assertTrue(res["ok"])
                self.assertEqual(res["mode"], "dry_run")
                url = res["url"]

                # Unauthorized request must be rejected (403)
                no_tok_url = url.split("?")[0]
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(no_tok_url, timeout=3)
                self.assertEqual(ctx.exception.code, 403)

                # Authorized window HTML must load cleanly
                with urllib.request.urlopen(url, timeout=3) as resp:
                    self.assertEqual(resp.status, 200)
                    html = resp.read().decode("utf-8")
                    self.assertIn("TabDeck", html)

                # Dock back API queues convId cleanly
                port = bridge.ensure_server()
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/dock?token={bridge.token}",
                    data=json.dumps({"conversationId": "conv-abc"}).encode("utf-8"),
                    method="POST",
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=3) as resp:
                    self.assertEqual(resp.status, 200)
                self.assertEqual(bridge.drain_pending_docks(), ["conv-abc"])
                self.assertEqual(bridge.drain_pending_docks(), [])

                # Remote Control URL normalization & direct conversation URL routing
                self.assertEqual(
                    store.normalize_remote_control_base("https://antigravity.google.com/r/inst-42?p=c%2Fold"),
                    "https://antigravity.google.com/r/inst-42",
                )
                self.assertEqual(
                    store.normalize_remote_control_base("inst-42"),
                    "https://antigravity.google.com/r/inst-42",
                )
                self.assertEqual(
                    store.normalize_remote_control_base("https://evil.example.com/r/inst-42"),
                    "",
                )
                rc_res = bridge.open_os_window(
                    "conv-abc",
                    detach_mode="auto",
                    remote_base_url="https://antigravity.google.com/r/inst-42",
                )
                self.assertTrue(rc_res["ok"])
                self.assertEqual(rc_res["mode"], "remote_app")
                self.assertEqual(rc_res["url"], "https://antigravity.google.com/r/inst-42?p=c%2Fconv-abc")
            finally:
                os.environ.pop("TABDECK_DRY_RUN", None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
