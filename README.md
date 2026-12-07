<div align="center">

# Agent Batch Skill

**Atomic, zero-dependency multi-file search-with-context (`peek`), multi-range slicing (`slice`), word-boundary guarded batch refactoring with auto-rollback (`replace`), and isolated A/B verification (`bench`) for AI coding agents.**

*Works out of the box with **Claude Code**, **OpenAI Codex**, **Gemini CLI / Antigravity**, and **Cursor**. Python 3 standard library only.*

[![CI](https://github.com/nick353/agent-batch-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/nick353/agent-batch-skill/actions/workflows/ci.yml)
[![Agent Skills Standard](https://img.shields.io/badge/Agent_Skills-SKILL.md-black)](https://agentskills.io)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B%20stdlib%20only-blue?logo=python&logoColor=white)](skills/agent-batch/scripts/agent_batch.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-brightgreen.svg)](LICENSE)

[English](README.md) | [日本語](README.ja.md)

</div>

---

## Why Agent Batch?

AI coding agents burn massive input tokens and wall-clock time in two opposite traps:
1. **Tool-call ping-pong:** Calling `Read` / `Edit` 15–35 times across turns re-sends the entire conversation history every turn.
2. **Fragile ad-hoc one-liners:** Asking an LLM to improvise `python3 -c "..."` or heredoc replacement scripts triggers shell-quoting `SyntaxError`s, corrupts longer identifiers (`foo` breaking `fooLegacy`), or crashes mid-loop leaving half your files modified.

**Agent Batch** replaces improvised scripts and multi-turn paging with one deterministic, zero-dependency CLI (`agent_batch.py`) and a concise `SKILL.md` boundary guide that tells the model **when to batch and when to keep using native `Edit` / `apply_patch`**.

| Capability | Sequential `Read` / `Edit` | Ad-hoc `python3 -c` Loops | **Agent Batch (`agent-batch`)** |
|---|---|---|---|
| **Search + surrounding lines** | `rg` turn + N `Read` turns | Custom `sed`/`awk` (fragile) | **`peek` — 1 turn, line-numbered, 8.5 KB safe cap** |
| **Multi-file range reading** | N separate tool calls | Custom shell loop | **`slice` — `a.ts:10-40 b.ts:80-110` in 1 call** |
| **Substring trap protection** | Manual per call | Often corrupts `fooLegacy` | **`--word` boundary + auto-abort on super-identifier traps** |
| **Atomicity & crash safety** | Partial edits remain | Half-written repo on crash | **In-memory preflight + `os.replace` + `--verify` auto-rollback** |
| **Line endings & permissions** | Tool-dependent | Often strips `CRLF` / `+x` | **Preserves exact `CRLF`/`LF` bytes & `chmod` bits** |
| **Shell syntax error rate** | Low | High (quoting/escaping) | **Zero (fixed CLI arguments, no code generation)** |

---

## Install (1 Line)

### Option 1: Via `npx skills` (Agent Skills Standard)

```bash
npx skills add nick353/agent-batch-skill -g
```

### Option 2: Direct Clone & Symlink Installer (Zero Node.js Needed)

Links `agent-batch` automatically into `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills`, `~/.gemini/skills`, and `~/.cursor/skills`:

```bash
git clone https://github.com/nick353/agent-batch-skill.git ~/agent-batch-skill && ~/agent-batch-skill/install.sh
```

To uninstall cleanly at any time:

```bash
~/agent-batch-skill/uninstall.sh
```

---

## Measured Benchmarks & Anti-Regression Results

Measured on isolated workspaces using the built-in `bench` suite (`18 files / 69 renames + 16 super-identifier traps`, `12-file read-only config audit`, and `5-file heterogeneous logic anti-case`):

| Model | Task | Baseline (No Skill) | With `agent-batch` | Delta & Safety |
|---|---|---|---|---|
| **Gemini 4 Neon (High)** | 18-file rename + 16 traps (production 57 KB context) | 160.9s · 605,444 in | **88.8s · 152,595 in** | **-74.8% input tokens · 1.8x faster · 0 traps broken** |
| **Gemini 4 Neon (High)** | 18-file rename + 16 traps (bare context) | 57.0s · 42,944 fresh in | **46.5s · 23,710 fresh in** | **-44.8% fresh input · -18.4% time · 0 traps broken** |
| **Gemini 4 Hydrogen (Med)** | 18-file rename + 16 traps | 25.5s · 88,843 in | **27.5s · 69,680 in** | **-21.6% input · -14.2% output · 0 traps broken** |
| **Gemini 4 Hydrogen (Med)** | 12-file read-only config audit (`peek`) | >60s (incomplete) | **31.0s · 11,448 fresh in** | **1-turn completion via `peek` · 100% accuracy** |
| **Claude Opus 5.5 (Med)** | 18-file rename + 16 traps | 29.3s · 104,972 in | **23.8s · 117,154 in** | **-18.8% faster (1.23x) · 0 traps broken (use on-demand for large refactors)** |
| **OpenAI Codex (GPT-6.2 Sol)** | 18-file rename + 16 traps | 53.3s · 527 out | **46.9s · 427 out** | **-12.0% faster · -19.0% output tokens · 0 traps broken** |
| **Anti-Case (Heterogeneous 5-file logic)** | 5 distinct validator implementations | 45.5s · Pass (100%) | **50.6s · Pass (100%)** | **0 regressions — correctly uses native per-file edits** |

> **Honest Boundary Policy:** In real-world coding logs, ~68% of multi-file edits are *heterogeneous* (different logic per file) and ~32% are *homogeneous* (renames, mechanical updates). `SKILL.md` explicitly instructs agents **not** to force batch replacement onto 1–2 file edits or heterogeneous logic changes.

---

## Commands Overview

```bash
SCRIPT=~/.agents/skills/agent-batch/scripts/agent_batch.py

# 1. Search + line-numbered context in 1 turn (auto-capped at 8.5 KB / 140 lines)
python3 "$SCRIPT" peek "computeOrderSubtotal" src/ --word --context 2

# 2. Slice multiple exact file ranges in 1 turn
python3 "$SCRIPT" slice src/core.py:1-35 src/services/module_01.py:1-20

# 3. Dry-run preview (0 writes — checks counts and reports protected super-identifier traps)
python3 "$SCRIPT" replace --old "computeOrderSubtotal" --new "calculateOrderNetSubtotal" --word --dry-run src/ tests/

# 4. Atomic replace + test verification + automatic rollback on test failure
python3 "$SCRIPT" replace \
  --old "computeOrderSubtotal" \
  --new "calculateOrderNetSubtotal" \
  --word \
  --expect-files 18 \
  --expect-total 69 \
  --verify "python3 tests/test_pricing.py" \
  src/ tests/

# 5. Run the 3-task isolated benchmark & anti-regression grader on your own setup
python3 "$SCRIPT" bench init /tmp/abatch-suite
python3 "$SCRIPT" bench grade /tmp/abatch-suite
```

### Optional: Smart Command Output Cap Wrapper (`cmd_cap.pl`)

Also included at `skills/agent-batch/scripts/cmd_cap.pl` for `PreToolUse` Bash hooks: passes command output through untouched up to **10 KB / 160 lines**, and on overflow saves the full log to `/tmp/agent-batch-cmd-out/` while returning the first 55 lines + last 55 lines and preserving the exact exit code.

---

## License

[MIT](LICENSE)
