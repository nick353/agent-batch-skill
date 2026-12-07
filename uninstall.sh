#!/usr/bin/env bash
# Cleanly remove agent-batch symlinks created by install.sh.
set -euo pipefail

TARGETS=(
  "$HOME/.agents/skills/agent-batch"
  "$HOME/.claude/skills/agent-batch"
  "$HOME/.codex/skills/agent-batch"
  "$HOME/.gemini/skills/agent-batch"
  "$HOME/.cursor/skills/agent-batch"
  "$HOME/.config/opencode/skills/agent-batch"
)

REMOVED=0
for dest in "${TARGETS[@]}"; do
  if [[ -L "$dest" ]]; then
    rm "$dest"
    echo "✓ Removed symlink: $dest"
    REMOVED=$((REMOVED + 1))
  fi
done

echo "Done ($REMOVED symlinks removed)."
