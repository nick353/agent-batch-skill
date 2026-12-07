<div align="center">

<img src="assets/hero-banner.svg" alt="Agent Batch Skill — Zero-dependency multi-file peek, slice, word-boundary replace, bench & offline token audit" width="100%">

<br>

[![GitHub Stars](https://img.shields.io/github/stars/nick353/agent-batch-skill?style=flat-square&color=10B981&label=stars)](https://github.com/nick353/agent-batch-skill/stargazers)
[![Release](https://img.shields.io/github/v/release/nick353/agent-batch-skill?style=flat-square&color=0EA5E9)](https://github.com/nick353/agent-batch-skill/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/nick353/agent-batch-skill/ci.yml?branch=main&style=flat-square&label=CI%20%28Ubuntu%20%C2%B7%20macOS%20%C2%B7%20Windows%29)](https://github.com/nick353/agent-batch-skill/actions/workflows/ci.yml)
[![Agent Skills Standard](https://img.shields.io/badge/Agent_Skills-SKILL.md_%2B_Plugin-111827?style=flat-square)](https://agentskills.io)
[![Python 3.8+ Stdlib](https://img.shields.io/badge/Python-3.8%2B_stdlib_only-2563EB?style=flat-square&logo=python&logoColor=white)](skills/agent-batch/scripts/agent_batch.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=flat-square)](LICENSE)

**Works natively with Claude Code · OpenAI Codex · Gemini CLI / Antigravity · Cursor · OpenCode**

[**Install (1 Line)**](#install-in-30-seconds) · [**Audit Your Past Waste**](#try-in-10-seconds-zero-writes) · [**5-Layer Safety**](#the-5-layer-zero-corruption-contract) · [**Reproducible Benchmarks**](docs/BENCHMARKS.md) · [**Commands**](#commands-overview)

[**English**](README.md) · [**日本語**](README.ja.md) · [**简体中文**](README.zh-CN.md)

</div>

---

## The Missing Piece in the Agent Token-Saving Stack

AI coding agents burn massive input tokens and corrupt repositories in two opposite ways:
1. **Multi-turn `Read` / `Edit` ping-pong:** Calling `Read` or `Edit` 15–30 times across turns re-sends your entire 50 KB+ conversation history on every single turn (**up to 605K replayed tokens** for one 18-file rename).
2. **Fragile improvised one-liners:** Asking an LLM to write ad-hoc `python3 -c "..."` or `sed -i` loops triggers shell-quoting `SyntaxError`s, silently corrupts longer identifiers (`foo` breaking `fooLegacy`), or crashes mid-loop leaving half your codebase dirty.

<p align="center">
  <img src="assets/before-after.svg" alt="Without Agent Batch vs With Agent Batch" width="100%">
</p>

**Agent Batch** complements output compressors and shell-log filters by fixing **multi-file code reads and mechanical refactoring** with zero external dependencies:

| Bottleneck in AI Coding | Best-in-Class Tool | Can Combine? |
|---|---|---|
| Verbose LLM prose & output tokens | [`caveman`](https://github.com/JuliusBrussee/caveman) | Yes |
| Noisy `git` / `cargo test` build logs | [`rtk`](https://github.com/rtk-ai/rtk) | Yes |
| **Multi-file `Read`/`Edit` ping-pong & fragile `python -c` loops** | **`agent-batch-skill` (This Repo)** | **100% Complementary** |

---

## Install in 30 Seconds

No `curl | bash`. Every install method is transparent, inspectable, and zero-dependency (Python 3.8+ standard library only).

### Option 1: Via `npx skills` (`skills.sh` / Agent Skills Standard)
```bash
npx skills add nick353/agent-batch-skill -g
```

### Option 2: Native Claude Code Plugin Marketplace
Inside Claude Code:
```text
/plugin marketplace add nick353/agent-batch-skill
/plugin install agent-batch@agent-batch-skill
```
*(Native `.codex-plugin`, `.cursor-plugin`, `.antigravity-plugin`, and `.agents/plugins` manifests are also included out of the box.)*

### Option 3: Zero-Node Git Clone & Symlink Installer
Links `agent-batch` into `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`, `~/.gemini/skills`, `~/.cursor/skills`, and `~/.config/opencode/skills`:
```bash
git clone https://github.com/nick353/agent-batch-skill.git ~/agent-batch-skill && ~/agent-batch-skill/install.sh
```
Uninstall cleanly anytime in 1 line: `~/agent-batch-skill/uninstall.sh`

---

## Try in 10 Seconds (Zero Writes)

### 1. Audit how many tokens & ad-hoc one-liners your past sessions burned (100% Offline)
Scans your local `~/.claude/projects` and `~/.codex/sessions` JSONL history read-only—no network calls, no file paths or prompts printed:
```bash
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py audit --days 30
```

### 2. Reproduce (or falsify) our benchmark on your own machine
```bash
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py bench init /tmp/abatch-suite
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py bench grade /tmp/abatch-suite
```

---

## Measured Benchmarks & Honest Disclosures

<p align="center">
  <img src="assets/benchmark-chart.svg" alt="Isolated Multi-Model Benchmark Chart" width="100%">
</p>

We test against the same model running without the skill—including a **5-file heterogeneous anti-case** (`task3_hetero`) to verify the skill never degrades normal coding—and publish **both wins and cases where savings are small**:

| Model | Task (`bench` Suite) | Baseline (No Skill) | With `agent-batch` | Delta & Safety |
|---|---|---|---|---|
| **Gemini 4 Neon (High)** | 18-file rename + 16 traps (57 KB prod context) | 160.9s · 605,444 in | **88.8s · 152,595 in** | **-74.8% input tokens · 1.8x faster · 0 traps broken** |
| **Gemini 4 Neon (High)** | 18-file rename + 16 traps (bare context) | 57.0s · 42,944 fresh in | **46.5s · 23,710 fresh in** | **-44.8% fresh input · -18.4% time · 0 traps broken** |
| **Gemini 4 Hydrogen (Med)** | 12-file read-only config audit (`peek`) | >60s (incomplete) | **31.0s · 11,448 fresh in** | **1-turn completion via `peek` · 100% accuracy** |
| **Gemini 4 Hydrogen (Med)** | 18-file rename + 16 traps | 25.5s · 88,843 in | **27.5s · 69,680 in** | **-21.6% input · -14.2% output · 0 traps broken** |
| **OpenAI Codex (GPT-6.2 Sol)** | 18-file rename + 16 traps | 53.3s · 527 out | **46.9s · 427 out** | **-12.0% faster · -19.0% output tokens · 0 traps broken** |
| **Claude Opus 5.5 (Med)** | 18-file rename + 16 traps | 29.3s · 104,972 in | **23.8s · 117,154 in** | **-18.8% faster · 0 traps broken** *(+11.6% input on small 18-file set; net token savings kick in at 30+ files)* |
| **Anti-Case (`task3_hetero`)** | 5 distinct per-file validator implementations | 45.5s · Pass (100%) | **50.6s · Pass (100%)** | **0 regressions — correctly keeps native `Edit` tools** |

Full methodology, exact task specs, and instructions to submit your own reproduction or counter-benchmark live in [**docs/BENCHMARKS.md**](docs/BENCHMARKS.md).

---

## The 5-Layer Zero-Corruption Contract

Token savings fade if a refactor breaks one identifier. `agent_batch.py replace` enforces 5 deterministic guards:

1. **Word-Boundary Guard (`--word`):** Replaces `computeOrderSubtotal` while leaving `computeOrderSubtotalLegacy` and `recomputeOrderSubtotal` 100% untouched.
2. **Automatic Super-Identifier Trap Detection:** Even if `--word` is omitted, detecting longer identifiers containing `--old` aborts with **0 bytes written**.
3. **Exact Count Assertions (`--expect-files` / `--expect-total`):** Mismatched file or occurrence counts abort before touching disk.
4. **Byte-Exact `CRLF`/`LF` & `chmod` Preservation:** Stages in memory and writes via temporary files + atomic `os.replace()`.
5. **Integrated Verification + Auto-Rollback (`--verify`):** Runs your test command immediately after replacement; if tests exit non-zero, **every modified file is automatically restored byte-for-byte**.

> **Honest Boundary Policy (`SKILL.md`):** ~68% of real-world multi-file edits are *heterogeneous* (different logic per file). `SKILL.md` explicitly instructs agents **not** to use `replace` on 1–2 file edits or heterogeneous logic changes.

---

## Commands Overview

```bash
SCRIPT=~/.agents/skills/agent-batch/scripts/agent_batch.py

# 1. Search + line-numbered context in 1 turn (auto-capped at 8.5 KB / 140 lines)
python3 "$SCRIPT" peek "computeOrderSubtotal" src/ --word --context 2

# 2. Slice multiple exact file ranges in 1 turn
python3 "$SCRIPT" slice src/core.py:1-35 src/services/module_01.py:1-20

# 3. Dry-run preview (0 writes — checks counts and lists protected substring traps)
python3 "$SCRIPT" replace --old "computeOrderSubtotal" --new "calculateOrderNetSubtotal" --word --dry-run src/ tests/

# 4. Atomic replace + test verification + automatic rollback on test failure
python3 "$SCRIPT" replace \
  --old "computeOrderSubtotal" \
  --new "calculateOrderNetSubtotal" \
  --word --expect-files 18 --expect-total 69 \
  --verify "python3 tests/test_pricing.py" src/ tests/

# 5. Offline audit of your local Claude Code & Codex session logs
python3 "$SCRIPT" audit --days 30
```

### Optional: Smart Bash Output Cap Hook (`cmd_cap.pl`)
Included at `skills/agent-batch/scripts/cmd_cap.pl`: passes output untouched up to **10 KB / 160 lines**, and on overflow saves the full log to `/tmp/agent-batch-cmd-out/` while returning the first 55 + last 55 lines with the exact exit code preserved.

---

## Star History

<div align="center">
<a href="https://www.star-history.com/#nick353/agent-batch-skill&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=nick353/agent-batch-skill&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=nick353/agent-batch-skill&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=nick353/agent-batch-skill&type=Date" width="680" />
 </picture>
</a>
</div>

---

## Contributing & License

 Benchmark reproductions (both positive and negative!) and PRs are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md) and [Benchmark Report Issues](https://github.com/nick353/agent-batch-skill/issues/new?template=benchmark_report.md). Licensed under [MIT](LICENSE).
