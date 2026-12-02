#!/usr/bin/env python3
"""Local loopback HTTP bridge + native OS detached window launcher for TabDeck.

Allows detaching any Antigravity conversation into a true independent OS window
outside Antigravity's Electron window bounds (draggable across monitors, always-on-top
toggle, resizable, live auto-refreshing, and 1-click Dock Back to TabDeck).

Security:
- Binds strictly to 127.0.0.1 on an ephemeral OS-assigned port.
- Every endpoint requires a per-process random 24-byte URL-safe token.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import secrets
import shutil
import subprocess
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import tabdeck_store as store

SCRIPT_DIR = Path(__file__).resolve().parent
SWIFT_SRC = SCRIPT_DIR / "TabDeckWindow.swift"

DETACHED_HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>TabDeck Window</title>
<style>
:root {
  --bg: #f6f8fc;
  --surface: #ffffff;
  --surface-alt: #eef2f7;
  --strip: #e6ebf3;
  --text: #161b26;
  --muted: #5a6477;
  --subtle: #8590a4;
  --border: rgba(15, 23, 42, 0.11);
  --accent: #5b5ef0;
  --accent-soft: rgba(91, 94, 240, 0.12);
  --user-bg: rgba(91, 94, 240, 0.09);
  --green: #10b981;
  --font: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", system-ui, sans-serif;
}
[data-skin="crystal"] {
  --bg: radial-gradient(circle at 14% 10%, rgba(165, 243, 252, 0.34), transparent 46%),
        radial-gradient(circle at 86% 12%, rgba(196, 181, 253, 0.30), transparent 48%),
        linear-gradient(160deg, #f5f8ff 0%, #f8faff 55%, #f0f6fd 100%);
  --surface: rgba(255, 255, 255, 0.80);
  --surface-alt: rgba(241, 245, 255, 0.76);
  --strip: rgba(226, 234, 248, 0.72);
  --border: rgba(99, 102, 241, 0.16);
  --user-bg: linear-gradient(135deg, rgba(99, 102, 241, 0.10), rgba(6, 182, 212, 0.09));
}
[data-skin="obsidian-prism"], [data-theme="dark"][data-skin="host"] {
  --bg: radial-gradient(circle at 18% 12%, rgba(99, 102, 241, 0.22), transparent 46%),
        radial-gradient(circle at 84% 18%, rgba(6, 182, 212, 0.18), transparent 46%),
        linear-gradient(160deg, #090d18 0%, #0d1222 55%, #0a101d 100%);
  --surface: rgba(18, 24, 41, 0.86);
  --surface-alt: rgba(26, 34, 56, 0.80);
  --strip: rgba(11, 16, 29, 0.92);
  --text: #eef2ff;
  --muted: #a5b4cf;
  --subtle: #6e7e9c;
  --border: rgba(148, 163, 184, 0.18);
  --accent: #818cf8;
  --accent-soft: rgba(129, 140, 248, 0.20);
  --user-bg: linear-gradient(135deg, rgba(99, 102, 241, 0.24), rgba(6, 182, 212, 0.15));
}
[data-skin="chrome"] {
  --bg: #dee1e6; --surface: #ffffff; --surface-alt: #f1f3f4; --strip: #dee1e6;
  --accent: #1a73e8; --accent-soft: rgba(26, 115, 232, 0.12);
}
[data-theme="dark"][data-skin="chrome"] {
  --bg: #202124; --surface: #292a2d; --surface-alt: #35363a; --strip: #202124;
  --text: #e8eaed; --muted: #9aa0a6; --subtle: #787d84; --border: #3c4043;
  --accent: #8ab4f8; --accent-soft: rgba(138, 180, 248, 0.16);
}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 100%; height: 100%; overflow: hidden;
  font-family: var(--font); font-size: 13px; color: var(--text); background: var(--bg);
  -webkit-font-smoothing: antialiased;
}
.win-shell { display: flex; flex-direction: column; width: 100%; height: 100%; }
.titlebar {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 10px 12px 9px 78px; /* leaves room for macOS traffic lights */
  background: var(--strip); border-bottom: 1px solid var(--border);
  backdrop-filter: blur(18px) saturate(160%);
  user-select: none; cursor: move; flex-shrink: 0;
}
.titlebar.non-macos { padding-left: 12px; cursor: default; }
.tb-left { display: flex; align-items: center; gap: 8px; min-width: 0; flex: 1; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--subtle); flex-shrink: 0; }
.dot.running { background: var(--green); box-shadow: 0 0 0 3px rgba(16,185,129,0.24); animation: pulse 1.6s infinite; }
@keyframes pulse { 0%,100% { transform: scale(1); } 50% { transform: scale(1.25); opacity: .75; } }
.conv-select {
  flex: 1; min-width: 110px; max-width: 340px; height: 26px; padding: 0 8px;
  border-radius: 7px; border: 1px solid var(--border); background: var(--surface);
  color: var(--text); font-size: 12px; font-weight: 600; outline: none; cursor: pointer;
}
.tb-right { display: flex; align-items: center; gap: 5px; flex-shrink: 0; }
.btn {
  height: 26px; padding: 0 9px; border-radius: 7px; border: 1px solid var(--border);
  background: var(--surface); color: var(--text); font-size: 11.5px; font-weight: 600;
  cursor: pointer; display: inline-flex; align-items: center; gap: 4px;
}
.btn:hover { border-color: var(--accent); color: var(--accent); }
.btn.active { background: var(--accent); color: #fff; border-color: transparent; }
.messages {
  flex: 1; overflow-y: auto; padding: 14px 16px 20px;
  display: flex; flex-direction: column; gap: 12px;
}
.msg { display: flex; flex-direction: column; gap: 6px; max-width: 100%; }
.msg.user {
  align-self: flex-end; max-width: 88%; background: var(--user-bg);
  border: 1px solid var(--border); border-radius: 12px 12px 3px 12px; padding: 9px 13px;
}
.msg.assistant {
  align-self: flex-start; width: 100%; background: var(--surface);
  border: 1px solid var(--border); border-radius: 12px 12px 12px 3px; padding: 11px 14px;
}
.msg.activity {
  align-self: flex-start; padding: 6px 10px; border-radius: 8px;
  border: 1px dashed var(--border); font-size: 11.5px; color: var(--muted);
}
.msg-head { display: flex; justify-content: space-between; font-size: 11px; color: var(--subtle); }
.msg-body { font-size: 13px; line-height: 1.58; word-break: break-word; }
.msg-body p { margin: 0 0 7px; }
.msg-body p:last-child { margin-bottom: 0; }
.msg-body h2, .msg-body h3, .msg-body h4 { margin: 8px 0 5px; font-size: 13.5px; }
.msg-body ul { padding-left: 18px; margin: 4px 0 8px; }
.msg-body code {
  font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 12px;
  padding: 1px 5px; border-radius: 4px; background: rgba(100,116,139,0.16);
}
.msg-body pre {
  margin: 8px 0; padding: 10px 12px; border-radius: 8px; border: 1px solid var(--border);
  background: rgba(15,23,42,0.07); overflow-x: auto; font-size: 12px; line-height: 1.5;
}
[data-skin="obsidian-prism"] .msg-body pre, [data-theme="dark"] .msg-body pre { background: rgba(0,0,0,0.36); }
.msg-body pre code { background: none; padding: 0; }
.tools { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
.tool-pill {
  font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: 10.5px;
  padding: 1px 6px; border-radius: 5px; background: var(--accent-soft); color: var(--accent);
}
details summary { cursor: pointer; font-size: 11.5px; font-weight: 600; color: var(--muted); }
details p { margin-top: 4px; padding: 6px 8px; border-radius: 6px; background: rgba(100,116,139,0.09); font-size: 11.5px; white-space: pre-wrap; }
.footer {
  padding: 5px 12px; font-size: 11px; color: var(--subtle);
  background: var(--surface); border-top: 1px solid var(--border);
  display: flex; justify-content: space-between; flex-shrink: 0;
}
.empty { text-align: center; color: var(--muted); padding: 48px 16px; }
</style>
</head>
<body>
<div class="win-shell">
  <header class="titlebar" id="titlebar">
    <div class="tb-left">
      <span class="dot" id="statusDot"></span>
      <select class="conv-select" id="convSelect"></select>
    </div>
    <div class="tb-right">
      <button class="btn" id="pinBtn" type="button" title="Always on Top">📌 Pin</button>
      <button class="btn" id="dockBtn" type="button" title="Dock Back to TabDeck">↙ Dock</button>
      <button class="btn" id="refreshBtn" type="button" title="Refresh">↻</button>
    </div>
  </header>
  <main class="messages" id="messages"></main>
  <footer class="footer">
    <span id="statusText">TabDeck Detached Desktop Window</span>
    <span id="metaText"></span>
  </footer>
</div>
<script>
const params = new URLSearchParams(location.search);
const TOKEN = params.get('token') || '';
let currentConv = params.get('conv') || '';
const SKIN = params.get('skin') || 'crystal';
const THEME = params.get('theme') || 'light';
const LANG = params.get('lang') || 'zh';
let pinned = params.get('pinned') === '1';
const hasNative = Boolean(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.tabdeckNative);

document.documentElement.setAttribute('data-skin', SKIN);
document.documentElement.setAttribute('data-theme', THEME);
if (!hasNative) document.getElementById('titlebar').classList.add('non-macos');

const L = LANG === 'zh'
  ? { pin: '置顶', pinned: '已置顶', dock: '合并回主栏', loading: '正在加载...', empty: '暂无消息记录', running: '运行中', idle: '空闲', think: '思考过程', tools: '工具调用', foot: 'TabDeck 独立桌面窗口 · 可自由拖到任意屏幕' }
  : { pin: 'Pin Top', pinned: 'Pinned', dock: 'Dock Back', loading: 'Loading...', empty: 'No messages yet', running: 'Running', idle: 'Idle', think: 'Thinking', tools: 'Tools', foot: 'TabDeck Detached OS Window · Drag across any screen' };

document.getElementById('dockBtn').textContent = '↙ ' + L.dock;
document.getElementById('statusText').textContent = L.foot;
if (!hasNative) document.getElementById('pinBtn').style.display = 'none';

function updatePinUI() {
  const b = document.getElementById('pinBtn');
  b.textContent = (pinned ? '📌 ' + L.pinned : '📌 ' + L.pin);
  b.classList.toggle('active', pinned);
}
updatePinUI();

function esc(s) {
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
function inlineMd(s) {
  let r = esc(s);
  r = r.replace(/`([^`\n]+)`/g, '<code>$1</code>');
  r = r.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  return r;
}
function renderMd(raw) {
  const lines = String(raw || '').replace(/\r\n/g, '\n').split('\n');
  let out = [], inCode = false, buf = [], inList = false;
  const closeUl = () => { if (inList) { out.push('</ul>'); inList = false; } };
  for (const line of lines) {
    if (/^```/.test(line)) {
      closeUl();
      if (!inCode) { inCode = true; buf = []; }
      else { out.push('<pre><code>' + esc(buf.join('\n')) + '</code></pre>'); inCode = false; }
      continue;
    }
    if (inCode) { buf.push(line); continue; }
    const h = line.match(/^(#{1,4})\s+(.+)$/);
    if (h) { closeUl(); out.push('<h3>' + inlineMd(h[2]) + '</h3>'); continue; }
    const li = line.match(/^\s*[-*•]\s+(.+)$/);
    if (li) { if (!inList) { out.push('<ul>'); inList = true; } out.push('<li>' + inlineMd(li[1]) + '</li>'); continue; }
    if (!line.trim()) { closeUl(); continue; }
    closeUl();
    out.push('<p>' + inlineMd(line) + '</p>');
  }
  closeUl();
  if (inCode) out.push('<pre><code>' + esc(buf.join('\n')) + '</code></pre>');
  return out.join('');
}

async function apiGet(path) {
  const sep = path.includes('?') ? '&' : '?';
  const r = await fetch(path + sep + 'token=' + encodeURIComponent(TOKEN));
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

let lastSteps = -1;
let lastRunState = '';

async function loadConvs() {
  try {
    const data = await apiGet('/api/conversations');
    const sel = document.getElementById('convSelect');
    const list = data.conversations || [];
    if (!currentConv && list.length) currentConv = list[0].id;
    sel.innerHTML = list.map(c =>
      `<option value="${esc(c.id)}" ${c.id === currentConv ? 'selected' : ''}>${c.runState === 'RUN_STATE_RUNNING' ? '● ' : ''}${esc(c.title)}</option>`
    ).join('');
  } catch {}
}

async function loadTranscript(force = false) {
  if (!currentConv) return;
  const box = document.getElementById('messages');
  try {
    const data = await apiGet('/api/transcript?conv=' + encodeURIComponent(currentConv));
    if (!force && data.totalSteps === lastSteps && data.runState === lastRunState) return;
    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 64 || lastSteps === -1;
    lastSteps = data.totalSteps;
    lastRunState = data.runState;

    const dot = document.getElementById('statusDot');
    const running = data.runState === 'RUN_STATE_RUNNING';
    dot.className = 'dot' + (running ? ' running' : '');
    document.title = (data.title || 'TabDeck') + ' — TabDeck';
    if (hasNative) {
      window.webkit.messageHandlers.tabdeckNative.postMessage({ action: 'setTitle', value: data.title || 'TabDeck' });
    }
    document.getElementById('metaText').textContent = (running ? L.running : L.idle) + ' · ' + (data.messageCount || 0);

    const msgs = data.messages || [];
    if (!msgs.length) {
      box.innerHTML = '<div class="empty">' + esc(L.empty) + '</div>';
      return;
    }
    box.innerHTML = msgs.map(m => {
      if (m.role === 'user') return `<div class="msg user"><div class="msg-body">${renderMd(m.text)}</div></div>`;
      if (m.role === 'activity') {
        const pills = (m.tools || []).slice(0, 12).map(n => `<span class="tool-pill">${esc(n)}</span>`).join('');
        return `<div class="msg activity"><strong>${esc(L.tools)}</strong><div class="tools">${pills}</div></div>`;
      }
      const th = m.thinking ? `<details><summary>${esc(L.think)}</summary><p>${esc(m.thinking)}</p></details>` : '';
      const tp = (m.tools && m.tools.length) ? `<div class="tools">${m.tools.map(n => `<span class="tool-pill">${esc(n)}</span>`).join('')}</div>` : '';
      return `<div class="msg assistant"><div class="msg-head"><span>${esc(m.model || '')}</span><span>${esc((m.timestamp || '').replace('T',' ').slice(0,16))}</span></div>${th}<div class="msg-body">${renderMd(m.text)}</div>${tp}</div>`;
    }).join('');
    if (atBottom) box.scrollTop = box.scrollHeight;
  } catch {
    if (lastSteps === -1) box.innerHTML = '<div class="empty">' + esc(L.empty) + '</div>';
  }
}

document.getElementById('convSelect').addEventListener('change', (e) => {
  currentConv = e.target.value;
  lastSteps = -1;
  loadTranscript(true);
});
document.getElementById('refreshBtn').addEventListener('click', () => { loadConvs(); loadTranscript(true); });
document.getElementById('pinBtn').addEventListener('click', () => {
  pinned = !pinned;
  updatePinUI();
  if (hasNative) window.webkit.messageHandlers.tabdeckNative.postMessage({ action: 'setAlwaysOnTop', value: pinned });
});
document.getElementById('dockBtn').addEventListener('click', async () => {
  try {
    await fetch('/api/dock?token=' + encodeURIComponent(TOKEN), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ conversationId: currentConv }),
    });
  } catch {}
  if (hasNative) window.webkit.messageHandlers.tabdeckNative.postMessage({ action: 'close' });
  else window.close();
});
document.getElementById('titlebar').addEventListener('mousedown', (e) => {
  if (!hasNative || e.target.closest('button, select')) return;
  window.webkit.messageHandlers.tabdeckNative.postMessage({ action: 'startDrag' });
});

loadConvs();
loadTranscript(true);
setInterval(() => { loadConvs(); loadTranscript(false); }, 3000);
</script>
</body>
</html>
"""


