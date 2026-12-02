import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from '@modelcontextprotocol/ext-apps';
import { LANG_NAMES, SUPPORTED_LANGS, resolveUiLang, t } from './i18n.js';
import {
  activateTab,
  allOpenTabs,
  applyPresetLayout,
  closeOtherTabsInPane,
  closeTabInPane,
  findPane,
  listPanes,
  moveTabToPane,
  openTabInPane,
  splitPaneWithTab,
  updateSplitSizes,
} from './layout.js';
import { escapeHtml, renderMarkdown } from './markdown.js';

const app = new App({ name: 'TabDeck', version: '1.0.0' }, {});

// Limit concurrent MCP server tool calls (Antigravity cap is 4 in-flight)
let activeCalls = 0;
const callQueue = [];
function callServer(name, args = {}) {
  return new Promise((resolve, reject) => {
    const run = async () => {
      activeCalls += 1;
      try {
        const res = await app.callServerTool({ name, arguments: args });
        resolve(res?.structuredContent || {});
      } catch (err) {
        reject(err);
      } finally {
        activeCalls -= 1;
        if (callQueue.length > 0) callQueue.shift()();
      }
    };
    if (activeCalls < 2) run();
    else callQueue.push(run);
  });
}

const state = {
  hostTheme: 'light',
  hostLocale: '',
  detectedTheme: { plugin: null, displayName: 'Host Native', cornerStyle: 'balanced', motionLevel: 'subtle' },
  remoteControl: { enabled: false, hostname: '', dashboardUrl: 'https://antigravity.google.com' },
  apiConnected: false,
  conversations: [],
  convMap: new Map(),
  projects: [],
  transcripts: new Map(), // convId -> { loading, data }
  layout: {
    version: 1,
    workspaceMode: 'sidebar-detach', // 'chrome-tabs' | 'sidebar-detach'
    detachMode: 'auto',              // 'auto' | 'remote_app' | 'native' | 'remote_tab'
    remoteControlUrl: '',
    themeMode: 'auto',               // 'auto' | 'crystal' | 'obsidian-prism' | 'chrome' | 'host'
    language: 'auto',
    drawerOpen: true,
    root: { type: 'pane', id: 'pane-1', tabs: [], activeTab: null },
    activePaneId: 'pane-1',
    floatingWindows: [],
  },
  search: '',
  filter: 'all', // all | running | starred | pinned
  dragPayload: null, // { convId, fromPaneId, fromFloatId }
  dragDroppedInside: false,
  dropHover: null,   // { paneId, zone }
  ctxMenu: null,     // { x, y, convId, paneId, floatId }
  showNewModal: false,
  showSettingsModal: false,
  creatingChat: false,
  maxZ: 40,
};

let saveTimer = null;
function scheduleSaveLayout() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    callServer('app_save_layout', { layout: state.layout }).catch(() => {});
  }, 180);
}

function lang() {
  return resolveUiLang(state.layout.language, state.hostLocale, state.detectedTheme?.language);
}

function applyAdaptiveSkin() {
  const docEl = document.documentElement;
  const theme = state.hostTheme === 'dark' ? 'dark' : 'light';
  docEl.setAttribute('data-theme', theme);

  const mode = state.layout.themeMode || 'auto';
  const dt = state.detectedTheme || {};
  let skin = mode;
  if (mode === 'auto') {
    if (dt.plugin === 'obsidian-prism') {
      skin = theme === 'dark' ? 'obsidian-prism' : 'crystal';
    } else {
      skin = 'host';
    }
  }
  docEl.setAttribute('data-skin', skin);
  docEl.setAttribute('data-corners', dt.cornerStyle || 'balanced');
  docEl.setAttribute('data-motion', dt.motionLevel || 'subtle');
}

function hydrateBootstrap(data) {
  if (!data || !Array.isArray(data.conversations)) return;
  state.conversations = data.conversations;
  state.convMap = new Map(data.conversations.map((c) => [c.id, c]));
  state.projects = Array.isArray(data.projects) ? data.projects : [];
  state.apiConnected = Boolean(data.apiConnected);
  if (data.detectedTheme) {
    state.detectedTheme = data.detectedTheme;
    if (!state.hostTheme && data.detectedTheme.hostThemeMode) {
      state.hostTheme = data.detectedTheme.hostThemeMode;
    }
  }
  if (data.remoteControl) {
    state.remoteControl = data.remoteControl;
  }
  if (data.layout && data.layout.root) {
    state.layout = {
      workspaceMode: 'sidebar-detach',
      detachMode: 'auto',
      remoteControlUrl: '',
      themeMode: 'auto',
      language: 'auto',
      drawerOpen: true,
      floatingWindows: [],
      ...data.layout,
    };
  }
  if (data.focusConversationId) {
    const res = openTabInPane(state.layout.root, state.layout.activePaneId, data.focusConversationId);
    state.layout.root = res.root;
    state.layout.activePaneId = res.activePaneId;
  }
  // Ensure at least 1 tab is open if conversations exist and pane is completely empty
  const open = allOpenTabs(state.layout.root);
  if (open.length === 0 && state.conversations.length > 0) {
    const initial = state.conversations.slice(0, 3).map((c) => c.id);
    state.layout.root = { type: 'pane', id: 'pane-1', tabs: initial, activeTab: initial[0] };
    state.layout.activePaneId = 'pane-1';
  }
  applyAdaptiveSkin();
  render();
  loadVisibleTranscripts(false);
}

function getVisibleConversationIds() {
  const ids = new Set();
  for (const pane of listPanes(state.layout.root)) {
    if (pane.activeTab) ids.add(pane.activeTab);
  }
  for (const fw of state.layout.floatingWindows || []) {
    if (fw.convId) ids.add(fw.convId);
  }
  return Array.from(ids);
}

async function fetchTranscript(convId, force = false) {
  if (!convId) return;
  const entry = state.transcripts.get(convId);
  if (entry?.loading) return;
  if (!force && entry?.data) return;

  state.transcripts.set(convId, { loading: true, data: entry?.data || null });
  if (!entry?.data) render();

  try {
    const data = await callServer('app_get_transcript', { conversationId: convId, maxMessages: 80 });
    const prevCount = entry?.data?.totalSteps;
    state.transcripts.set(convId, { loading: false, data });
    if (force && prevCount === data.totalSteps && entry?.data?.runState === data.runState) {
      return;
    }
    render();
  } catch {
    state.transcripts.set(convId, { loading: false, data: entry?.data || { messages: [], runState: 'RUN_STATE_IDLE' } });
    render();
  }
}

function loadVisibleTranscripts(force = false) {
  for (const cid of getVisibleConversationIds()) {
    fetchTranscript(cid, force);
  }
}

async function refreshAll(silent = false) {
  try {
    const data = await callServer('app_bootstrap', { pageSize: 60 });
    if (Array.isArray(data.conversations)) {
      state.conversations = data.conversations;
      state.convMap = new Map(data.conversations.map((c) => [c.id, c]));
      state.apiConnected = Boolean(data.apiConnected);
      if (data.detectedTheme) {
        state.detectedTheme = data.detectedTheme;
        applyAdaptiveSkin();
      }
      if (Array.isArray(data.pendingDockIds) && data.pendingDockIds.length > 0) {
        for (const cid of data.pendingDockIds) {
          const opened = openTabInPane(state.layout.root, state.layout.activePaneId, cid);
          state.layout.root = opened.root;
          state.layout.activePaneId = opened.activePaneId;
        }
        scheduleSaveLayout();
        render();
      } else if (!silent) {
        render();
      }
      loadVisibleTranscripts(true);
    }
  } catch {
    // Ignore transient poll errors
  }
}

