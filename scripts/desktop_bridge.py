#!/usr/bin/env python3
"""Local loopback HTTP bridge + native OS & Remote Control standalone window launcher for TabDeck.

Supports two complementary ways to detach conversations OUTSIDE Antigravity's app bounds:
1. Official Remote Control Interactive Window: launches Chrome/Edge in frameless `--app` mode
   pointing to `https://antigravity.google.com/r/<instance-id>?p=c%2F<conversation-id>` so you
   can send follow-up messages directly into the original conversation, approve commands, and
   answer question prompts (reusing your Chrome Google login).
2. Native macOS NSWindow + WKWebView Window (zero config): true standalone desktop window with
   Always-on-Top (`📌`), live auto-refresh, 1-click Dock Back (`↙`), AND a built-in bottom
   composer to continue with context or start a new conversation via official ConversationService!

Security:
- Loopback HTTP server binds strictly to 127.0.0.1 on an ephemeral port.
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
from typing import Any, Dict, List, Optional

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
  --surface: rgba(255, 255, 255, 0.82);
  --surface-alt: rgba(241, 245, 255, 0.78);
  --strip: rgba(226, 234, 248, 0.74);
  --border: rgba(99, 102, 241, 0.16);
  --user-bg: linear-gradient(135deg, rgba(99, 102, 241, 0.10), rgba(6, 182, 212, 0.09));
}
[data-skin="obsidian-prism"], [data-theme="dark"][data-skin="host"] {
  --bg: radial-gradient(circle at 18% 12%, rgba(99, 102, 241, 0.22), transparent 46%),
        radial-gradient(circle at 84% 18%, rgba(6, 182, 212, 0.18), transparent 46%),
        linear-gradient(160deg, #090d18 0%, #0d1222 55%, #0a101d 100%);
  --surface: rgba(18, 24, 41, 0.88);
  --surface-alt: rgba(26, 34, 56, 0.82);
  --strip: rgba(11, 16, 29, 0.94);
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
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  padding: 10px 10px 9px 78px;
  background: var(--strip); border-bottom: 1px solid var(--border);
  backdrop-filter: blur(18px) saturate(160%);
  user-select: none; cursor: move; flex-shrink: 0;
}
.titlebar.non-macos { padding-left: 12px; cursor: default; }
.tb-left { display: flex; align-items: center; gap: 7px; min-width: 0; flex: 1; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--subtle); flex-shrink: 0; }
.dot.running { background: var(--green); box-shadow: 0 0 0 3px rgba(16,185,129,0.24); animation: pulse 1.6s infinite; }
@keyframes pulse { 0%,100% { transform: scale(1); } 50% { transform: scale(1.25); opacity: .75; } }
.conv-select {
  flex: 1; min-width: 96px; height: 26px; padding: 0 7px;
  border-radius: 7px; border: 1px solid var(--border); background: var(--surface);
  color: var(--text); font-size: 12px; font-weight: 600; outline: none; cursor: pointer;
}
.tb-right { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }
.btn {
  height: 26px; padding: 0 8px; border-radius: 7px; border: 1px solid var(--border);
  background: var(--surface); color: var(--text); font-size: 11.5px; font-weight: 600;
  cursor: pointer; display: inline-flex; align-items: center; gap: 3px; white-space: nowrap;
}
.btn:hover { border-color: var(--accent); color: var(--accent); }
.btn.active { background: var(--accent); color: #fff; border-color: transparent; }
.messages {
  flex: 1; overflow-y: auto; padding: 14px 16px 16px;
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
.msg-body h3 { margin: 8px 0 5px; font-size: 13.5px; }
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
.composer {
  padding: 9px 12px 10px;
  background: var(--surface);
  border-top: 1px solid var(--border);
  display: flex; flex-direction: column; gap: 6px;
  flex-shrink: 0;
}
.comp-top {
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  font-size: 11px; color: var(--muted);
}
.mode-pills { display: inline-flex; gap: 4px; }
.pill {
  border: 1px solid var(--border); background: var(--surface-alt); color: var(--muted);
  border-radius: 999px; padding: 2px 8px; font-size: 11px; font-weight: 600; cursor: pointer;
}
.pill.active { background: var(--accent-soft); color: var(--accent); border-color: var(--accent); }
.comp-row { display: flex; align-items: flex-end; gap: 7px; }
.comp-input {
  flex: 1; min-height: 36px; max-height: 120px; resize: none;
  border-radius: 9px; border: 1px solid var(--border); background: var(--surface-alt);
  color: var(--text); padding: 8px 10px; font-family: inherit; font-size: 12.5px; line-height: 1.4;
  outline: none;
}
.comp-input:focus { border-color: var(--accent); }
.send-btn {
  height: 36px; padding: 0 14px; border-radius: 9px; border: none;
  background: var(--accent); color: #fff; font-weight: 700; font-size: 12.5px; cursor: pointer;
}
.send-btn:disabled { opacity: 0.5; cursor: wait; }
.model-sel {
  height: 22px; padding: 0 5px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--surface-alt); color: var(--text); font-size: 11px; outline: none;
}
.toast { font-size: 11px; color: var(--accent); min-height: 14px; }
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
      <button class="btn" id="remoteBtn" type="button" title="Open Full Interactive Remote Control Window">💬</button>
      <button class="btn" id="pinBtn" type="button" title="Always on Top">📌</button>
      <button class="btn" id="dockBtn" type="button" title="Dock Back to TabDeck">↙</button>
      <button class="btn" id="refreshBtn" type="button" title="Refresh">↻</button>
    </div>
  </header>

  <main class="messages" id="messages"></main>

  <section class="composer">
    <div class="comp-top">
      <div class="mode-pills">
        <button class="pill active" type="button" id="modeContinue">↳ Continue</button>
        <button class="pill" type="button" id="modeNew">＋ New</button>
      </div>
      <div style="display:flex;align-items:center;gap:6px">
        <span id="metaText"></span>
        <select class="model-sel" id="modelSel">
          <option value="flash">Flash</option>
          <option value="pro">Pro</option>
          <option value="flash_lite">Flash Lite</option>
        </select>
      </div>
    </div>
    <div class="comp-row">
      <textarea class="comp-input" id="msgInput" rows="1"></textarea>
      <button class="send-btn" id="sendBtn" type="button">Send</button>
    </div>
    <div class="toast" id="toast"></div>
  </section>
</div>
<script>
const params = new URLSearchParams(location.search);
const TOKEN = params.get('token') || '';
let currentConv = params.get('conv') || '';
const SKIN = params.get('skin') || 'crystal';
const THEME = params.get('theme') || 'light';
const LANG = params.get('lang') || 'zh';
const REMOTE_BASE = params.get('remote') || '';
let pinned = params.get('pinned') === '1';
let sendMode = 'continue';
const hasNative = Boolean(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.tabdeckNative);

document.documentElement.setAttribute('data-skin', SKIN);
document.documentElement.setAttribute('data-theme', THEME);
if (!hasNative) document.getElementById('titlebar').classList.add('non-macos');

const L = LANG === 'zh'
  ? {
      pin: '置顶', pinned: '已置顶', dock: '合并', remote: '完整交互窗',
      empty: '暂无消息记录', running: '运行中', idle: '空闲', think: '思考过程', tools: '工具调用',
      cont: '↳ 带上下文续聊', nw: '＋ 新建对话', send: '发送', sending: '发送中...',
      phCont: '输入消息（自动携带本对话上下文通过官方 API 续聊，Enter 发送，Shift+Enter 换行）...',
      phNew: '输入首条提示词，在当前项目新建对话（Enter 发送）...',
      sentOk: '✓ 已发送，已切换至最新接续对话实时同步',
      remoteHint: '已通过官方 Remote Control 打开完整交互窗口（可直接续聊原对话与审批）',
    }
  : {
      pin: 'Pin', pinned: 'Pinned', dock: 'Dock', remote: 'Full Interactive',
      empty: 'No messages yet', running: 'Running', idle: 'Idle', think: 'Thinking', tools: 'Tools',
      cont: '↳ Continue w/ Context', nw: '＋ New Chat', send: 'Send', sending: 'Sending...',
      phCont: 'Type a follow-up (carries recent context via official API, Enter to send)...',
      phNew: 'Start a new conversation in this project (Enter to send)...',
      sentOk: '✓ Sent! Switched to live continuation conversation.',
      remoteHint: 'Opened official Remote Control window (full send & approvals).',
    };

document.getElementById('dockBtn').textContent = '↙ ' + L.dock;
document.getElementById('remoteBtn').textContent = '💬 ' + L.remote;
document.getElementById('modeContinue').textContent = L.cont;
document.getElementById('modeNew').textContent = L.nw;
document.getElementById('sendBtn').textContent = L.send;
if (!hasNative) document.getElementById('pinBtn').style.display = 'none';

function updateModeUI() {
  document.getElementById('modeContinue').classList.toggle('active', sendMode === 'continue');
  document.getElementById('modeNew').classList.toggle('active', sendMode === 'new');
  document.getElementById('msgInput').placeholder = sendMode === 'continue' ? L.phCont : L.phNew;
}
function updatePinUI() {
  const b = document.getElementById('pinBtn');
  b.textContent = (pinned ? '📌 ' + L.pinned : '📌 ' + L.pin);
  b.classList.toggle('active', pinned);
}
updateModeUI();
updatePinUI();

function setToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg || '';
  if (msg) setTimeout(() => { if (el.textContent === msg) el.textContent = ''; }, 4500);
}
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
async function apiPost(path, body) {
  const sep = path.includes('?') ? '&' : '?';
  const r = await fetch(path + sep + 'token=' + encodeURIComponent(TOKEN), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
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

async function doSend() {
  const inp = document.getElementById('msgInput');
  const btn = document.getElementById('sendBtn');
  const text = inp.value.trim();
  if (!text) return;
  btn.disabled = true;
  btn.textContent = L.sending;
  try {
    const res = await apiPost('/api/send', {
      message: text,
      sourceConversationId: currentConv,
      mode: sendMode,
      model: document.getElementById('modelSel').value,
    });
    if (res.ok && res.conversationId) {
      inp.value = '';
      currentConv = res.conversationId;
      lastSteps = -1;
      setToast(L.sentOk);
      await loadConvs();
      await loadTranscript(true);
    } else {
      setToast('✗ ' + (res.error || 'Failed'));
    }
  } catch (err) {
    setToast('✗ ' + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = L.send;
  }
}

document.getElementById('modeContinue').addEventListener('click', () => { sendMode = 'continue'; updateModeUI(); });
document.getElementById('modeNew').addEventListener('click', () => { sendMode = 'new'; updateModeUI(); });
document.getElementById('sendBtn').addEventListener('click', doSend);
document.getElementById('msgInput').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    doSend();
  }
});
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
document.getElementById('remoteBtn').addEventListener('click', async () => {
  const res = await apiPost('/api/open-remote', { conversationId: currentConv, remoteControlUrl: REMOTE_BASE });
  if (res.ok) setToast(L.remoteHint);
  else setToast('✗ ' + (res.error || 'Failed'));
});
document.getElementById('dockBtn').addEventListener('click', async () => {
  try { await apiPost('/api/dock', { conversationId: currentConv }); } catch {}
  if (hasNative) window.webkit.messageHandlers.tabdeckNative.postMessage({ action: 'close' });
  else window.close();
});
document.getElementById('titlebar').addEventListener('mousedown', (e) => {
  if (!hasNative || e.target.closest('button, select')) return;
  window.webkit.messageHandlers.tabdeckNative.postMessage({ action: 'startDrag' });
});

loadConvs();
loadTranscript(true);
setInterval(() => { loadConvs(); loadTranscript(false); }, 2500);
</script>
</body>
</html>
"""