class DesktopBridge:
    """Manages local authenticated loopback server and native detached OS windows."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.token = secrets.token_urlsafe(24)
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._port: int = 0
        self._lock = threading.Lock()
        self._pending_docks: List[str] = []

    def ensure_server(self) -> int:
        with self._lock:
            if self._server is not None and self._port > 0:
                return self._port
            bridge = self

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, _fmt: str, *_args: Any) -> None:
                    return

                def _check_auth(self, query: Dict[str, List[str]]) -> bool:
                    tok = (query.get("token") or [""])[0] or self.headers.get("X-TabDeck-Token", "")
                    return bool(tok) and secrets.compare_digest(tok, bridge.token)

                def _send(self, code: int, body: bytes, content_type: str) -> None:
                    self.send_response(code)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                def do_GET(self) -> None:
                    parsed = urllib.parse.urlparse(self.path)
                    query = urllib.parse.parse_qs(parsed.query)
                    if not self._check_auth(query):
                        self._send(403, b"Forbidden", "text/plain; charset=utf-8")
                        return
                    if parsed.path == "/window":
                        self._send(200, DETACHED_HTML_TEMPLATE.encode("utf-8"), "text/html; charset=utf-8")
                        return
                    if parsed.path == "/api/conversations":
                        data = store.list_conversations(bridge.data_dir, page_size=60)
                        self._send(200, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                        return
                    if parsed.path == "/api/transcript":
                        cid = (query.get("conv") or [""])[0].strip()
                        if not cid:
                            self._send(400, b'{"error":"missing conv"}', "application/json")
                            return
                        data = store.get_transcript(cid, bridge.data_dir, max_messages=80)
                        self._send(200, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                        return
                    self._send(404, b"Not Found", "text/plain; charset=utf-8")

                def do_POST(self) -> None:
                    parsed = urllib.parse.urlparse(self.path)
                    query = urllib.parse.parse_qs(parsed.query)
                    if not self._check_auth(query):
                        self._send(403, b"Forbidden", "text/plain; charset=utf-8")
                        return
                    if parsed.path == "/api/dock":
                        length = int(self.headers.get("Content-Length") or 0)
                        raw = self.rfile.read(min(length, 65536)).decode("utf-8", errors="replace")
                        try:
                            body = json.loads(raw) if raw.strip() else {}
                        except Exception:
                            body = {}
                        cid = str(body.get("conversationId") or "").strip()
                        if cid:
                            with bridge._lock:
                                if cid not in bridge._pending_docks:
                                    bridge._pending_docks.append(cid)
                        self._send(200, b'{"ok":true}', "application/json")
                        return
                    self._send(404, b"Not Found", "text/plain; charset=utf-8")

            srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            self._port = int(srv.server_address[1])
            self._server = srv
            self._thread = threading.Thread(target=srv.serve_forever, daemon=True)
            self._thread.start()
            return self._port

    def drain_pending_docks(self) -> List[str]:
        with self._lock:
            out = list(self._pending_docks)
            self._pending_docks.clear()
            return out

    def ensure_macos_window_binary(self) -> Optional[Path]:
        if platform.system().lower() != "darwin" or not SWIFT_SRC.is_file():
            return None
        swiftc = shutil.which("swiftc")
        if not swiftc:
            return None
        src_hash = hashlib.sha256(SWIFT_SRC.read_bytes()).hexdigest()[:12]
        bin_dir = self.data_dir / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        bin_path = bin_dir / f"tabdeck-window-{src_hash}"
        if bin_path.is_file() and os.access(bin_path, os.X_OK):
            return bin_path
        tmp_bin = bin_dir / f"tabdeck-window-{src_hash}.tmp"
        res = subprocess.run(
            [swiftc, "-O", "-framework", "AppKit", "-framework", "WebKit", str(SWIFT_SRC), "-o", str(tmp_bin)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        if res.returncode == 0 and tmp_bin.is_file():
            os.chmod(tmp_bin, 0o755)
            os.replace(tmp_bin, bin_path)
            return bin_path
        return None

    def _find_chromium_app_cmd(self, url: str, width: int, height: int) -> Optional[List[str]]:
        sys_name = platform.system().lower()
        candidates: List[str] = []
        if sys_name == "darwin":
            candidates = [
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            ]
        elif sys_name == "linux":
            candidates = ["google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"]
        elif sys_name == "windows":
            candidates = ["chrome", "msedge"]

        for cand in candidates:
            exe = cand if os.path.isabs(cand) and os.path.isfile(cand) else shutil.which(cand)
            if exe:
                return [exe, f"--app={url}", f"--window-size={width},{height}"]
        return None

    def open_os_window(
        self,
        conv_id: str,
        title: str = "TabDeck",
        skin: str = "crystal",
        theme: str = "light",
        lang: str = "zh",
        always_on_top: bool = False,
        width: int = 580,
        height: int = 720,
    ) -> Dict[str, Any]:
        port = self.ensure_server()
        q = urllib.parse.urlencode(
            {
                "token": self.token,
                "conv": conv_id,
                "skin": skin,
                "theme": theme,
                "lang": lang,
                "pinned": "1" if always_on_top else "0",
            }
        )
        url = f"http://127.0.0.1:{port}/window?{q}"

        if os.environ.get("TABDECK_DRY_RUN") == "1":
            return {"ok": True, "mode": "dry_run", "url": url}

        # 1. Native macOS NSWindow + WKWebView (true standalone desktop window with Always-on-Top)
        native_bin = self.ensure_macos_window_binary()
        if native_bin:
            subprocess.Popen(
                [str(native_bin), url, title or "TabDeck", str(width), str(height), "1" if always_on_top else "0"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return {"ok": True, "mode": "native_macos_window", "url": url}

        # 2. Cross-platform frameless Chromium/Edge --app window fallback
        app_cmd = self._find_chromium_app_cmd(url, width, height)
        if app_cmd:
            kwargs: Dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if platform.system().lower() != "windows":
                kwargs["start_new_session"] = True
            subprocess.Popen(app_cmd, **kwargs)
            return {"ok": True, "mode": "chromium_app_window", "url": url}

        # 3. OS default browser fallback
        opener = shutil.which("open") or shutil.which("xdg-open")
        if opener:
            subprocess.Popen(
                [opener, url],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return {"ok": True, "mode": "default_browser", "url": url}

        return {"ok": False, "error": "No native window host or browser available.", "url": url}