async function detachToOsWindow(convId, fromPaneId = null, overrideMode = null) {
  if (!convId && overrideMode !== 'remote_tab' && overrideMode !== 'remote_app') return;
  const skin = document.documentElement.getAttribute('data-skin') || 'crystal';
  const theme = document.documentElement.getAttribute('data-theme') || 'light';
  const res = await callServer('app_open_os_window', {
    conversationId: convId,
    title: convTitle(convId),
    skin,
    theme,
    lang: lang(),
    alwaysOnTop: false,
    width: 600,
    height: 750,
    detachMode: overrideMode || state.layout.detachMode || 'auto',
    remoteControlUrl: state.layout.remoteControlUrl || '',
  }).catch(() => ({ ok: false }));

  if (res?.ok && fromPaneId) {
    const panes = listPanes(state.layout.root);
    const src = findPane(state.layout.root, fromPaneId);
    if (src && (src.tabs.length > 1 || panes.length > 1)) {
      const closed = closeTabInPane(state.layout.root, fromPaneId, convId);
      state.layout.root = closed.root;
      state.layout.activePaneId = closed.activePaneId;
      scheduleSaveLayout();
      render();
    }
  }
}

async function quickSendInPane(paneId, sourceConvId, text) {
  const msg = (text || '').trim();
  if (!msg) return;
  const res = await callServer('app_send_message', {
    message: msg,
    sourceConversationId: sourceConvId || '',
    mode: sourceConvId ? 'continue' : 'new',
    model: 'flash',
  }).catch(() => ({ ok: false }));
  if (res?.ok && res.conversationId) {
    const opened = openTabInPane(state.layout.root, paneId, res.conversationId);
    state.layout.root = opened.root;
    state.layout.activePaneId = opened.activePaneId;
    scheduleSaveLayout();
    await refreshAll();
    fetchTranscript(res.conversationId, true);
  }
}

function popOutConversation(convId, fromPaneId = null) {
  if (!convId) return;
  const existing = (state.layout.floatingWindows || []).find((w) => w.convId === convId);
  if (existing) {
    state.maxZ += 1;
    existing.z = state.maxZ;
    scheduleSaveLayout();
    render();
    return;
  }
  if (fromPaneId) {
    const panes = listPanes(state.layout.root);
    const src = findPane(state.layout.root, fromPaneId);
    if (src && (src.tabs.length > 1 || panes.length > 1)) {
      const closed = closeTabInPane(state.layout.root, fromPaneId, convId);
      state.layout.root = closed.root;
      state.layout.activePaneId = closed.activePaneId;
    }
  }
  const offset = ((state.layout.floatingWindows || []).length % 5) * 28;
  state.maxZ += 1;
  state.layout.floatingWindows = [
    ...(state.layout.floatingWindows || []),
    {
      id: `fw-${Date.now().toString(36)}`,
      convId,
      x: 90 + offset,
      y: 66 + offset,
      w: 500,
      h: 460,
      z: state.maxZ,
    },
  ];
  scheduleSaveLayout();
  render();
  fetchTranscript(convId, false);
}

function dockFloatingWindow(floatId, targetPaneId = null) {
  const list = state.layout.floatingWindows || [];
  const fw = list.find((w) => w.id === floatId);
  if (!fw) return;
  state.layout.floatingWindows = list.filter((w) => w.id !== floatId);
  const res = openTabInPane(state.layout.root, targetPaneId || state.layout.activePaneId, fw.convId);
  state.layout.root = res.root;
  state.layout.activePaneId = res.activePaneId;
  scheduleSaveLayout();
  render();
  fetchTranscript(fw.convId, false);
}

function closeFloatingWindow(floatId) {
  state.layout.floatingWindows = (state.layout.floatingWindows || []).filter((w) => w.id !== floatId);
  scheduleSaveLayout();
  render();
}

function setWorkspaceMode(mode) {
  state.layout.workspaceMode = mode;
  state.layout.drawerOpen = mode === 'sidebar-detach';
  scheduleSaveLayout();
  render();
}

function convTitle(convId) {
  const c = state.convMap.get(convId);
  if (c?.title) return c.title;
  const tr = state.transcripts.get(convId)?.data;
  if (tr?.title) return tr.title;
  return convId ? convId.slice(0, 10) : 'Untitled';
}

function convRunState(convId) {
  const c = state.convMap.get(convId);
  if (c?.runState) return c.runState;
  return state.transcripts.get(convId)?.data?.runState || 'RUN_STATE_IDLE';
}

function statusDotClass(runState) {
  if (runState === 'RUN_STATE_RUNNING') return 'status-dot running';
  if (runState === 'RUN_STATE_CANCELLING') return 'status-dot cancelling';
  return 'status-dot';
}

function renderMessagesHtml(convId, L) {
  const entry = state.transcripts.get(convId);
  if (!entry || (entry.loading && !entry.data)) {
    return `<div class="empty-state"><p>${escapeHtml(t(L, 'loadingTranscript'))}</p></div>`;
  }
  const msgs = entry.data?.messages || [];
  if (msgs.length === 0) {
    return `<div class="empty-state"><p>${escapeHtml(t(L, 'emptyTranscript'))}</p></div>`;
  }
  return msgs
    .map((m) => {
      if (m.role === 'user') {
        return `<div class="msg user"><div class="msg-body">${renderMarkdown(m.text)}</div></div>`;
      }
      if (m.role === 'activity') {
        const pills = (m.tools || []).slice(0, 12).map((n) => `<span class="tool-pill">${escapeHtml(n)}</span>`).join('');
        const extra = (m.tools || []).length > 12 ? `<span class="tool-pill">+${m.tools.length - 12}</span>` : '';
        return `<div class="msg activity"><div><strong>${escapeHtml(t(L, 'toolsLabel'))}</strong></div><div class="tool-pills">${pills}${extra}</div></div>`;
      }
      const thinkHtml = m.thinking
        ? `<details class="thinking-box"><summary>${escapeHtml(t(L, 'thinkingLabel'))}</summary><p>${escapeHtml(m.thinking)}</p></details>`
        : '';
      const toolsHtml =
        m.tools && m.tools.length
          ? `<div class="tool-pills">${m.tools.map((n) => `<span class="tool-pill">${escapeHtml(n)}</span>`).join('')}</div>`
          : '';
      const modelTag = m.model ? `<span>${escapeHtml(m.model)}</span>` : '';
      return `<div class="msg assistant">
        <div class="msg-head">${modelTag}<span>${escapeHtml((m.timestamp || '').replace('T', ' ').slice(0, 16))}</span></div>
        ${thinkHtml}
        <div class="msg-body">${renderMarkdown(m.text)}</div>
        ${toolsHtml}
      </div>`;
    })
    .join('');
}

