---
name: tabdeck
description: >-
  Open and use TabDeck, a Chrome-style multi-conversation tab bar, drag-to-split/merge
  layout, and detachable floating chat workspace for Antigravity. Use when the user asks
  to view multiple conversations simultaneously, arrange chats as browser-style tabs,
  drag/split/merge conversation panes, or open the TabDeck workbench.
---

# TabDeck — Chrome-Style Multi-Conversation Workspace

TabDeck provides an interactive MCP App (`global` full-page sidebar view and `aux_pane` side panel view) that organizes Antigravity conversations like Google Chrome tabs, with two switchable modes:

1. **Chrome Tabs Mode**: Full-width Chrome-style tab strip with drag-to-reorder, edge-drop split into 2/3/4 simultaneous conversation panes, and drag-to-merge back into a single tab group.
2. **Classic · Detachable Mode**: Familiar conversation sidebar + main chat canvas where dragging or right-clicking any conversation detaches it into a split pane or a draggable, resizable floating window that can dock back into the tab bar anytime.

## Opening TabDeck

Call the MCP tool `open_tabdeck` on server `tabdeck_workspace` (pass `{}` or an optional `{"focusConversationId": "<id>"}`).

Users can also open TabDeck full-page anytime from **Plugins → TabDeck** in the left sidebar or from the side panel **`+`** menu.

## Adaptive Beautification Support

TabDeck automatically follows Antigravity's Light/Dark theme variables and automatically detects installed UI beautification plugins such as **Obsidian Prism** (adapting Daylight Crystal / Obsidian Dark Aura, corner style, and motion level). Users can also manually switch themes (`Auto`, `Crystal Glass`, `Obsidian Prism`, `Classic Chrome`, `Host Native`) and UI language (9 languages) directly in the top toolbar.