class DesktopBridge:
    """Manages local authenticated loopback server and native/Remote Control detached windows."""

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

                def _read_json(self) -> Dict[str, Any]:
                    length = int(self.headers.get("Content-Length") or 0)
                    raw = self.rfile.read(min(length, 262144)).decode("utf-8", errors="replace")
                    try:
                        obj = json.loads(raw) if raw.strip() else {}
                        return obj if isinstance(obj, dict) else {}
                    except Exception:
                        return {}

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
                    body = self._read_json()

                    if parsed.path == "/api/dock":
                        cid = str(body.get("conversationId") or "").strip()
                        if cid:
                            with bridge._lock:
                                if cid not in bridge._pending_docks:
                                    bridge._pending_docks.append(cid)
                        self._send(200, b'{"ok":true}', "application/json")
                        return

                    if parsed.path == "/api/send":
                        res = store.send_message_via_official_api(
                            bridge.data_dir,
                            message=str(body.get("message") or ""),
                            source_conv_id=str(body.get("sourceConversationId") or ""),
                            mode=str(body.get("mode") or "continue"),
                            model=str(body.get("model") or "flash"),
                        )
                        self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                        return

                    if parsed.path == "/api/open-remote":
                        cid = str(body.get("conversationId") or "").strip()
                        layout = store.load_layout(bridge.data_dir, [])
                        remote_base = str(body.get("remoteControlUrl") or layout.get("remoteControlUrl") or "")
                        res = bridge.open_remote_window(cid, remote_base, as_chrome_tab=False)
                        self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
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

    def _find_chromium_executable(self) -> Optional[str]:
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
                return exe
        return None

    def _launch_detached(self, cmd: List[str]) -> None:
        kwargs: Dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if platform.system().lower() != "windows":
            kwargs["start_new_session"] = True
        subprocess.Popen(cmd, **kwargs)

    def open_remote_window(
        self,
        conv_id: str,
        remote_base_url: str = "",
        as_chrome_tab: bool = False,
        width: int = 640,
        height: int = 780,
    ) -> Dict[str, Any]:
        """Open the official Antigravity Remote Control UI for a conversation (full send + approvals)."""
        url = store.build_remote_conversation_url(remote_base_url, conv_id)
        if os.environ.get("TABDECK_DRY_RUN") == "1":
            return {"ok": True, "mode": "remote_tab" if as_chrome_tab else "remote_app", "url": url}

        exe = self._find_chromium_executable()
        if exe:
            if as_chrome_tab:
                self._launch_detached([exe, url])
                return {"ok": True, "mode": "remote_tab", "url": url}
            self._launch_detached([exe, f"--app={url}", f"--window-size={width},{height}"])
            return {"ok": True, "mode": "remote_app", "url": url}

        opener = shutil.which("open") or shutil.which("xdg-open")
        if opener:
            self._launch_detached([opener, url])
            return {"ok": True, "mode": "default_browser", "url": url}

        return {"ok": False, "error": "No supported browser found.", "url": url}

    def open_os_window(
        self,
        conv_id: str,
        title: str = "TabDeck",
        skin: str = "crystal",
        theme: str = "light",
        lang: str = "zh",
        always_on_top: bool = False,
        width: int = 580,
        height: int = 740,
        detach_mode: str = "auto",
        remote_base_url: str = "",
    ) -> Dict[str, Any]:
        """Open an independent OS desktop window according to detach_mode:
        - auto: Remote Control interactive Chrome --app window if remote_base_url configured, else native window.
        - remote_app: Official Remote Control frameless Chrome --app desktop window.
        - remote_tab: Official Remote Control in a regular Chrome tab.
        - native: Native macOS NSWindow + WKWebView (with Always-on-Top + bottom send/continue composer).
        """
        norm_remote = store.normalize_remote_control_base(remote_base_url)

        if detach_mode == "remote_tab":
            return self.open_remote_window(conv_id, norm_remote, as_chrome_tab=True, width=width, height=height)
        if detach_mode == "remote_app" or (detach_mode == "auto" and norm_remote.startswith("https://antigravity.google.com/r/")):
            return self.open_remote_window(conv_id, norm_remote, as_chrome_tab=False, width=max(width, 620), height=max(height, 760))

        port = self.ensure_server()
        q = urllib.parse.urlencode(
            {
                "token": self.token,
                "conv": conv_id,
                "skin": skin,
                "theme": theme,
                "lang": lang,
                "pinned": "1" if always_on_top else "0",
                "remote": norm_remote,
            }
        )
        url = f"http://127.0.0.1:{port}/window?{q}"

        if os.environ.get("TABDECK_DRY_RUN") == "1":
            return {"ok": True, "mode": "dry_run", "url": url}

        native_bin = self.ensure_macos_window_binary()
        if native_bin:
            self._launch_detached(
                [str(native_bin), url, title or "TabDeck", str(width), str(height), "1" if always_on_top else "0"]
            )
            return {"ok": True, "mode": "native_macos_window", "url": url}

        exe = self._find_chromium_executable()
        if exe:
            self._launch_detached([exe, f"--app={url}", f"--window-size={width},{height}"])
            return {"ok": True, "mode": "chromium_app_window", "url": url}

        opener = shutil.which("open") or shutil.which("xdg-open")
        if opener:
            self._launch_detached([opener, url])
            return {"ok": True, "mode": "default_browser", "url": url}

        return {"ok": False, "error": "No native window host or browser available.", "url": url}