function renderPaneNode(pane, L) {
  const isActivePane = state.layout.activePaneId === pane.id;
  const tabsHtml = (pane.tabs || [])
    .map((cid, idx) => {
      const isActiveTab = pane.activeTab === cid;
      const rs = convRunState(cid);
      const c = state.convMap.get(cid);
      const pinMark = c?.pinned ? '📌 ' : '';
      return `<div class="chrome-tab ${isActiveTab ? 'active' : ''}" draggable="true" data-tab-conv="${escapeHtml(cid)}" data-pane-id="${escapeHtml(pane.id)}" data-tab-index="${idx}" title="${escapeHtml(convTitle(cid))}">
        <span class="${statusDotClass(rs)}"></span>
        <span class="tab-title">${pinMark}${escapeHtml(convTitle(cid))}</span>
        <button class="tab-close" type="button" data-close-tab="${escapeHtml(cid)}" data-pane-id="${escapeHtml(pane.id)}" title="${escapeHtml(t(L, 'closeTab'))}">×</button>
      </div>`;
    })
    .join('');

  const activeId = pane.activeTab;
  const activeConv = activeId ? state.convMap.get(activeId) : null;
  const activeRs = activeId ? convRunState(activeId) : 'RUN_STATE_IDLE';
  const isRunning = activeRs === 'RUN_STATE_RUNNING';
  const trData = activeId ? state.transcripts.get(activeId)?.data : null;

  let bodyHtml = '';
  if (!activeId) {
    bodyHtml = `<div class="empty-state">
      <h3>${escapeHtml(t(L, 'emptyPaneTitle'))}</h3>
      <p>${escapeHtml(t(L, 'emptyPaneSub'))}</p>
      <button class="icon-btn primary" type="button" data-action="open-new-modal">+ ${escapeHtml(t(L, 'newChat'))}</button>
    </div>`;
  } else {
    const projectBadge = activeConv?.projectName ? `<span class="badge">${escapeHtml(activeConv.projectName)}</span>` : '';
    const msgCount = trData ? `<span class="badge">${escapeHtml(t(L, 'messagesCount', { n: trData.messageCount ?? trData.messages?.length ?? 0 }))}</span>` : '';
    bodyHtml = `
      <div class="pane-bar">
        <div class="pane-meta">
          <span class="badge ${isRunning ? 'running' : ''}">
            <span class="${statusDotClass(activeRs)}"></span>
            ${escapeHtml(t(L, isRunning ? 'runningBadge' : 'idleBadge'))}
          </span>
          ${projectBadge}
          ${msgCount}
        </div>
        <div class="pane-actions">
          <button class="tiny-btn" type="button" data-remote-conv="${escapeHtml(activeId)}" data-pane-id="${escapeHtml(pane.id)}" title="${escapeHtml(t(L, 'popOutRemote'))}">💬</button>
          <button class="tiny-btn" type="button" data-oswin-conv="${escapeHtml(activeId)}" data-pane-id="${escapeHtml(pane.id)}" title="${escapeHtml(t(L, 'popOutDesktop'))}">⧉</button>
          <button class="tiny-btn" type="button" data-pane-split-right="${escapeHtml(pane.id)}" data-conv-id="${escapeHtml(activeId)}" title="${escapeHtml(t(L, 'splitRightBtn'))}">◫</button>
          <button class="tiny-btn" type="button" data-pane-split-down="${escapeHtml(pane.id)}" data-conv-id="${escapeHtml(activeId)}" title="${escapeHtml(t(L, 'splitDownBtn'))}">⬓</button>
          <button class="tiny-btn" type="button" data-popout-conv="${escapeHtml(activeId)}" data-pane-id="${escapeHtml(pane.id)}" title="${escapeHtml(t(L, 'popOut'))}">↗</button>
          <button class="tiny-btn" type="button" data-refresh-conv="${escapeHtml(activeId)}" title="${escapeHtml(t(L, 'refresh'))}">↻</button>
        </div>
      </div>
      <div class="messages-scroll" data-scroll-pane="${escapeHtml(pane.id)}" data-scroll-conv="${escapeHtml(activeId)}">
        ${renderMessagesHtml(activeId, L)}
      </div>
      <form class="pane-composer" data-pane-send="${escapeHtml(pane.id)}" data-source-conv="${escapeHtml(activeId)}">
        <input class="pane-input" name="msg" placeholder="${escapeHtml(t(L, 'quickSendPlaceholder'))}" autocomplete="off" />
        <button class="icon-btn primary" type="submit">${escapeHtml(t(L, 'sendBtn'))}</button>
      </form>`;
  }

  let dropOverlayHtml = '';
  if (state.dropHover && state.dropHover.paneId === pane.id) {
    const z = state.dropHover.zone;
    const labelMap = {
      left: t(L, 'splitLeft'),
      right: t(L, 'splitRight'),
      top: t(L, 'splitTop'),
      bottom: t(L, 'splitBottom'),
      center: t(L, 'mergeHere'),
    };
    dropOverlayHtml = `<div class="drop-overlay"><div class="drop-preview ${z}">${escapeHtml(labelMap[z] || '')}</div></div>`;
  }

  return `<div class="pane ${isActivePane ? 'active-pane' : ''}" data-pane="${escapeHtml(pane.id)}">
    <div class="tab-strip" data-tab-strip="${escapeHtml(pane.id)}">
      ${tabsHtml}
      <button class="tab-add-btn" type="button" data-add-in-pane="${escapeHtml(pane.id)}" title="${escapeHtml(t(L, 'newChat'))}">+</button>
    </div>
    <div class="pane-content" data-pane-drop="${escapeHtml(pane.id)}">
      ${bodyHtml}
      ${dropOverlayHtml}
    </div>
  </div>`;
}

function renderSplitTree(node, L) {
  if (!node) return '';
  if (node.type === 'pane') return renderPaneNode(node, L);
  const dir = node.direction === 'column' ? 'column' : 'row';
  const sizes = node.sizes || node.children.map(() => 100 / node.children.length);
  const parts = [];
  node.children.forEach((child, idx) => {
    parts.push(`<div class="split-child" style="flex: 0 0 calc(${sizes[idx]}% - ${((node.children.length - 1) * 7) / node.children.length}px)">${renderSplitTree(child, L)}</div>`);
    if (idx < node.children.length - 1) {
      parts.push(`<div class="splitter ${dir}" data-split-id="${escapeHtml(node.id)}" data-split-dir="${dir}" data-split-idx="${idx}"></div>`);
    }
  });
  return `<div class="split-node ${dir}" data-split-container="${escapeHtml(node.id)}">${parts.join('')}</div>`;
}

