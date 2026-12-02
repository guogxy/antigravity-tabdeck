<p align="center">
  <img src="../assets/logo.svg" alt="TabDeck Logo" width="96" height="96" />
</p>

<h1 align="center">TabDeck</h1>

<p align="center">
  <strong>Google Antigravity 的 Chrome 风格多对话标签页、拖拽拆分/合并与独立浮窗工作台插件</strong>
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <strong>简体中文</strong> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a>
</p>

<p align="center">
  <a href="https://guogxy.github.io/antigravity-tabdeck/?lang=zh"><strong>🌐 交互式 9 语种官网 &amp; 分屏布局在线体验（一键无刷新切换语言）→</strong></a>
</p>

---

## 为什么做 TabDeck？

在 Antigravity 里同时跑多个 AI 任务时，只能在左侧列表里来回点着切对话，没法像谷歌浏览器那样把所有对话摊开成标签页、自由拖出来并排看或者合并整理。

**TabDeck** 是一款零运行依赖的官方规范 MCP App 插件，直接在 Antigravity 左侧边栏提供**全屏工作台**（也支持右侧边栏打开），把多个对话变成真正顺手的浏览器级多标签分屏体验。

### 两种模式，顶栏一键自由切换

1. **Chrome 标签模式**：顶部全宽 Google Chrome 风格标签栏，支持拖拽排序、中键关闭、拖到边缘拆分多窗格、拖进其他标签栏合并。
2. **经典侧栏 · 可独立拆出模式**：保留熟悉的左侧对话列表 + 右侧主对话布局；对任意对话**拖拽或右键**，即可**向右/向下独立拆出**，或直接**弹出为可自由拖动、缩放、随时一键合并回标签栏的独立悬浮窗**。

### 核心特性

- **像 Chrome 一样自由拖拽合并与分屏**：支持上/下/左/右边缘拖拽拆分、中心区域或标签栏拖拽合并、自由拖动分隔条调比例，并内置 4 套一键布局（单栏合并 / 左右双栏 / 三栏并行 / 2×2 四宫格）。
- **同时实时展现多个对话**：多窗格同步渲染完整聊天记录（Markdown、一键复制代码块、可折叠思考过程、工具调用记录），带实时运行中绿点脉动与自动刷新。
- **自动适配已安装的页面美化插件**：自动跟随 Antigravity 宿主明暗主题变量，并**自动识别已安装的 Obsidian Prism 美化插件**（自动适配日光水晶玻璃 / 黑曜石棱镜暗色、圆角风格与动效强度）；顶栏也可手动切换 `自动适配`、`水晶玻璃`、`黑曜石棱镜`、`经典 Chrome`、`宿主原生` 五种皮肤。
- **新建与整理对话**：工作台内支持新建对话并发起首条任务，支持搜索、按运行中/置顶/标星筛选，以及右键重命名、置顶、标星、归档。
- **内置 9 国语言**：插件界面与 GitHub 文档全面支持中、英、法、意、西、德、俄、日、韩 9 种语言一键切换。
- **零运行依赖**：前端已用官方 `@modelcontextprotocol/ext-apps` 预打包成单文件 `dist/app.html`，后端仅依赖 Python 3 标准库，下载即用无需 `npm install`。

---

## 快速下载与安装

### 方式一：一键脚本安装（推荐，macOS / Linux）

```bash
curl -fsSL https://raw.githubusercontent.com/guogxy/antigravity-tabdeck/main/install.sh | bash
```

### 方式二：通过 Antigravity CLI（`agy`）安装

```bash
git clone https://github.com/guogxy/antigravity-tabdeck.git
agy plugin install ./antigravity-tabdeck
```

### 方式三：手动克隆到本地插件目录

```bash
git clone https://github.com/guogxy/antigravity-tabdeck.git ~/.gemini/config/plugins/tabdeck
```

---

## 如何使用

1. **全屏打开**：在 Antigravity 左侧边栏点击 **Plugins → TabDeck**。
2. **侧边栏打开**：点击右侧边栏的 **`+`** 号选择 **TabDeck**，或在对话中输入 `/tabdeck`。
3. **拖拽与右键手势**：
   - **拆分为多对话同屏**：将任意标签或左侧对话拖到窗格的**左 / 右 / 上 / 下边缘**。
   - **合并为标签页**：将标签拖到另一个窗格的**顶部标签栏**或**中间区域**。
   - **拖出 Antigravity App 外部独立窗口 & 直接发消息**：
     - **完整可发消息/可审批模式（官方 Remote Control）**：在 TabDeck 顶栏点一次 **`⚙`**，粘贴你的 Remote Control 实例地址（`https://antigravity.google.com/r/<instance-id>`）。之后把任意标签拖出窗口外或点 **`💬` / `⧉`**，即可弹出无地址栏的 Chrome `--app` 独立桌面窗，**直接给原对话继续发消息、点审批、选提问选项**（自动复用 Chrome 的 Google 登录态）。
     - **原生 macOS 独立窗口 + 底部实时发送框（零配置）**：未配 Remote Control 或右键选「原生独立桌面窗口」时，会弹出原生 macOS 窗口，支持拖到副屏、**`📌 置顶`**、**`↙ 合并回主栏`**，并内置**底部发送输入框**（支持「带上下文续聊」或「新建对话」，通过官方 `ConversationService` 发起并实时流式同步回复）。
   - **页内浮窗**：点击 `↗` 可在工作台内部快速弹出轻量浮窗。
   - **布局自动持久化**：你的所有标签、分屏比例、浮窗位置与皮肤偏好自动保存至 `$PLUGIN_DATA/layout.json`。

> **关于官方 API 说明**：TabDeck 严格调用 Antigravity 官方 `ConversationService` 与本地日志实现多对话实时展示、新建对话与标注管理。由于官方 `ConversationService` 暂未开放向已有旧对话追加发送追问消息的公开接口，如需对旧对话继续追问，请切回原生对话窗发送。

---

## 卸载

```bash
bash uninstall.sh          # 卸载插件（保留已保存的布局）
bash uninstall.sh --purge  # 彻底卸载并清空保存的数据
```

## 开源协议

[MIT](../LICENSE)
