<p align="center">
  <img src="assets/logo.svg" alt="TabDeck Logo" width="96" height="96" />
</p>

<h1 align="center">TabDeck</h1>

<p align="center">
  <strong>Chrome-style multi-conversation tabs, drag-to-split/merge panes &amp; detachable floating windows for Google Antigravity</strong>
</p>

<p align="center">
  <strong>English</strong> ·
  <a href="docs/README.zh-CN.md">简体中文</a> ·
  <a href="docs/README.fr.md">Français</a> ·
  <a href="docs/README.it.md">Italiano</a> ·
  <a href="docs/README.es.md">Español</a> ·
  <a href="docs/README.de.md">Deutsch</a> ·
  <a href="docs/README.ru.md">Русский</a> ·
  <a href="docs/README.ja.md">日本語</a> ·
  <a href="docs/README.ko.md">한국어</a>
</p>

<p align="center">
  <a href="https://guogxy.github.io/antigravity-tabdeck/?lang=en"><strong>🌐 Interactive 9-Language Website &amp; Live Layout Preview →</strong></a>
</p>

---

## Why TabDeck?

When you run multiple AI tasks in Google Antigravity at the same time, jumping back and forth through a single conversation sidebar breaks your flow. **TabDeck** brings a **Google Chrome-style multi-tab & split-screen workspace** directly into Antigravity's left sidebar (full-page MCP App) and side panel—with **zero runtime dependencies**.

### Two Switchable Workspace Modes

Switch anytime in the top toolbar (your preference is saved automatically):

1. **Chrome Tabs Mode**: Full-width Chrome-style top tab strip across your conversations. Reorder tabs by dragging, middle-click to close, drag any tab to a pane edge to split into 2/3/4 simultaneous views, or drag tabs onto another pane's tab strip to merge them back together.
2. **Classic · Detachable Mode**: Keeps the familiar Antigravity sidebar + main chat canvas. Drag or right-click any conversation to **split it into a side-by-side / top-bottom pane** OR **pop it out into a draggable, resizable floating window** that can dock right back into the tab bar anytime.

### Key Features

- **Drag to Split, Merge, Reorder & Resize**: Edge drop zones (`Split Left`, `Split Right`, `Split Top`, `Split Bottom`), center `Merge into Tabs`, smooth draggable splitters, and 1-click layout presets (`1 Tab Bar`, `2 Columns`, `3 Columns`, `2×2 Grid`).
- **Simultaneous Live Multi-Conversation View**: Watch multiple running conversations side by side with live pulsing status dots, parsed Markdown replies, copyable code blocks, collapsible thinking summaries, and tool activity pills.
- **Adaptive Beautification Theme Support**: Automatically follows Antigravity's Light/Dark host theme CSS variables **and** auto-detects installed UI beautification plugins such as **Obsidian Prism** (automatically adapting Daylight Crystal / Obsidian Dark Aura glass surfaces, corner style, and motion level). Also includes manual theme overrides (`Auto`, `Crystal Glass`, `Obsidian Prism`, `Classic Chrome`, `Host Native`).
- **Start & Organize Conversations**: Create new conversations with an initial prompt, project, and model tier right inside TabDeck, plus rename, pin, star, search, filter (`All` / `Running` / `Pinned` / `Starred`), and archive.
- **9 Languages Built In**: Full UI and documentation localization for English, 简体中文, Français, Italiano, Español, Deutsch, Русский, 日本語, and 한국어.
- **Zero Runtime Dependencies**: Pre-bundled single-file MCP App (`dist/app.html` built with official `@modelcontextprotocol/ext-apps`) + pure Python 3 stdio MCP server. No `npm install` needed to use.

---

## Quick Install & Download

### Option 1: One-Line Install (Recommended — macOS / Linux)

```bash
curl -fsSL https://raw.githubusercontent.com/guogxy/antigravity-tabdeck/main/install.sh | bash
```

### Option 2: Install via Antigravity CLI (`agy`)

```bash
git clone https://github.com/guogxy/antigravity-tabdeck.git
agy plugin install ./antigravity-tabdeck
```

### Option 3: Manual Clone into Antigravity Plugins Folder

```bash
git clone https://github.com/guogxy/antigravity-tabdeck.git ~/.gemini/config/plugins/tabdeck
```

---

## How to Open & Use

1. **Full-page view**: Open **Plugins → TabDeck** in the Antigravity left sidebar.
2. **Side panel**: Click **`+`** in the side panel and select **TabDeck**, or type `/tabdeck` in chat.
3. **Drag & drop gestures**:
   - **Split**: Drag any tab (or sidebar conversation) to the **left, right, top, or bottom edge** of any pane.
   - **Merge**: Drag any tab onto another pane's **tab strip** or **center area**.
   - **Detach outside Antigravity & Send Messages**:
     - **Full Interactive Mode (Official Remote Control)**: Open **`⚙` Settings** in TabDeck once and paste your Remote Control instance URL (`https://antigravity.google.com/r/<instance-id>`). After that, dragging any tab past the outer window edge—or clicking **`💬`** / **`⧉`**—opens a frameless Chrome `--app` standalone desktop window directly on that exact conversation with **full follow-up messaging, command approvals, and question prompts** (reusing your Chrome Google sign-in!).
     - **Native macOS Window + Built-in Composer (Zero Config)**: Without Remote Control configured (or via right-click → **Detach OS Desktop Window**), opens a native macOS window with **Always on Top (`📌`)**, **Dock Back (`↙`)**, and a **built-in bottom composer** to continue with recent context or start a new conversation via official `ConversationService`.
   - **Inline Pop-out**: Click `↗` to open a quick floating overlay inside the workspace.
   - **Resize**: Drag the divider bar between panes to customize widths/heights (layout persists automatically in `$PLUGIN_DATA/layout.json`).

> **Note on Antigravity API scope**: TabDeck uses Antigravity's official `ConversationService` and local transcripts to monitor multiple conversations live, start new conversations, and manage metadata. Because `ConversationService` does not currently expose a public RPC to append follow-up replies to an already-existing conversation, please send follow-ups to older chats in Antigravity's native chat view.

---

## Development (Rebuild UI Bundle)

Users do **not** need Node.js to install or run TabDeck. If you modify `src/ui/*`:

```bash
npm install
npm run build
python3 -m unittest discover -s tests -v
```

## Uninstall

```bash
bash uninstall.sh          # Keeps saved layout in plugin_data/tabdeck
bash uninstall.sh --purge  # Removes plugin and all saved layouts
```

## License

[MIT](LICENSE)