function renderDrawer(L) {
  const openSet = new Set(allOpenTabs(state.layout.root));
  for (const fw of state.layout.floatingWindows || []) openSet.add(fw.convId);

  const q = state.search.trim().toLowerCase();
  const filtered = state.conversations.filter((c) => {
    if (state.filter === 'running' && c.runState !== 'RUN_STATE_RUNNING') return false;
    if (state.filter === 'starred' && !c.starred) return false;
    if (state.filter === 'pinned' && !c.pinned) return false;
    if (q) {
      const hay = `${c.title || ''} ${c.summary || ''} ${c.projectName || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const itemsHtml = filtered
    .map((c) => {
      const isOpen = openSet.has(c.id);
      const flags = `${c.pinned ? '📌 ' : ''}${c.starred ? '★ ' : ''}`;
      return `<div class="conv-item ${isOpen ? 'is-open' : ''}" draggable="true" data-drawer-conv="${escapeHtml(c.id)}">
        <div class="conv-row-top">
          <span class="${statusDotClass(c.runState)}"></span>
          <span class="conv-title" title="${escapeHtml(c.title)}">${flags}${escapeHtml(c.title)}</span>
        </div>
        <div class="conv-meta">
          <span>${escapeHtml(c.projectName || 'Global')}</span>
          <span class="conv-quick">
            <button class="mini-act" type="button" data-oswin-conv="${escapeHtml(c.id)}" title="${escapeHtml(t(L, 'popOutDesktop'))}">⧉</button>
            <button class="mini-act" type="button" data-drawer-split="${escapeHtml(c.id)}" title="${escapeHtml(t(L, 'openSplit'))}">◫</button>
            <button class="mini-act" type="button" data-popout-conv="${escapeHtml(c.id)}" title="${escapeHtml(t(L, 'popOut'))}">↗</button>
          </span>
        </div>
      </div>`;
    })
    .join('');

  return `<aside class="drawer ${state.layout.drawerOpen ? '' : 'collapsed'}">
    <div class="drawer-head">
      <input class="search-input" id="searchInput" type="search" value="${escapeHtml(state.search)}" placeholder="${escapeHtml(t(L, 'searchPlaceholder'))}" />
      <div class="filter-row">
        ${['all', 'running', 'pinned', 'starred']
          .map(
            (f) =>
              `<button class="filter-chip ${state.filter === f ? 'active' : ''}" type="button" data-filter="${f}">${escapeHtml(t(L, f))}</button>`
          )
          .join('')}
      </div>
    </div>
    <div class="drawer-list">${itemsHtml}</div>
  </aside>`;
}

function renderFloatingWindows(L) {
  return (state.layout.floatingWindows || [])
    .map((fw) => {
      const rs = convRunState(fw.convId);
      return `<div class="floating-win" data-float-win="${escapeHtml(fw.id)}" style="left:${fw.x}px;top:${fw.y}px;width:${fw.w}px;height:${fw.h}px;z-index:${fw.z || 40}">
        <div class="floating-head" data-float-drag="${escapeHtml(fw.id)}" draggable="true" data-tab-conv="${escapeHtml(fw.convId)}" data-from-float="${escapeHtml(fw.id)}">
          <div class="floating-title">
            <span class="${statusDotClass(rs)}"></span>
            <span>${escapeHtml(convTitle(fw.convId))}</span>
          </div>
          <div class="pane-actions">
            <button class="tiny-btn" type="button" data-dock-float="${escapeHtml(fw.id)}" title="${escapeHtml(t(L, 'dockBack'))}">↙ ${escapeHtml(t(L, 'dockBack'))}</button>
            <button class="tiny-btn" type="button" data-refresh-conv="${escapeHtml(fw.convId)}" title="${escapeHtml(t(L, 'refresh'))}">↻</button>
            <button class="tiny-btn" type="button" data-close-float="${escapeHtml(fw.id)}">×</button>
          </div>
        </div>
        <div class="messages-scroll" data-scroll-float="${escapeHtml(fw.id)}" data-scroll-conv="${escapeHtml(fw.convId)}">
          ${renderMessagesHtml(fw.convId, L)}
        </div>
        <div class="resize-handle" data-float-resize="${escapeHtml(fw.id)}"></div>
      </div>`;
    })
    .join('');
}

function renderContextMenu(L) {
  const m = state.ctxMenu;
  if (!m) return '';
  const c = state.convMap.get(m.convId);
  const pinned = Boolean(c?.pinned);
  const starred = Boolean(c?.starred);
  return `<div class="ctx-menu" style="left:${Math.min(m.x, window.innerWidth - 240)}px;top:${Math.min(m.y, window.innerHeight - 360)}px">
    <button class="ctx-item" data-ctx="remote-app">💬 ${escapeHtml(t(L, 'popOutRemote'))}</button>
    <button class="ctx-item" data-ctx="os-window">⧉ ${escapeHtml(t(L, 'popOutDesktop'))}</button>
    <button class="ctx-item" data-ctx="remote-tab">🌐 ${escapeHtml(t(L, 'openChromeTab'))}</button>
    <div class="ctx-sep"></div>
    <button class="ctx-item" data-ctx="split-right">◫ ${escapeHtml(t(L, 'splitRightBtn'))}</button>
    <button class="ctx-item" data-ctx="split-down">⬓ ${escapeHtml(t(L, 'splitDownBtn'))}</button>
    <button class="ctx-item" data-ctx="popout">↗ ${escapeHtml(t(L, 'popOut'))}</button>
    <div class="ctx-sep"></div>
    <button class="ctx-item" data-ctx="rename">✎ ${escapeHtml(t(L, 'rename'))}</button>
    <button class="ctx-item" data-ctx="pin">${pinned ? '✕ ' + escapeHtml(t(L, 'unpin')) : '📌 ' + escapeHtml(t(L, 'pin'))}</button>
    <button class="ctx-item" data-ctx="star">${starred ? '☆ ' + escapeHtml(t(L, 'unstar')) : '★ ' + escapeHtml(t(L, 'star'))}</button>
    <button class="ctx-item" data-ctx="archive">⌧ ${escapeHtml(t(L, 'archive'))}</button>
    ${
      m.paneId
        ? `<div class="ctx-sep"></div>
           <button class="ctx-item" data-ctx="close-tab">× ${escapeHtml(t(L, 'closeTab'))}</button>
           <button class="ctx-item" data-ctx="close-others">${escapeHtml(t(L, 'closeOthers'))}</button>`
        : ''
    }
  </div>`;
}

function renderNewChatModal(L) {
  if (!state.showNewModal) return '';
  const projOpts = (state.projects.length ? state.projects : [{ id: 'outside-of-project', name: 'Global' }])
    .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`)
    .join('');
  return `<div class="modal-mask" id="modalMask">
    <form class="modal-card" id="newChatForm">
      <h3>${escapeHtml(t(L, 'modalNewTitle'))}</h3>
      <div class="field">
        <label>${escapeHtml(t(L, 'fieldTitle'))}</label>
        <input name="title" placeholder="e.g. API Refactor" />
      </div>
      <div class="field">
        <label>${escapeHtml(t(L, 'fieldProject'))}</label>
        <select name="projectId">${projOpts}</select>
      </div>
      <div class="field">
        <label>${escapeHtml(t(L, 'fieldModel'))}</label>
        <select name="model">
          <option value="flash">Flash (Fast)</option>
          <option value="pro">Pro (Deep)</option>
          <option value="flash_lite">Flash Lite</option>
        </select>
      </div>
      <div class="field">
        <label>${escapeHtml(t(L, 'fieldPrompt'))}</label>
        <textarea name="prompt" placeholder="..."></textarea>
      </div>
      <div class="modal-actions">
        <button class="icon-btn" type="button" data-action="close-modal">${escapeHtml(t(L, 'cancel'))}</button>
        <button class="icon-btn primary" type="submit" ${state.creatingChat ? 'disabled' : ''}>${escapeHtml(t(L, state.creatingChat ? 'creating' : 'create'))}</button>
      </div>
    </form>
  </div>`;
}

function renderSettingsModal(L) {
  if (!state.showSettingsModal) return '';
  const rc = state.remoteControl || {};
  const dm = state.layout.detachMode || 'auto';
  const rcStatus = rc.enabled
    ? `✓ Remote Control ON (${rc.hostname || 'local'})`
    : 'Remote Control OFF (enable in Antigravity Settings → Application)';
  return `<div class="modal-mask" id="settingsModalMask">
    <form class="modal-card" id="settingsForm">
      <h3>⚙ ${escapeHtml(t(L, 'settingsTitle'))}</h3>
      <div class="hint-box">
        <div><strong>${escapeHtml(rcStatus)}</strong></div>
        <div style="margin-top:4px">
          <button class="tiny-btn" type="button" data-action="open-rc-dashboard">🌐 ${escapeHtml(t(L, 'openDashboard'))}</button>
        </div>
      </div>
      <div class="field">
        <label>${escapeHtml(t(L, 'remoteUrlLabel'))}</label>
        <input name="remoteControlUrl" value="${escapeHtml(state.layout.remoteControlUrl || '')}" placeholder="${escapeHtml(t(L, 'remoteUrlPlaceholder'))}" />
      </div>
      <div class="field">
        <label>${escapeHtml(t(L, 'detachModeLabel'))}</label>
        <select name="detachMode">
          <option value="auto" ${dm === 'auto' ? 'selected' : ''}>${escapeHtml(t(L, 'detachAuto'))}</option>
          <option value="remote_app" ${dm === 'remote_app' ? 'selected' : ''}>${escapeHtml(t(L, 'detachRemoteApp'))}</option>
          <option value="native" ${dm === 'native' ? 'selected' : ''}>${escapeHtml(t(L, 'detachNative'))}</option>
          <option value="remote_tab" ${dm === 'remote_tab' ? 'selected' : ''}>${escapeHtml(t(L, 'detachRemoteTab'))}</option>
        </select>
      </div>
      <div class="modal-actions">
        <button class="icon-btn" type="button" data-action="close-settings">${escapeHtml(t(L, 'cancel'))}</button>
        <button class="icon-btn primary" type="submit">${escapeHtml(t(L, 'save'))}</button>
      </div>
    </form>
  </div>`;
}

function captureScrollPositions() {
  const map = new Map();
  document.querySelectorAll('.messages-scroll').forEach((el) => {
    const key = el.dataset.scrollPane || el.dataset.scrollFloat;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
    map.set(key, { top: el.scrollTop, atBottom });
  });
  return map;
}

function restoreScrollPositions(map) {
  document.querySelectorAll('.messages-scroll').forEach((el) => {
    const key = el.dataset.scrollPane || el.dataset.scrollFloat;
    const saved = map.get(key);
    if (!saved || saved.atBottom) {
      el.scrollTop = el.scrollHeight;
    } else {
      el.scrollTop = saved.top;
    }
  });
}

function render() {
  const rootEl = document.getElementById('app');
  if (!rootEl) return;
  const scrollMap = captureScrollPositions();
  const focusSearch = document.activeElement?.id === 'searchInput';
  const searchSel = focusSearch ? document.activeElement.selectionStart : null;

  const L = lang();
  const dt = state.detectedTheme || {};
  const adaptBadge =
    dt.plugin === 'obsidian-prism'
      ? `<span class="adapt-pill">✦ ${escapeHtml(t(L, 'adaptivePrefix'))} · ${escapeHtml(dt.displayName)}</span>`
      : '';

  const langOpts = `<option value="auto" ${state.layout.language === 'auto' ? 'selected' : ''}>🌐 Auto</option>` +
    SUPPORTED_LANGS.map((code) => `<option value="${code}" ${state.layout.language === code ? 'selected' : ''}>${escapeHtml(LANG_NAMES[code])}</option>`).join('');

  const themeMode = state.layout.themeMode || 'auto';
  const themeOpts = [
    ['auto', t(L, 'themeAuto')],
    ['crystal', t(L, 'themeCrystal')],
    ['obsidian-prism', t(L, 'themeObsidian')],
    ['chrome', t(L, 'themeChrome')],
    ['host', t(L, 'themeHost')],
  ]
    .map(([v, label]) => `<option value="${v}" ${themeMode === v ? 'selected' : ''}>${escapeHtml(label)}</option>`)
    .join('');

  rootEl.innerHTML = `<div class="shell">
    <header class="topbar">
      <div class="tb-group">
        <button class="icon-btn" type="button" data-action="toggle-drawer" title="${escapeHtml(t(L, 'toggleDrawer'))}">☰</button>
        <span class="brand"><span class="brand-dot"></span>TabDeck</span>
        ${adaptBadge}
        <div class="seg" role="group">
          <button type="button" class="${state.layout.workspaceMode === 'chrome-tabs' ? 'active' : ''}" data-mode="chrome-tabs">${escapeHtml(t(L, 'modeChrome'))}</button>
          <button type="button" class="${state.layout.workspaceMode !== 'chrome-tabs' ? 'active' : ''}" data-mode="sidebar-detach">${escapeHtml(t(L, 'modeSidebar'))}</button>
        </div>
      </div>

      <div class="tb-group">
        <button class="icon-btn" type="button" data-preset="single" title="${escapeHtml(t(L, 'layoutSingle'))}">▭</button>
        <button class="icon-btn" type="button" data-preset="split-2" title="${escapeHtml(t(L, 'layoutSplit2'))}">◫</button>
        <button class="icon-btn" type="button" data-preset="split-3" title="${escapeHtml(t(L, 'layoutSplit3'))}">⫴</button>
        <button class="icon-btn" type="button" data-preset="grid-2x2" title="${escapeHtml(t(L, 'layoutGrid4'))}">⊞</button>
        <select class="select-ctl" id="themeSelect">${themeOpts}</select>
        <select class="select-ctl" id="langSelect">${langOpts}</select>
        <button class="icon-btn" type="button" data-action="open-settings" title="${escapeHtml(t(L, 'settingsTitle'))}">⚙</button>
        <button class="icon-btn" type="button" data-action="refresh" title="${escapeHtml(t(L, 'refresh'))}">↻</button>
        <button class="icon-btn primary" type="button" data-action="open-new-modal">+ ${escapeHtml(t(L, 'newChat'))}</button>
      </div>
    </header>

    <div class="workspace-body" id="workspaceBody">
      ${renderDrawer(L)}
      <main class="canvas-stage" id="canvasStage">
        ${renderSplitTree(state.layout.root, L)}
        ${renderFloatingWindows(L)}
      </main>
    </div>

    <footer class="statusbar">
      <span>${escapeHtml(state.apiConnected ? t(L, 'readonlyHint') : t(L, 'syncNotice'))}</span>
      <span>${escapeHtml(t(L, 'dragHint'))}</span>
    </footer>

    ${renderContextMenu(L)}
    ${renderNewChatModal(L)}
    ${renderSettingsModal(L)}
  </div>`;

  restoreScrollPositions(scrollMap);
  if (focusSearch) {
    const inp = document.getElementById('searchInput');
    if (inp) {
      inp.focus();
      if (searchSel !== null) inp.setSelectionRange(searchSel, searchSel);
    }
  }
  bindEvents();
}

function computeDropZone(rect, clientX, clientY) {
  const rx = (clientX - rect.left) / Math.max(rect.width, 1);
  const ry = (clientY - rect.top) / Math.max(rect.height, 1);
  if (rx < 0.27) return 'left';
  if (rx > 0.73) return 'right';
  if (ry < 0.24) return 'top';
  if (ry > 0.76) return 'bottom';
  return 'center';
}

function bindEvents() {
  const rootEl = document.getElementById('app');
  if (!rootEl) return;

  // Search input
  const searchInp = document.getElementById('searchInput');
  if (searchInp) {
    searchInp.addEventListener('input', (e) => {
      state.search = e.target.value;
      render();
    });
  }

  // Theme & Language dropdowns
  document.getElementById('themeSelect')?.addEventListener('change', (e) => {
    state.layout.themeMode = e.target.value;
    applyAdaptiveSkin();
    scheduleSaveLayout();
    render();
  });
  document.getElementById('langSelect')?.addEventListener('change', (e) => {
    state.layout.language = e.target.value;
    scheduleSaveLayout();
    render();
  });

  // Settings modal form
  document.getElementById('settingsForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    state.layout.remoteControlUrl = String(fd.get('remoteControlUrl') || '').trim();
    state.layout.detachMode = String(fd.get('detachMode') || 'auto');
    state.showSettingsModal = false;
    scheduleSaveLayout();
    render();
  });

  // Inline pane quick-send forms
  rootEl.querySelectorAll('[data-pane-send]').forEach((form) => {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const inp = form.querySelector('input[name="msg"]');
      const btn = form.querySelector('button[type="submit"]');
      const text = (inp?.value || '').trim();
      if (!text) return;
      if (btn) btn.disabled = true;
      await quickSendInPane(form.dataset.paneSend, form.dataset.sourceConv, text);
      if (inp) inp.value = '';
      if (btn) btn.disabled = false;
    });
  });

  // New conversation modal form
  document.getElementById('newChatForm')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    state.creatingChat = true;
    render();
    try {
      const res = await callServer('app_create_conversation', {
        title: String(fd.get('title') || ''),
        projectId: String(fd.get('projectId') || ''),
        model: String(fd.get('model') || 'flash'),
        prompt: String(fd.get('prompt') || ''),
      });
      state.creatingChat = false;
      state.showNewModal = false;
      const newId = res?.conversation?.id;
      if (newId) {
        const opened = openTabInPane(state.layout.root, state.layout.activePaneId, newId);
        state.layout.root = opened.root;
        state.layout.activePaneId = opened.activePaneId;
        scheduleSaveLayout();
      }
      await refreshAll();
    } catch {
      state.creatingChat = false;
      render();
    }
  });

  // Tab drag start & drag-out-of-window auto-detach (just like Chrome!)
  rootEl.querySelectorAll('[data-tab-conv]').forEach((el) => {
    el.addEventListener('dragstart', (e) => {
      const convId = el.dataset.tabConv;
      const fromPaneId = el.dataset.paneId || null;
      const fromFloatId = el.dataset.fromFloat || null;
      state.dragPayload = { convId, fromPaneId, fromFloatId };
      state.dragDroppedInside = false;
      e.dataTransfer?.setData('text/plain', convId);
      if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move';
    });
    el.addEventListener('dragend', (e) => {
      const drag = state.dragPayload;
      const droppedInside = state.dragDroppedInside;
      state.dragPayload = null;
      state.dragDroppedInside = false;
      if (state.dropHover) {
        state.dropHover = null;
        render();
      }
      if (!droppedInside && drag?.convId) {
        const outside =
          e.clientX <= 4 ||
          e.clientY <= 4 ||
          e.clientX >= window.innerWidth - 4 ||
          e.clientY >= window.innerHeight - 4;
        if (outside) {
          detachToOsWindow(drag.convId, drag.fromPaneId);
        }
      }
    });
  });

  // Drawer conversation drag start & drag-out-of-window auto-detach
  rootEl.querySelectorAll('[data-drawer-conv]').forEach((el) => {
    el.addEventListener('dragstart', (e) => {
      const convId = el.dataset.drawerConv;
      state.dragPayload = { convId, fromPaneId: null, fromFloatId: null };
      state.dragDroppedInside = false;
      e.dataTransfer?.setData('text/plain', convId);
      if (e.dataTransfer) e.dataTransfer.effectAllowed = 'copyMove';
    });
    el.addEventListener('dragend', (e) => {
      const drag = state.dragPayload;
      const droppedInside = state.dragDroppedInside;
      state.dragPayload = null;
      state.dragDroppedInside = false;
      if (state.dropHover) {
        state.dropHover = null;
        render();
      }
      if (!droppedInside && drag?.convId) {
        const outside =
          e.clientX <= 4 ||
          e.clientY <= 4 ||
          e.clientX >= window.innerWidth - 4 ||
          e.clientY >= window.innerHeight - 4;
        if (outside) {
          detachToOsWindow(drag.convId, null);
        }
      }
    });
  });

  // Tab reorder & strip merge drop
  rootEl.querySelectorAll('[data-tab-strip]').forEach((strip) => {
    const targetPaneId = strip.dataset.tabStrip;
    strip.addEventListener('dragover', (e) => {
      if (!state.dragPayload) return;
      e.preventDefault();
      strip.classList.add('drop-hover');
      const tabEl = e.target.closest?.('.chrome-tab');
      strip.querySelectorAll('.drag-over-tab').forEach((n) => n.classList.remove('drag-over-tab'));
      if (tabEl) tabEl.classList.add('drag-over-tab');
    });
    strip.addEventListener('dragleave', () => {
      strip.classList.remove('drop-hover');
      strip.querySelectorAll('.drag-over-tab').forEach((n) => n.classList.remove('drag-over-tab'));
    });
    strip.addEventListener('drop', (e) => {
      e.preventDefault();
      strip.classList.remove('drop-hover');
      const drag = state.dragPayload;
      state.dragDroppedInside = true;
      state.dragPayload = null;
      state.dropHover = null;
      if (!drag?.convId) return;
      if (drag.fromFloatId) {
        state.layout.floatingWindows = (state.layout.floatingWindows || []).filter((w) => w.id !== drag.fromFloatId);
      }
      const tabEl = e.target.closest?.('.chrome-tab');
      const insertIdx = tabEl ? Number(tabEl.dataset.tabIndex) : -1;
      const res = moveTabToPane(state.layout.root, drag.fromPaneId, drag.convId, targetPaneId, insertIdx);
      state.layout.root = res.root;
      state.layout.activePaneId = res.activePaneId;
      scheduleSaveLayout();
      render();
      fetchTranscript(drag.convId, false);
    });
  });

  // Pane body edge-split & center-merge drop
  rootEl.querySelectorAll('[data-pane-drop]').forEach((zoneEl) => {
    const targetPaneId = zoneEl.dataset.paneDrop;
    zoneEl.addEventListener('dragover', (e) => {
      if (!state.dragPayload) return;
      e.preventDefault();
      const zone = computeDropZone(zoneEl.getBoundingClientRect(), e.clientX, e.clientY);
      if (!state.dropHover || state.dropHover.paneId !== targetPaneId || state.dropHover.zone !== zone) {
        state.dropHover = { paneId: targetPaneId, zone };
        render();
      }
    });
    zoneEl.addEventListener('drop', (e) => {
      e.preventDefault();
      const drag = state.dragPayload;
      const zone = computeDropZone(zoneEl.getBoundingClientRect(), e.clientX, e.clientY);
      state.dragDroppedInside = true;
      state.dragPayload = null;
      state.dropHover = null;
      if (!drag?.convId) return;
      if (drag.fromFloatId) {
        state.layout.floatingWindows = (state.layout.floatingWindows || []).filter((w) => w.id !== drag.fromFloatId);
      }
      const res =
        zone === 'center'
          ? moveTabToPane(state.layout.root, drag.fromPaneId, drag.convId, targetPaneId, -1)
          : splitPaneWithTab(state.layout.root, drag.fromPaneId, drag.convId, targetPaneId, zone);
      state.layout.root = res.root;
      state.layout.activePaneId = res.activePaneId;
      scheduleSaveLayout();
      render();
      fetchTranscript(drag.convId, false);
    });
  });

  // Splitters drag-to-resize
  rootEl.querySelectorAll('.splitter').forEach((sp) => {
    sp.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      const splitId = sp.dataset.splitId;
      const dir = sp.dataset.splitDir;
      const idx = Number(sp.dataset.splitIdx);
      const container = sp.parentElement;
      if (!container) return;
      const rect = container.getBoundingClientRect();
      const totalPx = dir === 'row' ? rect.width : rect.height;
      const startPos = dir === 'row' ? e.clientX : e.clientY;
      // Locate current sizes
      let nodeRef = null;
      (function findSplit(n) {
        if (n.type === 'split') {
          if (n.id === splitId) nodeRef = n;
          else n.children.forEach(findSplit);
        }
      })(state.layout.root);
      if (!nodeRef) return;
      const origSizes = [...nodeRef.sizes];
      sp.classList.add('dragging');

      const onMove = (ev) => {
        const deltaPx = (dir === 'row' ? ev.clientX : ev.clientY) - startPos;
        const deltaPct = (deltaPx / Math.max(totalPx, 1)) * 100;
        const pairSum = origSizes[idx] + origSizes[idx + 1];
        const nextA = Math.max(18, Math.min(pairSum - 18, origSizes[idx] + deltaPct));
        const nextSizes = [...origSizes];
        nextSizes[idx] = +nextA.toFixed(2);
        nextSizes[idx + 1] = +(pairSum - nextA).toFixed(2);
        state.layout.root = updateSplitSizes(state.layout.root, splitId, nextSizes);
        // Fast DOM update without full rerender during drag
        const children = Array.from(container.children).filter((c) => c.classList.contains('split-child'));
        const gap = ((children.length - 1) * 7) / children.length;
        children.forEach((c, i) => {
          c.style.flex = `0 0 calc(${nextSizes[i]}% - ${gap}px)`;
        });
      };
      const onUp = () => {
        sp.classList.remove('dragging');
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        scheduleSaveLayout();
      };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
    });
  });

  // Floating window move & resize
  rootEl.querySelectorAll('[data-float-drag]').forEach((head) => {
    head.addEventListener('pointerdown', (e) => {
      if (e.target.closest('button')) return;
      const fid = head.dataset.floatDrag;
      const fw = (state.layout.floatingWindows || []).find((w) => w.id === fid);
      const winEl = head.closest('.floating-win');
      if (!fw || !winEl) return;
      state.maxZ += 1;
      fw.z = state.maxZ;
      winEl.style.zIndex = String(fw.z);
      const sx = e.clientX;
      const sy = e.clientY;
      const ox = fw.x;
      const oy = fw.y;
      const onMove = (ev) => {
        fw.x = Math.max(0, ox + (ev.clientX - sx));
        fw.y = Math.max(0, oy + (ev.clientY - sy));
        winEl.style.left = `${fw.x}px`;
        winEl.style.top = `${fw.y}px`;
      };
      const onUp = () => {
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        scheduleSaveLayout();
      };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
    });
  });

  rootEl.querySelectorAll('[data-float-resize]').forEach((handle) => {
    handle.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      e.stopPropagation();
      const fid = handle.dataset.floatResize;
      const fw = (state.layout.floatingWindows || []).find((w) => w.id === fid);
      const winEl = handle.closest('.floating-win');
      if (!fw || !winEl) return;
      const sx = e.clientX;
      const sy = e.clientY;
      const ow = fw.w;
      const oh = fw.h;
      const onMove = (ev) => {
        fw.w = Math.max(320, ow + (ev.clientX - sx));
        fw.h = Math.max(240, oh + (ev.clientY - sy));
        winEl.style.width = `${fw.w}px`;
        winEl.style.height = `${fw.h}px`;
      };
      const onUp = () => {
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        scheduleSaveLayout();
      };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
    });
  });
}

