<p align="center">
  <img src="../assets/logo.svg" alt="TabDeck Logo" width="96" height="96" />
</p>

<h1 align="center">TabDeck</h1>

<p align="center">
  <strong>Google Antigravity를 위한 Chrome 스타일 다중 대화 탭, 드래그 분할/병합 및 분리형 플로팅 창 플러그인</strong>
</p>

<p align="center">
  <a href="../README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.ja.md">日本語</a> ·
  <strong>한국어</strong>
</p>

<p align="center">
  <a href="https://guogxy.github.io/antigravity-tabdeck/?lang=ko"><strong>🌐 9개 언어 즉시 전환 공식 웹사이트 &amp; 실시간 레이아웃 미리보기 →</strong></a>
</p>

---

## 주요 기능

**TabDeck**은 Google Antigravity의 여러 대화를 Google Chrome 탭처럼 펼쳐 두고 동시에 보며 자유롭게 분할·병합할 수 있는 런타임 의존성 제로 MCP App 플러그인입니다:

- **두 가지 모드 자유 전환**: **Chrome 탭 모드**(전체 너비 브라우저 탭바)와 **기본 · 분리 가능 모드**(익숙한 사이드바 + 드래그/우클릭으로 분할 창 또는 크기 조절 가능한 독립 플로팅 창으로 분리).
- **드래그로 분할·병합·정렬**: 탭을 화면 상하좌우 가장자리로 끌어 여러 대화를 동시에 표시하거나 다른 탭바로 끌어 병합할 수 있으며, 원클릭 레이아웃(단일 탭바 / 2열 / 3열 / 2×2 그리드)을 지원합니다.
- **테마·꾸미기 플러그인 자동 적응**: Antigravity 라이트/다크 테마를 자동 추적하고 **Obsidian Prism**(크리스탈 / Obsidian Dark Aura) 같은 설치된 UI 꾸미기 플러그인 설정도 자동 감지해 조화롭게 적용됩니다.
- **9개 언어 기본 지원**: UI와 문서 모두 한국어, 영어, 중국어, 프랑스어, 이탈리아어, 스페인어, 독일어, 러시아어, 일본어를 지원합니다.

## 빠른 설치

```bash
curl -fsSL https://raw.githubusercontent.com/guogxy/antigravity-tabdeck/main/install.sh | bash
```

또는 수동 클론:

```bash
git clone https://github.com/guogxy/antigravity-tabdeck.git ~/.gemini/config/plugins/tabdeck
```

## 사용 방법

Antigravity 왼쪽 사이드바에서 **Plugins → TabDeck**을 열어 전체 화면으로 사용하거나 채팅창에 `/tabdeck`을 입력하세요. 탭을 가장자리로 드래그해 여러 대화를 동시에 띄우거나 우클릭해 독립 플로팅 창으로 분리할 수 있습니다.

## 제거 및 라이선스

`bash uninstall.sh` (데이터까지 삭제하려면 `--purge`) · [MIT](../LICENSE) 라이선스.
