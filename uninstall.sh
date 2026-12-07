#!/usr/bin/env bash
set -euo pipefail

TARGETS=(
  "$HOME/.agents/skills/agent-batch"
  "$HOME/.claude/skills/agent-batch"
  "$HOME/.codex/skills/agent-batch"
  "$HOME/.gemini/skills/agent-batch"
  "$HOME/.cursor/skills/agent-batch"
)

for link in "${TARGETS[@]}"; do
  if [[ -L "$link" ]]; then
    rm -f "$link"
    echo "✓ Removed symlink: $link"
  elif [[ -e "$link" ]]; then
    echo "! Skipped non-symlink path: $link (remove manually if desired)"
  fi
done