// Delegated global click, middle-click & right-click handlers
document.addEventListener('click', async (e) => {
  const target = e.target;
  if (!(target instanceof Element)) return;

  // Close context menu when clicking outside
  const ctxItem = target.closest('[data-ctx]');
  if (ctxItem && state.ctxMenu) {
    const action = ctxItem.dataset.ctx;
    const { convId, paneId } = state.ctxMenu;
    state.ctxMenu = null;
    if (action === 'remote-app') {
      detachToOsWindow(convId, paneId, 'remote_app');
    } else if (action === 'remote-tab') {
      detachToOsWindow(convId, paneId, 'remote_tab');
    } else if (action === 'os-window') {
      detachToOsWindow(convId, paneId, 'native');
    } else if (action === 'split-right') {
      const res = splitPaneWithTab(state.layout.root, paneId, convId, paneId || state.layout.activePaneId, 'right');
      state.layout.root = res.root;
      state.layout.activePaneId = res.activePaneId;
      scheduleSaveLayout();
      render();
      fetchTranscript(convId, false);
    } else if (action === 'split-down') {
      const res = splitPaneWithTab(state.layout.root, paneId, convId, paneId || state.layout.activePaneId, 'bottom');
      state.layout.root = res.root;
      state.layout.activePaneId = res.activePaneId;
      scheduleSaveLayout();
      render();
      fetchTranscript(convId, false);
    } else if (action === 'popout') {
      popOutConversation(convId, paneId);
    } else if (action === 'close-tab' && paneId) {
      const res = closeTabInPane(state.layout.root, paneId, convId);
      state.layout.root = res.root;
      state.layout.activePaneId = res.activePaneId;
      scheduleSaveLayout();
      render();
    } else if (action === 'close-others' && paneId) {
      const res = closeOtherTabsInPane(state.layout.root, paneId, convId);
      state.layout.root = res.root;
      state.layout.activePaneId = res.activePaneId;
      scheduleSaveLayout();
      render();
    } else if (action === 'rename') {
      const next = window.prompt(t(lang(), 'promptRename'), convTitle(convId));
      if (next && next.trim()) {
        await callServer('app_update_conversation', { conversationId: convId, annotations: { title: next.trim() } }).catch(() => {});
        await refreshAll();
      }
    } else if (action === 'pin') {
      const c = state.convMap.get(convId);
      await callServer('app_update_conversation', { conversationId: convId, annotations: { pinned: !c?.pinned } }).catch(() => {});
      await refreshAll();
    } else if (action === 'star') {
      const c = state.convMap.get(convId);
      await callServer('app_update_conversation', { conversationId: convId, annotations: { starred: !c?.starred } }).catch(() => {});
      await refreshAll();
    } else if (action === 'archive') {
      await callServer('app_update_conversation', { conversationId: convId, annotations: { archived: true } }).catch(() => {});
      if (paneId) {
        const res = closeTabInPane(state.layout.root, paneId, convId);
        state.layout.root = res.root;
        state.layout.activePaneId = res.activePaneId;
        scheduleSaveLayout();
      }
      await refreshAll();
    }
    return;
  }

  if (state.ctxMenu && !target.closest('.ctx-menu')) {
    state.ctxMenu = null;
    render();
  }

  // External link click inside markdown
  const linkEl = target.closest('.md-link');
  if (linkEl) {
    e.preventDefault();
    const url = linkEl.dataset.href;
    if (url && app.getHostCapabilities()?.openLinks) {
      app.openLink({ url }).catch(() => {});
    }
    return;
  }

  // Copy code button
  const copyBtn = target.closest('.copy-code-btn');
  if (copyBtn) {
    const code = copyBtn.closest('.code-block')?.querySelector('pre code')?.textContent || '';
    navigator.clipboard?.writeText(code).catch(() => {});
    copyBtn.textContent = t(lang(), 'copied');
    setTimeout(() => { copyBtn.textContent = t(lang(), 'copy'); }, 1200);
    return;
  }

  // Close tab
  const closeTabBtn = target.closest('[data-close-tab]');
  if (closeTabBtn) {
    e.stopPropagation();
    const res = closeTabInPane(state.layout.root, closeTabBtn.dataset.paneId, closeTabBtn.dataset.closeTab);
    state.layout.root = res.root;
    state.layout.activePaneId = res.activePaneId;
    scheduleSaveLayout();
    render();
    return;
  }

  // Activate tab
  const tabEl = target.closest('.chrome-tab');
  if (tabEl) {
    const res = activateTab(state.layout.root, tabEl.dataset.paneId, tabEl.dataset.tabConv);
    state.layout.root = res.root;
    state.layout.activePaneId = res.activePaneId;
    scheduleSaveLayout();
    render();
    fetchTranscript(tabEl.dataset.tabConv, false);
    return;
  }

  // Open Remote Control interactive window button
  const remoteBtn = target.closest('[data-remote-conv]');
  if (remoteBtn) {
    e.stopPropagation();
    detachToOsWindow(remoteBtn.dataset.remoteConv, remoteBtn.dataset.paneId || null, 'remote_app');
    return;
  }

  // Detach to independent OS Desktop Window button
  const osWinBtn = target.closest('[data-oswin-conv]');
  if (osWinBtn) {
    e.stopPropagation();
    detachToOsWindow(osWinBtn.dataset.oswinConv, osWinBtn.dataset.paneId || null);
    return;
  }

  // Pop-out button
  const popBtn = target.closest('[data-popout-conv]');
  if (popBtn) {
    e.stopPropagation();
    popOutConversation(popBtn.dataset.popoutConv, popBtn.dataset.paneId || null);
    return;
  }

  // Dock / close floating window
  const dockBtn = target.closest('[data-dock-float]');
  if (dockBtn) {
    dockFloatingWindow(dockBtn.dataset.dockFloat);
    return;
  }
  const closeFloatBtn = target.closest('[data-close-float]');
  if (closeFloatBtn) {
    closeFloatingWindow(closeFloatBtn.dataset.closeFloat);
    return;
  }

  // Quick split buttons inside pane header
  const splitRightBtn = target.closest('[data-pane-split-right]');
  if (splitRightBtn) {
    const paneId = splitRightBtn.dataset.paneSplitRight;
    const cid = splitRightBtn.dataset.convId;
    const pane = findPane(state.layout.root, paneId);
    const fromId = pane && pane.tabs.length > 1 ? paneId : null;
    const res = splitPaneWithTab(state.layout.root, fromId, cid, paneId, 'right');
    state.layout.root = res.root;
    state.layout.activePaneId = res.activePaneId;
    scheduleSaveLayout();
    render();
    return;
  }
  const splitDownBtn = target.closest('[data-pane-split-down]');
  if (splitDownBtn) {
    const paneId = splitDownBtn.dataset.paneSplitDown;
    const cid = splitDownBtn.dataset.convId;
    const pane = findPane(state.layout.root, paneId);
    const fromId = pane && pane.tabs.length > 1 ? paneId : null;
    const res = splitPaneWithTab(state.layout.root, fromId, cid, paneId, 'bottom');
    state.layout.root = res.root;
    state.layout.activePaneId = res.activePaneId;
    scheduleSaveLayout();
    render();
    return;
  }

  // Refresh single conversation
  const refConv = target.closest('[data-refresh-conv]');
  if (refConv) {
    fetchTranscript(refConv.dataset.refreshConv, true);
    return;
  }

  // Quick split from sidebar
  const drawerSplit = target.closest('[data-drawer-split]');
  if (drawerSplit) {
    e.stopPropagation();
    const cid = drawerSplit.dataset.drawerSplit;
    const res = splitPaneWithTab(state.layout.root, null, cid, state.layout.activePaneId, 'right');
    state.layout.root = res.root;
    state.layout.activePaneId = res.activePaneId;
    scheduleSaveLayout();
    render();
    fetchTranscript(cid, false);
    return;
  }

  // Click conversation in sidebar -> open as tab in active pane
  const drawerItem = target.closest('[data-drawer-conv]');
  if (drawerItem) {
    const cid = drawerItem.dataset.drawerConv;
    const res = openTabInPane(state.layout.root, state.layout.activePaneId, cid);
    state.layout.root = res.root;
    state.layout.activePaneId = res.activePaneId;
    scheduleSaveLayout();
    render();
    fetchTranscript(cid, false);
    return;
  }

  // Filter chips
  const filterBtn = target.closest('[data-filter]');
  if (filterBtn) {
    state.filter = filterBtn.dataset.filter;
    render();
    return;
  }

  // Mode toggle
  const modeBtn = target.closest('[data-mode]');
  if (modeBtn) {
    setWorkspaceMode(modeBtn.dataset.mode);
    return;
  }

  // Layout presets
  const presetBtn = target.closest('[data-preset]');
  if (presetBtn) {
    const fallback = state.conversations.map((c) => c.id);
    const res = applyPresetLayout(state.layout.root, presetBtn.dataset.preset, fallback);
    state.layout.root = res.root;
    state.layout.activePaneId = res.activePaneId;
    scheduleSaveLayout();
    render();
    loadVisibleTranscripts(false);
    return;
  }

  // Add tab button in pane -> open modal
  const addPaneBtn = target.closest('[data-add-in-pane]');
  if (addPaneBtn) {
    state.layout.activePaneId = addPaneBtn.dataset.addInPane;
    state.showNewModal = true;
    render();
    return;
  }

  // Toolbar actions
  const actionBtn = target.closest('[data-action]');
  if (actionBtn) {
    const act = actionBtn.dataset.action;
    if (act === 'toggle-drawer') {
      state.layout.drawerOpen = !state.layout.drawerOpen;
      scheduleSaveLayout();
      render();
    } else if (act === 'refresh') {
      refreshAll();
    } else if (act === 'open-new-modal') {
      state.showNewModal = true;
      render();
    } else if (act === 'close-modal') {
      state.showNewModal = false;
      render();
    } else if (act === 'open-settings') {
      state.showSettingsModal = true;
      render();
    } else if (act === 'close-settings') {
      state.showSettingsModal = false;
      render();
    } else if (act === 'open-rc-dashboard') {
      detachToOsWindow('', null, 'remote_tab');
    }
    return;
  }

  // Click pane body sets active pane
  const paneEl = target.closest('[data-pane]');
  if (paneEl && state.layout.activePaneId !== paneEl.dataset.pane) {
    state.layout.activePaneId = paneEl.dataset.pane;
    scheduleSaveLayout();
    render();
  }
});

