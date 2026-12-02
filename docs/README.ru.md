<p align="center">
  <img src="../assets/logo.svg" alt="TabDeck Logo" width="96" height="96" />
</p>

<h1 align="center">TabDeck</h1>

<p align="center">
  <strong>Вкладки в стиле Google Chrome, разделение/слияние перетаскиванием и открепляемые окна чатов для Google Antigravity</strong>
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <strong>Русский</strong> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a>
</p>

<p align="center">
  <a href="https://guogxy.github.io/antigravity-tabdeck/?lang=ru"><strong>🌐 Интерактивный сайт на 9 языках и живое превью →</strong></a>
</p>

---

## Обзор

**TabDeck** — это MCP App плагин без внешних зависимостей для Google Antigravity, позволяющий открывать и просматривать **несколько диалогов одновременно** как вкладки в Google Chrome:

- **Два режима работы на выбор**: **Вкладки Chrome** (широкая верхняя панель вкладок) или **Классика · Открепление** (привычная боковая панель + перетаскивание или ПКМ для разделения на панели либо открытия в отдельном плавающем окне).
- **Перетаскивание для разделения и слияния**: перетащите вкладку к любому из 4 краёв для сплит-экрана, на другую панель вкладок для объединения, либо выберите готовый макет (1 панель, 2 колонки, 3 колонки, сетка 2×2).
- **Автоадаптация к плагинам оформления**: подстраивается под светлую/тёмную тему Antigravity и автоматически определяет установленные темы вроде **Obsidian Prism** (Кристалл / Obsidian Dark Aura).
- **9 языков из коробки**: интерфейс и документация на русском, английском, китайском, французском, итальянском, испанском, немецком, японском и корейском.

## Быстрая установка

```bash
curl -fsSL https://raw.githubusercontent.com/guogxy/antigravity-tabdeck/main/install.sh | bash
```

Или ручное клонирование:

```bash
git clone https://github.com/guogxy/antigravity-tabdeck.git ~/.gemini/config/plugins/tabdeck
```

## Использование

Откройте **Plugins → TabDeck** в левой панели Antigravity (на весь экран) или введите `/tabdeck` в чате. Перетаскивайте вкладки к краям экрана для одновременного просмотра нескольких чатов или нажимайте ПКМ для открытия отдельного плавающего окна.

## Удаление и лицензия

`bash uninstall.sh` (или `--purge`) · Лицензия [MIT](../LICENSE).
