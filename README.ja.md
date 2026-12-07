<div align="center">

<img src="assets/hero-banner.svg" alt="Agent Batch Skill" width="100%">

<br>

[![GitHub Stars](https://img.shields.io/github/stars/nick353/agent-batch-skill?style=flat-square&color=10B981&label=stars)](https://github.com/nick353/agent-batch-skill/stargazers)
[![Release](https://img.shields.io/github/v/release/nick353/agent-batch-skill?style=flat-square&color=0EA5E9)](https://github.com/nick353/agent-batch-skill/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/nick353/agent-batch-skill/ci.yml?branch=main&style=flat-square&label=CI%20%28Ubuntu%20%C2%B7%20macOS%20%C2%B7%20Windows%29)](https://github.com/nick353/agent-batch-skill/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=flat-square)](LICENSE)

**Claude Code · OpenAI Codex · Gemini CLI / Antigravity · Cursor · OpenCode ネイティブ対応（Python 3.8+ 標準ライブラリのみ・外部依存ゼロ）**

[**English**](README.md) · [**日本語**](README.ja.md) · [**简体中文**](README.zh-CN.md)

</div>

---

## なぜ Agent Batch か？（省トークン・安全スタックの最後の1ピース）

AIコーディングエージェントが複数ファイルを扱うとき、2つの大きな浪費と破損事故が起きます：
1. **`Read` / `Edit` の25往復ピンポン**: ファイルを1枚ずつ開くたび、50KB超の会話履歴が毎回丸ごと再送され、1回のリネームで60万トークン以上を消費する。
2. **即興 `python3 -c` ワンライナーの事故**: その場で書かせた置換スクリプトがクォート崩れで `SyntaxError` を起こしたり、`fooLegacy` のような長い別識別子を巻き込んで壊したり、ループ途中で落ちてリポジトリを半壊させる。

<p align="center">
  <img src="assets/before-after.svg" alt="Before vs After Agent Batch" width="100%">
</p>

出力文を短くする [`caveman`](https://github.com/JuliusBrussee/caveman) やビルドログを圧縮する [`rtk`](https://github.com/rtk-ai/rtk) と**100%併用可能**で、それらが扱わない「複数ファイル横断調査・抜粋・安全な一括置換」を受け持ちます。

---

## 30秒インストール（`curl | bash` 不使用・完全透明）

### 方法1: `npx skills`（Agent Skills / `skills.sh` 標準）
```bash
npx skills add nick353/agent-batch-skill -g
```

### 方法2: Claude Code 公式プラグインマーケットプレイス
```text
/plugin marketplace add nick353/agent-batch-skill
/plugin install agent-batch@agent-batch-skill
```
*（`.codex-plugin` / `.cursor-plugin` / `.antigravity-plugin` / `.agents/plugins` もすべて同梱しています）*

### 方法3: Node.js 不要の `git clone` ＋ シンボリックリンク導入
```bash
git clone https://github.com/nick353/agent-batch-skill.git ~/agent-batch-skill && ~/agent-batch-skill/install.sh
```
アンインストールもいつでも1行です：`~/agent-batch-skill/uninstall.sh`

---

## 10秒で手元診断・追試する（コード書き換えゼロ）

### 1. 自分の過去セッションで起きた往復・即興ワンライナーを無料診断（完全オフライン）
手元の `~/.claude/projects` と `~/.codex/sessions` を読み取り専用で走査します（外部通信ゼロ・ファイルパスや会話文の出力ゼロ）：
```bash
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py audit --days 30
```

### 2. 公開ベンチマークを自分の環境で追試・採点する
```bash
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py bench init /tmp/abatch-suite
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py bench grade /tmp/abatch-suite
```

---

## 隔離実測ベンチマークと正直な開示

<p align="center">
  <img src="assets/benchmark-chart.svg" alt="Benchmark Chart" width="100%">
</p>

最大値（本番57KB文脈での **入力トークン -74.8%・約1.8倍速・罠16か所の誤置換0件**）だけでなく、小規模18ファイル時に Claude Opus で入力が +11.6% になる条件（時間は -18.8% 短縮・30ファイル以上で逆転）や、非同型5ファイル編集の反証テスト（退行0件）もすべて [**docs/BENCHMARKS.md**](docs/BENCHMARKS.md) に包み隠さず公開しています。

---

## 絶対に壊さない「5重の安全契約」

1. **語境界ガード (`--word`)**: 長い別識別子（`computeOrderSubtotalLegacy` 等）を1文字も傷つけない。
2. **近似識別子（罠）の自動検知**: `--word` 省略時でも近似識別子があれば **0バイト書き込みのまま安全停止**。
3. **件数アサート (`--expect-files` / `--expect-total`)**: 想定件数と1件でも違えば書き込み前に停止。
4. **改行コード (`CRLF`/`LF`) と実行権限の保持 ＋ `os.replace()` 原子更新**。
5. **テスト一体実行 ＋ 失敗時自動ロールバック (`--verify`)**: テストが落ちたら全ファイルを元のバイト列へ自動復元。

## ライセンス

[MIT](LICENSE)
