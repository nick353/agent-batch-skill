# Changelog

All notable changes to **Agent Batch Skill** will be documented in this file.

## [1.0.0] - 2026-12-08

### Added
- **`audit` offline token-waste analyzer**: Scans local Claude Code (`~/.claude/projects`) and OpenAI Codex (`~/.codex/sessions`) JSONL logs 100% offline using only the Python standard library to report multi-turn read ping-pong streaks, measured replayed input tokens, and fragile ad-hoc `python -c` / `sed -i` one-liners without exposing file paths or prompt text.
- **Native Multi-Agent Plugin Manifests**: Added `.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `.antigravity-plugin/plugin.json`, and `.agents/plugins/marketplace.json` for zero-script native plugin installation (`/plugin marketplace add nick353/agent-batch-skill`).
- **OpenCode support** in `install.sh` and `uninstall.sh` (`~/.config/opencode/skills`).
- **Reproducible benchmark documentation** (`docs/BENCHMARKS.md`), visual SVG architecture/benchmark diagrams (`assets/`), Chinese documentation (`README.zh-CN.md`), and community benchmark report issue templates.
- **`peek`**, **`slice`**, **`replace`** (5-layer safety contract: `--word`, super-identifier trap detection, `--expect-files`/`--expect-total`, CRLF & `chmod` preservation with atomic `os.replace`, and `--verify` auto-rollback), **`bench`**, and optional **`cmd_cap.pl`**.
