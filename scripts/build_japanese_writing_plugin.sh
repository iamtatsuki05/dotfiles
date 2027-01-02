#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
  echo "Usage: $0 NEW_MARKETPLACE_DIRECTORY" >&2
  exit 2
fi

agent_root="$(cd "$(dirname "$0")/../dotfiles/.agent" && pwd)"
marketplace="$1"
plugin="$marketplace/japanese-writing"
skills=(
  japanese-writing ai-style-review-ja ai-text-score cognitive-rhythm-writing
  core-message-writing japanese-tech-writing natural-japanese nihongo
  shaping-japanese-longform yomiyasu
)

mkdir -- "$marketplace"
mkdir -p "$marketplace/.agents/plugins" "$marketplace/.claude-plugin" \
  "$plugin/.codex-plugin" "$plugin/.claude-plugin"

# Only ship committed files, never local profiles, caches or virtual environments.
git -C "$agent_root" archive HEAD -- "${skills[@]/#/skills/}" | tar -xf - -C "$plugin"
for skill in "${skills[@]}"; do
  test -f "$plugin/skills/$skill/SKILL.md" || { echo "Missing skill: $skill" >&2; exit 1; }
done

cp "$agent_root/apps/japanese-writing/README.md" "$plugin/README.md"

cat > "$marketplace/.claude-plugin/marketplace.json" <<'JSON'
{
  "name": "dotfiles-writing",
  "description": "日本語の文章作成と推敲に使うローカルプラグイン",
  "owner": {"name": "dotfiles"},
  "plugins": [{"name": "japanese-writing", "source": "./japanese-writing", "description": "日本語の執筆と推敲"}]
}
JSON
cp "$marketplace/.claude-plugin/marketplace.json" "$marketplace/.agents/plugins/marketplace.json"

cat > "$plugin/.claude-plugin/plugin.json" <<'JSON'
{
  "name": "japanese-writing",
  "author": {"name": "dotfiles"},
  "version": "1.0.0",
  "description": "読者と目的に合わせて日本語の執筆・構成整理・推敲・文体診断を使い分けます。",
  "skills": "./skills/"
}
JSON
cp "$plugin/.claude-plugin/plugin.json" "$plugin/.codex-plugin/plugin.json"
