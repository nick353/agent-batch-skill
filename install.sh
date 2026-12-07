#!/usr/bin/env bash
# Install agent-batch skill across Claude Code, OpenAI Codex, Gemini CLI, Cursor, OpenCode & Universal .agents/skills.
set -euo pipefail

cd "$(dirname "$0")"
SKILL_SRC="$(pwd)/skills/agent-batch"
chmod +x "$SKILL_SRC/scripts/agent_batch.py" "$SKILL_SRC/scripts/cmd_cap.pl"

ALL=0
if [[ "${1:-}" == "--all" ]]; then
  ALL=1
fi

TARGETS=(
  "$HOME/.agents/skills"
  "$HOME/.claude/skills"
  "$HOME/.codex/skills"
  "$HOME/.gemini/skills"
  "$HOME/.cursor/skills"
  "$HOME/.config/opencode/skills"
)

INSTALLED=0
for dir in "${TARGETS[@]}"; do
  parent="$(dirname "$dir")"
  if [[ "$ALL" -eq 1 || -d "$parent" || "$dir" == "$HOME/.agents/skills" ]]; then
    mkdir -p "$dir"
    dest="$dir/agent-batch"
    if [[ -e "$dest" && ! -L "$dest" ]]; then
      echo "! Skipped $dest (existing non-symlink directory; move or remove it manually first)"
      continue
    fi
    ln -sfn "$SKILL_SRC" "$dest"
    echo "✓ Installed symlink: $dest -> $SKILL_SRC"
    INSTALLED=$((INSTALLED + 1))
  fi
done

echo ""
echo "Done ($INSTALLED agent skill directories linked)."
echo "Audit your past session token waste: python3 \"$SKILL_SRC/scripts/agent_batch.py\" audit"
