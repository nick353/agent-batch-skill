<div align="center">

<img src="assets/hero-banner.svg" alt="Agent Batch Skill" width="100%">

<br>

[![GitHub Stars](https://img.shields.io/github/stars/nick353/agent-batch-skill?style=flat-square&color=10B981&label=stars)](https://github.com/nick353/agent-batch-skill/stargazers)
[![Release](https://img.shields.io/github/v/release/nick353/agent-batch-skill?style=flat-square&color=0EA5E9)](https://github.com/nick353/agent-batch-skill/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/nick353/agent-batch-skill/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/nick353/agent-batch-skill/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=flat-square)](LICENSE)

**原生支持 Claude Code · OpenAI Codex · Gemini CLI / Antigravity · Cursor · OpenCode（仅需 Python 3.8+ 标准库，零外部依赖）**

[**English**](README.md) · [**日本語**](README.ja.md) · [**简体中文**](README.zh-CN.md)

</div>

---

## 为什么需要 Agent Batch？

AI 编程代理在跨文件检索与重构时常陷入两大陷阱：
1. **多轮 `Read` / `Edit` 往返重放**：连续 15–30 轮单文件调用会在每一轮重复发送整个上下文（单次 18 文件重命名可消耗 60 万+ 输入 Token）。
2. **脆弱的临时 `python3 -c` / `sed -i` 单行脚本**：容易触发引号转义 `SyntaxError`、误伤更长的标识符（如 `foo` 破坏 `fooLegacy`），或中途崩溃导致代码库半损坏。

<p align="center">
  <img src="assets/before-after.svg" alt="Before vs After Agent Batch" width="100%">
</p>

**Agent Batch** 与压缩输出语气的 [`caveman`](https://github.com/JuliusBrussee/caveman)、压缩命令日志的 [`rtk`](https://github.com/rtk-ai/rtk) **100% 互补**，专门解决跨文件检索（`peek`）、多区间切片（`slice`）、带词边界与测试失败自动回滚的原子替换（`replace`）、可复现基准测试（`bench`）以及本地离线 Token 浪费诊断（`audit`）。

---

## 30 秒安装（无需 `curl | bash`，完全透明可审计）

```bash
# 方式 1：通过 npx skills（Agent Skills 标准）
npx skills add nick353/agent-batch-skill -g

# 方式 2：Claude Code 原生插件市场
# /plugin marketplace add nick353/agent-batch-skill
# /plugin install agent-batch@agent-batch-skill

# 方式 3：Git 克隆 + 软链接安装（无需 Node.js）
git clone https://github.com/nick353/agent-batch-skill.git ~/agent-batch-skill && ~/agent-batch-skill/install.sh
```

## 10 秒本地离线诊断与基准复现

```bash
# 100% 离线扫描本地 Claude Code / Codex 历史会话中的多轮读取与临时脚本次数（不上传任何数据，不打印路径与内容）
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py audit --days 30

# 在本地复现 3 项隔离基准测试（含 16 个子串陷阱与异构逻辑反例测试）
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py bench init /tmp/abatch-suite
python3 ~/.agents/skills/agent-batch/scripts/agent_batch.py bench grade /tmp/abatch-suite
```

完整评测方法与坦诚披露（包括小规模任务下各模型的真实差异）请见 [**docs/BENCHMARKS.md**](docs/BENCHMARKS.md)。遵循 [MIT](LICENSE) 开源协议。