// Middle-click Chrome tab to close
document.addEventListener('auxclick', (e) => {
  if (e.button !== 1) return;
  const tabEl = e.target instanceof Element ? e.target.closest('.chrome-tab') : null;
  if (!tabEl) return;
  e.preventDefault();
  const res = closeTabInPane(state.layout.root, tabEl.dataset.paneId, tabEl.dataset.tabConv);
  state.layout.root = res.root;
  state.layout.activePaneId = res.activePaneId;
  scheduleSaveLayout();
  render();
});

// Right-click context menu on tabs & sidebar conversations
document.addEventListener('contextmenu', (e) => {
  if (!(e.target instanceof Element)) return;
  const tabEl = e.target.closest('.chrome-tab');
  const drawerEl = e.target.closest('[data-drawer-conv]');
  if (!tabEl && !drawerEl) return;
  e.preventDefault();
  state.ctxMenu = {
    x: e.clientX,
    y: e.clientY,
    convId: tabEl ? tabEl.dataset.tabConv : drawerEl.dataset.drawerConv,
    paneId: tabEl ? tabEl.dataset.paneId : null,
  };
  render();
});

// Register MCP App handlers BEFORE connect()
app.ontoolinput = () => {};
app.ontoolresult = (result) => {
  if (result?.structuredContent) {
    hydrateBootstrap(result.structuredContent);
  }
};
app.onhostcontextchanged = (ctx) => {
  if (ctx?.theme) {
    state.hostTheme = ctx.theme;
    applyDocumentTheme(ctx.theme);
  }
  if (ctx?.locale) state.hostLocale = ctx.locale;
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  applyAdaptiveSkin();
  render();
};

async function init() {
  render();
  try {
    await app.connect();
    const ctx = app.getHostContext();
    if (ctx?.theme) {
      state.hostTheme = ctx.theme;
      applyDocumentTheme(ctx.theme);
    }
    if (ctx?.locale) state.hostLocale = ctx.locale;
    if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
    applyAdaptiveSkin();

    // Hydrate via app_bootstrap if ontoolresult hasn't delivered yet
    if (state.conversations.length === 0) {
      const data = await callServer('app_bootstrap', { pageSize: 60 });
      hydrateBootstrap(data);
    }
  } catch {
    render();
  }

  // Gentle live auto-refresh loop
  setInterval(() => {
    const anyRunning = state.conversations.some((c) => c.runState === 'RUN_STATE_RUNNING');
    if (anyRunning || document.visibilityState === 'visible') {
      refreshAll(true);
    }
  }, 4000);
}

init();
