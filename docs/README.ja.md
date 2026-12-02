<p align="center">
  <img src="../assets/logo.svg" alt="TabDeck Logo" width="96" height="96" />
</p>

<h1 align="center">TabDeck</h1>

<p align="center">
  <strong>Google Antigravity 向け Chrome 風マルチ会話タブ・ドラッグ分割/統合・独立フローティング窓プラグイン</strong>
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.ru.md">Русский</a> ·
  <strong>日本語</strong> ·
  <a href="README.ko.md">한국어</a>
</p>

<p align="center">
  <a href="https://guogxy.github.io/antigravity-tabdeck/?lang=ja"><strong>🌐 9言語ワンクリック切替公式サイト＆レイアウト体験 →</strong></a>
</p>

---

## 特徴

**TabDeck** は、Google Antigravity の複数の会話を Google Chrome のタブのように並べて同時表示・ドラッグ分割・統合できる、実行時依存ゼロの MCP App プラグインです：

- **選べる 2 つのワークスペースモード**：**Chrome タブモード**（全幅タブバー）と、**標準・切り離し可能モード**（馴染みのあるサイドバー＋ドラッグや右クリックで分割ペインや独立フローティングウィンドウとして分離可能）。
- **直感的なドラッグ分割＆統合**：タブをペインの左右上下の端へドロップして同時表示、別ペインのタブバーへドロップして統合。ワンクリック配置（1 バー / 2 列 / 3 列 / 2×2 グリッド）も搭載。
- **UI カスタマイズプラグインへ自動適応**：Antigravity のライト/ダークテーマに自動追従し、**Obsidian Prism**（クリスタル / Obsidian Dark Aura）などの美化プラグイン設定も自動検出して調和します。
- **9 言語ネイティブ対応**：UI とドキュメントともに日本語・英語・中国語・フランス語・イタリア語・スペイン語・ドイツ語・ロシア語・韓国語に対応。

## インストール

```bash
curl -fsSL https://raw.githubusercontent.com/guogxy/antigravity-tabdeck/main/install.sh | bash
```

手動クローン：

```bash
git clone https://github.com/guogxy/antigravity-tabdeck.git ~/.gemini/config/plugins/tabdeck
```

## 使い方

Antigravity 左サイドバーの **Plugins → TabDeck** から全画面で開くか、チャットで `/tabdeck` と入力します。タブを端へドラッグして複数会話を同時表示したり、右クリックで独立ウィンドウとして切り離したりできます。

## アンインストールとライセンス

`bash uninstall.sh`（設定も消す場合は `--purge`）· [MIT](../LICENSE) ライセンス。
