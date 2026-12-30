#!/usr/bin/env zsh

set -euo pipefail

readonly TEST_DIR="${0:A:h}"
readonly REPO_ROOT="${TEST_DIR:h}"
readonly SETUP_AGENT_SCRIPT="$REPO_ROOT/scripts/setup_agent_files.sh"
readonly SYNC_SCRIPT="$REPO_ROOT/dotfiles/.agent/sync.sh"
readonly TEST_ZSH_BIN="${DOTFILES_TEST_ZSH_BIN:-/bin/zsh}"
readonly TEST_TIMEOUT_SECONDS="${DOTFILES_TEST_TIMEOUT_SECONDS:-10}"

source "$TEST_DIR/lib/assertions.sh"

assert_symlink_target() {
  local link_path="$1"
  local expected_target="$2"

  [[ -L "$link_path" ]] || fail "expected symlink: $link_path"
  [[ "$link_path" -ef "$expected_target" ]] || fail "expected $link_path -> $expected_target"
}

run_with_timeout() {
  local timeout_seconds="$1"
  shift

  perl -e 'alarm shift @ARGV; exec @ARGV' "$timeout_seconds" "$@" || fail "command timed out: $*"
}

create_agent_fixture_repo() {
  local repo="$1"

  mkdir -p \
    "$repo/scripts/agent" \
    "$repo/dotfiles/.agent/apps/claude" \
    "$repo/dotfiles/.agent/apps/copilot" \
    "$repo/dotfiles/.agent/apps/codex" \
    "$repo/dotfiles/.agent/apps/cursor" \
    "$repo/dotfiles/.agent/apps/devin" \
    "$repo/dotfiles/.agent/apps/antigravity-cli/plugins/dotfiles-agent" \
    "$repo/dotfiles/.agent/apps/hermes-agent/agent-hooks" \
    "$repo/dotfiles/.agent/apps/hermes-agent/plugins/japanese-prose-lint" \
    "$repo/dotfiles/.agent/apps/opencode/plugins" \
    "$repo/dotfiles/.agent/apps/openclaw/extensions/japanese-prose-lint" \
    "$repo/dotfiles/.agent/apps/grok" \
    "$repo/dotfiles/.agent/apps/pi/extensions" \
    "$repo/dotfiles/.agent/apps/deepseek" \
    "$repo/dotfiles/.agent/apps/muse" \
    "$repo/dotfiles/.agent/hooks" \
    "$repo/dotfiles/.agent/skills" \
    "$repo/dotfiles/.agent/pets"

  git init -q "$repo"
  cp "$REPO_ROOT/scripts/sync_agent_skills.py" "$repo/scripts/sync_agent_skills.py"
  cp "$REPO_ROOT/dotfiles/.agent/apps/antigravity-cli/read-full-dotfiles-rules.md" "$repo/dotfiles/.agent/apps/antigravity-cli/"
  cp "$SETUP_AGENT_SCRIPT" "$repo/scripts/setup_agent_files.sh"
  cp "$REPO_ROOT/scripts/agent/merge_runtime_configs.py" "$repo/scripts/agent/"
  cp "$REPO_ROOT/scripts/gemini_notebook.py" "$repo/scripts/"
  cp "$REPO_ROOT/scripts/agent-run-compact" "$repo/scripts/agent-run-compact"
  print -r -- '{"defaultProvider":"openai","defaultModel":"gpt-6-luna","defaultThinkingLevel":"high"}' > "$repo/dotfiles/.agent/apps/pi/settings.json"
  print -r -- '{"mcpServers":{"deepwiki":{"url":"https://mcp.deepwiki.com/mcp"}}}' > "$repo/dotfiles/.agent/apps/pi/mcp.json"
  print -r -- 'export default function () {}' > "$repo/dotfiles/.agent/apps/pi/extensions/dotfiles.ts"
  print -r -- 'export default function () {}' > "$repo/dotfiles/.agent/apps/pi/extensions/rtk.ts"
  print -r -- '[]' > "$repo/dotfiles/.agent/apps/deepseek/cordis.patch.yml"
  print -r -- '{"name":"@dotfiles/deepseek-native","type":"module"}' > "$repo/dotfiles/.agent/apps/deepseek/package.json"
  print -r -- '{"schema_version":1,"hooks":{"Stop":[{"hooks":[{"type":"command","command":"notify"}]}]},"mcp_servers":{"deepwiki":{"transport":"streamable_http","url":"https://mcp.deepwiki.com/mcp"}}}' > "$repo/dotfiles/.agent/apps/muse/settings.json"
  cp "$SYNC_SCRIPT" "$repo/dotfiles/.agent/sync.sh"
  print -r -- '# agent prompt' > "$repo/dotfiles/.agent/AGENTS.md"
  print -r -- '#!/usr/bin/env bash' > "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  print -r -- '#!/usr/bin/env bash' > "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  print -r -- '#!/usr/bin/env bash' > "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  print -r -- '#!/usr/bin/env bash' > "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  print -r -- '# hooks docs' > "$repo/dotfiles/.agent/hooks/README.md"
  print -r -- '# hooks docs ja' > "$repo/dotfiles/.agent/hooks/README_JA.md"
  chmod +x "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  chmod +x "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  chmod +x "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  chmod +x "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  chmod +x \
    "$repo/scripts/agent-run-compact" \
    "$repo/scripts/setup_agent_files.sh" \
    "$repo/dotfiles/.agent/sync.sh"

  cat > "$repo/dotfiles/.agent/apps/claude/settings.json" <<'EOF'
{"cleanupPeriodDays":36500,"hooks":{"Notification":[{"matcher":"idle_prompt","hooks":[{"type":"command","command":"~/.claude/hooks/agent_turn_done_notify.sh","timeout":5}]}],"Stop":[{"hooks":[{"type":"command","command":"~/.claude/hooks/agent_turn_done_notify.sh","timeout":5}]}]}}
EOF
  cat > "$repo/dotfiles/.agent/apps/claude/.mcp.json" <<'EOF'
{"mcpServers":{"codex":{"command":"codex","args":["mcp-server"]}}}
EOF
  cat > "$repo/dotfiles/.agent/apps/copilot/mcp-config.json" <<'EOF'
{"mcpServers":{"playwright":{"type":"local","command":"bunx","args":["@playwright/mcp@latest"],"env":{},"tools":["*"]}}}
EOF
  cat > "$repo/dotfiles/.agent/apps/copilot/settings.json" <<'EOF'
{"autoUpdate":false,"respectGitignore":true,"allowedUrls":["github.com"],"hooks":{"sessionStart":[{"type":"command","bash":"zsh \"$HOME/.copilot/hooks/agent_context_reminder.sh\""}],"userPromptSubmitted":[{"type":"command","bash":"zsh \"$HOME/.copilot/hooks/agent_context_reminder.sh\""}],"agentStop":[{"type":"command","bash":"zsh \"$HOME/.copilot/hooks/agent_turn_done_notify.sh\"","timeoutSec":5}],"postToolUse":[{"type":"command","bash":"zsh \"$HOME/.copilot/hooks/jupytext_sync.sh\""}]}}
EOF
  cat > "$repo/dotfiles/.agent/apps/codex/hooks.json" <<'EOF'
{"hooks":{"SessionStart":[{"matcher":".*","hooks":[{"type":"command","command":"~/.codex/hooks/agent_context_reminder.sh"}]}],"PostToolUse":[{"matcher":".*","hooks":[{"type":"command","command":"~/.codex/hooks/jupytext_sync.sh"}]}]}}
EOF
  cat > "$repo/dotfiles/.agent/apps/codex/config.toml" <<'EOF'
model = "gpt-5.4"
sandbox_mode = "workspace-write"

[features]
hooks = true

[sandbox_workspace_write]
network_access = true
EOF
  cat > "$repo/dotfiles/.agent/apps/devin/config.json" <<'EOF'
{"auto_update":false,"include_gitignored_files":false,"respect_gitignore":true,"permissions":{"deny":["Read(**/.env*)","Write(**/.env*)"]},"mcpServers":{"playwright":{"command":"bunx","args":["@playwright/mcp@latest"],"env":{}}},"hooks":{"SessionStart":[{"matcher":".*","hooks":[{"type":"command","command":"~/.config/devin/hooks/agent_context_reminder.sh"}]}],"UserPromptSubmit":[{"matcher":".*","hooks":[{"type":"command","command":"~/.config/devin/hooks/agent_context_reminder.sh"}]}],"Stop":[{"matcher":".*","hooks":[{"type":"command","command":"~/.config/devin/hooks/agent_turn_done_notify.sh","timeout":5}]}],"PostToolUse":[{"matcher":".*","hooks":[{"type":"command","command":"~/.config/devin/hooks/jupytext_sync.sh"}]}]}}
EOF
  cat > "$repo/dotfiles/.agent/apps/antigravity-cli/settings.json" <<'EOF'
{"enableTerminalSandbox":false,"permissions":{"deny":["command(rm -rf)"]}}
EOF
  cat > "$repo/dotfiles/.agent/apps/antigravity-cli/plugins/dotfiles-agent/plugin.json" <<'EOF'
{"name":"dotfiles-agent","version":"0.1.0","description":"dotfiles-managed Antigravity CLI customization"}
EOF
  cat > "$repo/dotfiles/.agent/apps/antigravity-cli/plugins/dotfiles-agent/mcp_config.json" <<'EOF'
{"mcpServers":{"playwright":{"command":"bunx","args":["@playwright/mcp@latest"],"env":{}}}}
EOF
  cat > "$repo/dotfiles/.agent/apps/antigravity-cli/plugins/dotfiles-agent/hooks.json" <<'EOF'
{"dotfiles-context-reminder":{"PreInvocation":[{"type":"command","command":"~/.gemini/antigravity-cli/hooks/agent_context_reminder.sh"}]},"dotfiles-jupytext-sync":{"PostToolUse":[{"matcher":"write_to_file|replace_file_content|multi_replace_file_content","hooks":[{"type":"command","command":"~/.gemini/antigravity-cli/hooks/jupytext_sync.sh"}]}]},"dotfiles-turn-done-notify":{"Stop":[{"type":"command","command":"~/.gemini/antigravity-cli/hooks/agent_turn_done_notify.sh","timeout":5}]}}
EOF
  cat > "$repo/dotfiles/.agent/apps/cursor/mcp.json" <<'EOF'
{"mcpServers":{"codex":{"command":"codex","args":["mcp-server"]}}}
EOF
  cat > "$repo/dotfiles/.agent/apps/cursor/cli-config.json" <<'EOF'
{"version":1,"editor":{"vimMode":false},"permissions":{"allow":[],"deny":[]}}
EOF
  cat > "$repo/dotfiles/.agent/apps/cursor/hooks.json" <<'EOF'
{"version":1,"hooks":{"sessionStart":[{"command":"zsh \"$HOME/.cursor/hooks/agent_context_reminder.sh\""}],"beforeSubmitPrompt":[{"command":"zsh \"$HOME/.cursor/hooks/agent_context_reminder.sh\""}],"postToolUse":[{"command":"zsh \"$HOME/.cursor/hooks/agent_context_reminder.sh\""}],"stop":[{"command":"zsh \"$HOME/.cursor/hooks/agent_turn_done_notify.sh\""}],"afterFileEdit":[{"command":"zsh \"$HOME/.cursor/hooks/jupytext_sync.sh\""}]}}
EOF
  cat > "$repo/dotfiles/.agent/apps/opencode/opencode.json" <<'EOF'
{"$schema":"https://opencode.ai/config.json","autoupdate":false,"instructions":["~/.config/opencode/AGENTS.md"],"permission":{"bash":"ask","webfetch":"allow","read":{"**/.env":"deny"},"edit":{"**/.env":"deny"}},"mcp":{"playwright":{"type":"local","command":["bunx","@playwright/mcp@latest"],"enabled":true}}}
EOF
  print -r -- 'export const JupytextSync = async () => ({})' > "$repo/dotfiles/.agent/apps/opencode/plugins/jupytext-sync.js"
  print -r -- 'export const SecretProtection = async () => ({})' > "$repo/dotfiles/.agent/apps/opencode/plugins/secret-protection.js"
  print -r -- 'export const AgentContextReminder = async () => ({})' > "$repo/dotfiles/.agent/apps/opencode/plugins/agent-context-reminder.js"
  print -r -- 'export const AgentTurnDoneNotify = async () => ({ event: async ({ event }) => { if (event.type === "session.idle") return } })' > "$repo/dotfiles/.agent/apps/opencode/plugins/agent-turn-done-notify.js"
  print -r -- 'export const JapaneseProseLint = async () => ({})' > "$repo/dotfiles/.agent/apps/opencode/plugins/japanese-prose-lint.js"
  cat > "$repo/dotfiles/.agent/apps/hermes-agent/config.yaml" <<'EOF'
hooks_auto_accept: true
hooks:
  pre_llm_call:
    - matcher: ".*"
      command: "~/.hermes/agent-hooks/agent_context_reminder.sh"
  post_llm_call:
    - matcher: ".*"
      command: "~/.hermes/agent-hooks/agent_turn_done_notify.sh"
  pre_tool_call:
    - matcher: "read_file|write_file|patch|terminal"
      command: "~/.hermes/agent-hooks/secret-protection.sh"
  post_tool_call:
    - matcher: "write_file|patch"
      command: "~/.hermes/agent-hooks/jupytext_sync.sh"
mcp_servers:
  playwright:
    command: "bunx"
    args: ["@playwright/mcp@latest"]
EOF
  print -r -- '#!/usr/bin/env bash' > "$repo/dotfiles/.agent/apps/hermes-agent/agent-hooks/secret-protection.sh"
  chmod +x "$repo/dotfiles/.agent/apps/hermes-agent/agent-hooks/secret-protection.sh"
  print -r -- 'name: japanese-prose-lint' > "$repo/dotfiles/.agent/apps/hermes-agent/plugins/japanese-prose-lint/plugin.yaml"
  print -r -- 'def register(ctx): pass' > "$repo/dotfiles/.agent/apps/hermes-agent/plugins/japanese-prose-lint/__init__.py"
  cat > "$repo/dotfiles/.agent/apps/openclaw/openclaw.json" <<'EOF'
{"agents":{"defaults":{"workspace":"~/.openclaw/workspace","skipBootstrap":true}},"tools":{"profile":"coding"},"hooks":{"internal":{"enabled":true,"entries":{"bootstrap-extra-files":{"enabled":true,"paths":["AGENTS.md"]}}}},"mcp":{"servers":{"playwright":{"command":"bunx","args":["@playwright/mcp@latest"]}}}}
EOF
  print -r -- '{"id":"japanese-prose-lint"}' > "$repo/dotfiles/.agent/apps/openclaw/extensions/japanese-prose-lint/openclaw.plugin.json"
  print -r -- 'export default {}' > "$repo/dotfiles/.agent/apps/openclaw/extensions/japanese-prose-lint/index.js"
  cat > "$repo/dotfiles/.agent/apps/grok/config.toml" <<'EOF'
[cli]
installer = "npm"
auto_update = true

[mcp_servers.codex]
command = "codex"
args = ["mcp-server"]
enabled = true

[mcp_servers.playwright]
command = "bunx"
args = ["@playwright/mcp@latest"]
enabled = true

[mcp_servers.deepwiki]
url = "https://mcp.deepwiki.com/mcp"
enabled = true

[mcp_servers.devin]
url = "https://mcp.devin.ai/mcp"
type = "http"
headers = { Authorization = "Bearer ${DEVIN_API_KEY}" }
enabled = true

[mcp_servers.notion]
url = "https://mcp.notion.com/mcp"
type = "http"
enabled = true

[mcp_servers.figma]
url = "https://mcp.figma.com/mcp"
type = "http"
enabled = true

EOF
}

test_agent_sync_only_new_agents_preserves_existing_settings() {
  local repo home_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.claude" "$home_dir/.pi/agent/extensions"
  print -r -- 'existing claude settings' > "$home_dir/.claude/settings.json"
  print -r -- 'existing extension' > "$home_dir/.pi/agent/extensions/user.ts"
  print -r -- '{"deviceId":"fixture-device","theme":"custom"}' > "$home_dir/.pi/agent/settings.json"
  print -r -- '{"mcpServers":{"user-server":{"url":"https://example.test/mcp"}}}' > "$home_dir/.pi/agent/mcp.json"

  HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only pi --dry-run >/dev/null
  assert_not_exists "$home_dir/.pi/agent/extensions/rtk.ts"
  assert_not_contains "$home_dir/.pi/agent/settings.json" 'defaultModel'
  local iteration
  for iteration in 1 2; do
    HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
      "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only pi >/dev/null
  done
  assert_contains "$home_dir/.claude/settings.json" 'existing claude settings'
  assert_contains "$home_dir/.pi/agent/extensions/user.ts" 'existing extension'
  assert_symlink_target "$home_dir/.pi/agent/extensions/rtk.ts" "$repo/dotfiles/.agent/apps/pi/extensions/rtk.ts"
  assert_symlink_target "$home_dir/.pi/agent/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_not_exists "$home_dir/.dsh"
  python3 - "$home_dir/.pi/agent" <<'PY'
import json, sys
from pathlib import Path
root=Path(sys.argv[1])
settings=json.loads((root/'settings.json').read_text())
assert settings['defaultModel']=='gpt-6-luna'
assert settings['deviceId']=='fixture-device' and settings['theme']=='custom'
servers=json.loads((root/'mcp.json').read_text())['mcpServers']
assert set(servers)=={'deepwiki','user-server'}
assert servers['user-server']['url']=='https://example.test/mcp'
PY

  HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only deepseek >/dev/null
  assert_contains "$home_dir/.claude/settings.json" 'existing claude settings'
  assert_symlink_target "$home_dir/.dsh/cordis.patch.yml" "$repo/dotfiles/.agent/apps/deepseek/cordis.patch.yml"
  assert_symlink_target "$home_dir/.dsh/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$home_dir/.dsh/profiles/web/node_modules/@dotfiles/deepseek-native" "$repo/dotfiles/.agent/apps/deepseek"
  assert_symlink_target "$home_dir/.dsh/profiles/headless/node_modules/@dotfiles/deepseek-native" "$repo/dotfiles/.agent/apps/deepseek"
}

test_agent_sync_only_muse_merges_settings_and_links_shared_files() {
  local repo home_dir muse_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  muse_dir="$home_dir/.config/muse"
  mkdir -p "$muse_dir" "$home_dir/.claude"
  print -r -- 'existing claude settings' > "$home_dir/.claude/settings.json"
  mkdir -p "$muse_dir/hooks"
  print -r -- '# personal script' > "$muse_dir/hooks/personal.sh"
  cat > "$muse_dir/settings.json" <<'JSON'
{
  "schema_version": 1,
  "managed_hooks_path": "/tmp/superset/hooks.json",
  "tui": {"foreign_context_notice_shown": true},
  "mcp_servers": {"user-server": {"transport": "stdio", "command": "user-mcp"}},
  "hooks": {
    "PreToolUse": [{"hooks": [{"type": "command", "command": "user-guard"}]}],
    "Stop": [
      {"hooks": [{"type": "command", "command": "user-stop"}]},
      {"hooks": [{"type": "command", "command": "$HOME/.config/muse/hooks/old_notify.sh"}]},
      {"hooks": [{"type": "command", "command": "bash /projects/muse/hooks/personal.sh"}]},
      {"matcher": "keep", "hooks": [
        {"type": "command", "command": "$HOME/.config/muse/hooks/old_notify.sh"},
        {"type": "command", "command": "personal-mixed"}
      ]},
      {"hooks": [{"type": "command", "command": "echo /projects/muse/hooks/personal.sh"}]},
      {"hooks": [{"type": "command", "command": "~missing-test-profile-zzzz/work.sh"}]},
      {"hooks": [{"type": "command", "command": "$HOME/.config/muse/hooks/personal.sh"}]}
    ]
  }
}
JSON

  HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only muse --dry-run >/dev/null
  assert_not_exists "$muse_dir/AGENTS.md"
  assert_not_contains "$muse_dir/settings.json" 'deepwiki'

  local iteration
  for iteration in 1 2; do
    HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
      "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only muse >/dev/null
  done
  assert_contains "$home_dir/.claude/settings.json" 'existing claude settings'
  assert_symlink_target "$muse_dir/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$muse_dir/skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$muse_dir/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$muse_dir/hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_symlink_target "$muse_dir/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  [[ -f "$muse_dir/settings.json" && ! -L "$muse_dir/settings.json" ]] || fail "Muse settings must stay a regular file"
  assert_not_exists "$home_dir/.pi"
  assert_not_exists "$home_dir/.dsh"
  python3 - "$muse_dir/settings.json" <<'PY'
import json, sys
settings = json.load(open(sys.argv[1]))
assert settings["schema_version"] == 1
assert settings["managed_hooks_path"] == "/tmp/superset/hooks.json"
assert settings["tui"] == {"foreign_context_notice_shown": True}
assert settings["hooks"]["PreToolUse"] == [{"hooks": [{"type": "command", "command": "user-guard"}]}]
stop = settings["hooks"]["Stop"]
assert [hook["command"] for entry in stop for hook in entry["hooks"]] == [
    "user-stop", "bash /projects/muse/hooks/personal.sh", "personal-mixed",
    "echo /projects/muse/hooks/personal.sh", "~missing-test-profile-zzzz/work.sh",
    "$HOME/.config/muse/hooks/personal.sh", "notify",
]
assert stop[2]["matcher"] == "keep"
assert set(settings["mcp_servers"]) == {"deepwiki", "user-server"}
assert settings["mcp_servers"]["user-server"]["command"] == "user-mcp"
PY
}

test_muse_setup_runs_official_installer_without_editing_shell_profiles() {
  local temp_root fake_bin capture
  make_temp_dir
  temp_root="$REPLY"
  fake_bin="$temp_root/bin"
  capture="$temp_root/installer.env"
  mkdir -p "$fake_bin"
  cat > "$fake_bin/curl" <<'EOF'
#!/bin/sh
url=""
output=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --output) output="$2"; shift ;;
    --proto) shift ;;
    -*) ;;
    *) url="$1" ;;
  esac
  shift
done
printf '%s\n' "$url" > "$MUSE_TEST_CAPTURE.url"
printf '%s\n' 'printf "%s\n" "${MUSE_NO_MODIFY_PATH:-unset}" > "$MUSE_TEST_CAPTURE"' > "$output"
EOF
  chmod +x "$fake_bin/curl"

  PATH="$fake_bin:$PATH" MUSE_TEST_CAPTURE="$capture" bash "$REPO_ROOT/scripts/setup_muse.sh" >/dev/null
  [[ "$(cat "$capture.url")" == "https://dev.meta.ai/install.sh" ]] || fail "unexpected Muse installer URL"
  [[ "$(cat "$capture")" == "1" ]] || fail "Muse installer must run with MUSE_NO_MODIFY_PATH=1"
}

test_agent_sync_preserves_conflicting_muse_files() {
  local repo home_dir muse_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  muse_dir="$home_dir/.config/muse"
  mkdir -p "$muse_dir"
  print -r -- '# personal muse rules' > "$muse_dir/AGENTS.md"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only muse >/dev/null 2>&1; then
    fail "expected an existing Muse AGENTS.md to stop the sync"
  fi
  assert_contains "$muse_dir/AGENTS.md" '# personal muse rules'
  assert_not_exists "$muse_dir/skills"

  rm -f "$muse_dir/AGENTS.md"
  print -r -- '{"schema_version":2,"future":true}' > "$muse_dir/settings.json"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only muse >/dev/null 2>&1; then
    fail "expected a newer Muse settings schema to stop the sync"
  fi
  [[ "$(cat "$muse_dir/settings.json")" == '{"schema_version":2,"future":true}' ]] || fail "newer Muse settings changed"
}

test_muse_app_setup_verifies_meta_signature_before_install() {
  local temp_root fake_bin apps_dir
  make_temp_dir
  temp_root="$REPLY"
  fake_bin="$temp_root/bin"
  apps_dir="$temp_root/Applications"
  mkdir -p "$fake_bin" "$apps_dir"
  print -r -- '#!/bin/sh
echo Darwin' > "$fake_bin/uname"
  cat > "$fake_bin/curl" <<'EOF'
#!/bin/sh
output=""
url=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --output) output="$2"; shift ;;
    --proto) shift ;;
    -*) ;;
    *) url="$1" ;;
  esac
  shift
done
printf '%s\n' "$url" >> "$MUSE_APP_TEST_LOG"
case "$url" in
  *appcast.xml*) printf '%s\n' '<rss><channel><item><enclosure url="https://cdn.example.test/Muse.dmg?sig=1&amp;x=2"/></item></channel></rss>' > "$output" ;;
  *) printf 'dmg' > "$output" ;;
esac
EOF
  cat > "$fake_bin/hdiutil" <<'EOF'
#!/bin/sh
if [ "$1" = attach ]; then
  while [ "$#" -gt 0 ]; do
    [ "$1" = -mountpoint ] && mkdir -p "$2/Muse.app/Contents" && printf 'app' > "$2/Muse.app/Contents/marker"
    shift
  done
fi
EOF
  print -r -- '#!/bin/sh
[ "$1" = -dv ] && echo "TeamIdentifier=$MUSE_APP_TEST_TEAM" >&2
exit 0' > "$fake_bin/codesign"
  print -r -- '#!/bin/sh
exit 0' > "$fake_bin/spctl"
  print -r -- '#!/bin/sh
cp -R "$1" "$2"' > "$fake_bin/ditto"
  chmod +x "$fake_bin"/*

  if PATH="$fake_bin:$PATH" MUSE_APP_INSTALL_DIR="$apps_dir" MUSE_APP_TEST_TEAM=OTHERTEAM \
    MUSE_APP_TEST_LOG="$temp_root/curl.log" bash "$REPO_ROOT/scripts/setup_muse_app.sh" >/dev/null 2>&1; then
    fail "Muse app signed by another team must not install"
  fi
  assert_not_exists "$apps_dir/Muse.app"

  PATH="$fake_bin:$PATH" MUSE_APP_INSTALL_DIR="$apps_dir" MUSE_APP_TEST_TEAM=V9WTTPBFK9 \
    MUSE_APP_TEST_LOG="$temp_root/curl.log" bash "$REPO_ROOT/scripts/setup_muse_app.sh" >/dev/null
  assert_contains "$apps_dir/Muse.app/Contents/marker" 'app'
  assert_contains "$temp_root/curl.log" 'https://www.facebook.com/endo/release/appcast.xml?channel=production'
  assert_contains "$temp_root/curl.log" 'https://cdn.example.test/Muse.dmg?sig=1&x=2'

  : > "$temp_root/curl.log"
  PATH="$fake_bin:$PATH" MUSE_APP_INSTALL_DIR="$apps_dir" MUSE_APP_TEST_TEAM=V9WTTPBFK9 \
    MUSE_APP_TEST_LOG="$temp_root/curl.log" bash "$REPO_ROOT/scripts/setup_muse_app.sh" >/dev/null
  [[ ! -s "$temp_root/curl.log" ]] || fail "installed Muse app must not be downloaded again"
}

test_agent_sync_rejects_symlinked_muse_settings() {
  local repo home_dir muse_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  muse_dir="$home_dir/.config/muse"
  mkdir -p "$muse_dir"
  print -r -- '{"schema_version":1}' > "$home_dir/foreign-settings.json"
  ln -s "$home_dir/foreign-settings.json" "$muse_dir/settings.json"

  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only muse >/dev/null 2>&1; then
    fail "expected a symlinked Muse settings file to fail"
  fi
  assert_not_exists "$muse_dir/AGENTS.md"
  [[ "$(cat "$home_dir/foreign-settings.json")" == '{"schema_version":1}' ]] || fail "foreign Muse settings changed"
}

test_agent_sync_preserves_unmanaged_new_agent_integrations() {
  local repo home_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.pi/agent/extensions" "$home_dir/.dsh"
  print -r -- 'custom rtk extension' > "$home_dir/.pi/agent/extensions/rtk.ts"
  print -r -- '# custom patch' > "$home_dir/.dsh/cordis.patch.yml"
  local agent
  for agent in pi deepseek; do
    if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
      "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --only "$agent" >/dev/null 2>&1; then
      fail "expected a conflicting $agent integration to fail"
    fi
  done
  assert_contains "$home_dir/.pi/agent/extensions/rtk.ts" 'custom rtk extension'
  assert_contains "$home_dir/.dsh/cordis.patch.yml" '# custom patch'
  assert_not_exists "$home_dir/.pi/agent/AGENTS.md"
  assert_not_exists "$home_dir/.dsh/AGENTS.md"
}

test_agent_sync_registers_deepseek_and_pi() {
  local repo home_dir skill_root
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  skill_root="$repo/dotfiles/.agent/skills"
  mkdir -p "$skill_root/research/example" "$skill_root/top-level" "$skill_root/.system/hidden" \
    "$home_dir/.dsh/skills/local" "$home_dir/.pi/agent"
  print -r -- 'nested skill' > "$skill_root/research/example/SKILL.md"
  print -r -- 'top-level skill' > "$skill_root/top-level/SKILL.md"
  print -r -- 'hidden skill' > "$skill_root/.system/hidden/SKILL.md"
  print -r -- 'local skill' > "$home_dir/.dsh/skills/local/SKILL.md"
  print -r -- '{"theme":"user-choice"}' > "$home_dir/.pi/agent/settings.json"

  HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --dry-run >/dev/null
  assert_not_exists "$home_dir/.dsh/AGENTS.md"
  assert_not_exists "$home_dir/.dsh/skills/dotfiles-research--example"

  local iteration
  for iteration in 1 2; do
    HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
      "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null
  done
  assert_symlink_target "$home_dir/.dsh/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$home_dir/.pi/agent/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$home_dir/.config/muse/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$home_dir/.config/muse/skills" "$skill_root"
  assert_contains "$home_dir/.config/muse/settings.json" '"schema_version": 1'
  [[ -d "$home_dir/.pi/agent/skills" && ! -L "$home_dir/.pi/agent/skills" ]] || fail "expected managed Pi projection"
  assert_symlink_target "$home_dir/.pi/agent/skills/research/example" "$skill_root/research/example"
  assert_symlink_target "$home_dir/.grok/dotfiles-skills" "$skill_root"
  assert_symlink_target "$home_dir/.dsh/skills/dotfiles-research--example" "$skill_root/research/example"
  assert_symlink_target "$home_dir/.dsh/skills/dotfiles-top-level" "$skill_root/top-level"
  assert_not_exists "$home_dir/.dsh/skills/dotfiles-.system--hidden"
  assert_contains "$home_dir/.dsh/skills/local/SKILL.md" 'local skill'
  assert_contains "$home_dir/.pi/agent/settings.json" 'user-choice'

  rm -f "$skill_root/top-level/SKILL.md"
  HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null
  [[ ! -L "$home_dir/.dsh/skills/dotfiles-top-level" ]] || fail "stale managed DeepSeek skill link remains"
  assert_file "$home_dir/.dsh/skills/local/SKILL.md"
}

test_agent_sync_preserves_conflicting_deepseek_skills() {
  local repo home_dir skill_root
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  skill_root="$repo/dotfiles/.agent/skills"
  mkdir -p "$skill_root/example" "$home_dir/.dsh/skills/dotfiles-example"
  print -r -- 'shared skill' > "$skill_root/example/SKILL.md"
  print -r -- 'user skill' > "$home_dir/.dsh/skills/dotfiles-example/SKILL.md"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null 2>&1; then
    fail "expected a conflicting DeepSeek skill to fail"
  fi
  assert_contains "$home_dir/.dsh/skills/dotfiles-example/SKILL.md" 'user skill'

  mv "$home_dir/.dsh/skills/dotfiles-example" "$home_dir/foreign-skill"
  ln -s "$home_dir/foreign-skill" "$home_dir/.dsh/skills/dotfiles-example"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null 2>&1; then
    fail "expected a foreign DeepSeek skill link to fail"
  fi
  assert_symlink_target "$home_dir/.dsh/skills/dotfiles-example" "$home_dir/foreign-skill"

  mv "$home_dir/.dsh/skills" "$home_dir/foreign-skills"
  ln -s "$home_dir/foreign-skills" "$home_dir/.dsh/skills"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null 2>&1; then
    fail "expected a symlinked DeepSeek skill root to fail"
  fi
  assert_symlink_target "$home_dir/.dsh/skills" "$home_dir/foreign-skills"
  assert_contains "$home_dir/foreign-skills/dotfiles-example/SKILL.md" 'user skill'
}

test_agent_sync_preserves_foreign_pi_skills() {
  local repo home_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.pi/agent" "$home_dir/custom-skills"
  print -r -- 'user skill' > "$home_dir/custom-skills/SKILL.md"
  ln -s "$home_dir/custom-skills" "$home_dir/.pi/agent/skills"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null 2>&1; then
    fail "expected a foreign Pi skills symlink to fail"
  fi
  assert_symlink_target "$home_dir/.pi/agent/skills" "$home_dir/custom-skills"
  assert_contains "$home_dir/custom-skills/SKILL.md" 'user skill'
  assert_not_exists "$home_dir/.dsh/skills"

  rm "$home_dir/.pi/agent/skills"
  print -r -- 'user file' > "$home_dir/.pi/agent/skills"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null 2>&1; then
    fail "expected a conflicting Pi skills file to fail"
  fi
  assert_contains "$home_dir/.pi/agent/skills" 'user file'
}

test_agent_sync_preserves_foreign_grok_skills() {
  local repo home_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.grok" "$home_dir/custom-skills"
  print -r -- 'user skill' > "$home_dir/custom-skills/SKILL.md"
  ln -s "$home_dir/custom-skills" "$home_dir/.grok/dotfiles-skills"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null 2>&1; then
    fail "expected foreign Grok shared skill link to fail"
  fi
  assert_symlink_target "$home_dir/.grok/dotfiles-skills" "$home_dir/custom-skills"
  assert_contains "$home_dir/custom-skills/SKILL.md" 'user skill'
  assert_not_exists "$home_dir/.dsh/skills"
  assert_not_exists "$home_dir/.codex/skills"
}

test_agent_sync_rejects_deepseek_flattened_name_collision() {
  local repo home_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  create_agent_fixture_repo "$repo"
  mkdir -p "$repo/dotfiles/.agent/skills/group/skill" "$repo/dotfiles/.agent/skills/group--skill"
  print -r -- 'nested' > "$repo/dotfiles/.agent/skills/group/skill/SKILL.md"
  print -r -- 'flat' > "$repo/dotfiles/.agent/skills/group--skill/SKILL.md"
  if HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" >/dev/null 2>&1; then
    fail "expected colliding DeepSeek skill paths to fail"
  fi
  assert_not_exists "$home_dir/.dsh/skills/dotfiles-group--skill"
}

test_agent_sync_links_managed_files_and_generates_runtime_state() {
  local repo
  local home_dir
  local xdg_config_home
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  xdg_config_home="$home_dir/.config"

  create_agent_fixture_repo "$repo"
  mkdir -p "$xdg_config_home/shell"
  {
    print -r -- 'export DEVIN_API_KEY=test-key'
    print -r -- 'export OPENCODE_API_KEY=opencode-test-key'
  } > "$xdg_config_home/shell/secrets.env"

  HOME="$home_dir" XDG_CONFIG_HOME="$xdg_config_home" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" >/dev/null

  HOME="$home_dir" XDG_CONFIG_HOME="$xdg_config_home" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" >/dev/null

  assert_symlink_target "$home_dir/.local/bin/gemini-notebook" "$repo/scripts/gemini_notebook.py"
  assert_symlink_target "$home_dir/.local/bin/agent-run-compact" "$repo/scripts/agent-run-compact"
  assert_not_exists "$home_dir/.local/bin/pytest"
  assert_not_exists "$home_dir/.local/bin/npm"
  assert_symlink_target "$home_dir/.claude/settings.json" "$repo/dotfiles/.agent/apps/claude/settings.json"
  assert_not_exists "$repo/AGENTS.md"
  assert_symlink_target "$home_dir/.claude/.mcp.json" "$repo/dotfiles/.agent/apps/claude/.mcp.json"
  assert_symlink_target "$home_dir/.claude/CLAUDE.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$home_dir/.claude/skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$home_dir/.claude/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_symlink_target "$home_dir/.claude/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$home_dir/.claude/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$home_dir/.claude/hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_not_exists "$home_dir/.claude/hooks/README.md"
  assert_not_exists "$home_dir/.claude/hooks/README_JA.md"
  assert_contains "$home_dir/.claude/settings.json" '"Notification"'
  assert_contains "$home_dir/.claude/settings.json" '"idle_prompt"'
  assert_contains "$home_dir/.claude/settings.json" '"Stop"'
  assert_contains "$home_dir/.claude/settings.json" 'agent_turn_done_notify.sh'
  assert_symlink_target "$home_dir/.copilot/copilot-instructions.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$home_dir/.copilot/skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$home_dir/.copilot/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_symlink_target "$home_dir/.copilot/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$home_dir/.copilot/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$home_dir/.copilot/hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_symlink_target "$home_dir/.copilot/settings.json" "$repo/dotfiles/.agent/apps/copilot/settings.json"
  assert_symlink_target "$home_dir/.copilot/mcp-config.json" "$repo/dotfiles/.agent/apps/copilot/mcp-config.json"
  assert_contains "$home_dir/.copilot/settings.json" '"respectGitignore"'
  assert_contains "$home_dir/.copilot/settings.json" '"allowedUrls"'
  assert_contains "$home_dir/.copilot/settings.json" '"sessionStart"'
  assert_contains "$home_dir/.copilot/settings.json" '"userPromptSubmitted"'
  assert_contains "$home_dir/.copilot/settings.json" 'agent_context_reminder.sh'
  assert_contains "$home_dir/.copilot/settings.json" '"postToolUse"'
  assert_contains "$home_dir/.copilot/settings.json" '"agentStop"'
  assert_contains "$home_dir/.copilot/settings.json" 'agent_turn_done_notify.sh'
  assert_contains "$home_dir/.copilot/mcp-config.json" '"mcpServers"'
  assert_contains "$home_dir/.copilot/mcp-config.json" '"playwright"'
  assert_symlink_target "$xdg_config_home/devin/config.json" "$repo/dotfiles/.agent/apps/devin/config.json"
  assert_symlink_target "$xdg_config_home/devin/skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$xdg_config_home/devin/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_symlink_target "$xdg_config_home/devin/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$xdg_config_home/devin/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$xdg_config_home/devin/hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_contains "$xdg_config_home/devin/config.json" '"mcpServers"'
  assert_contains "$xdg_config_home/devin/config.json" '"playwright"'
  assert_contains "$xdg_config_home/devin/config.json" '"respect_gitignore"'
  assert_contains "$xdg_config_home/devin/config.json" '"SessionStart"'
  assert_contains "$xdg_config_home/devin/config.json" '"UserPromptSubmit"'
  assert_contains "$xdg_config_home/devin/config.json" 'agent_context_reminder.sh'
  assert_contains "$xdg_config_home/devin/config.json" '"Stop"'
  assert_contains "$xdg_config_home/devin/config.json" 'agent_turn_done_notify.sh'
  assert_contains "$xdg_config_home/devin/config.json" 'Read(**/.env*)'
  local app_plugin="$home_dir/.gemini/config/plugins/dotfiles-agent"
  local component
  for component in plugin.json hooks.json mcp_config.json rules/AGENTS.md skills; do
    assert_symlink_target "$app_plugin/$component" "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/$component"
  done
  assert_symlink_target "$home_dir/.gemini/config/rules/read-full-dotfiles-rules.md" "$repo/dotfiles/.agent/apps/antigravity-cli/read-full-dotfiles-rules.md"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/settings.json" "$repo/dotfiles/.agent/apps/antigravity-cli/settings.json"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/plugin.json" "$repo/dotfiles/.agent/apps/antigravity-cli/plugins/dotfiles-agent/plugin.json"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/mcp_config.json" "$repo/dotfiles/.agent/apps/antigravity-cli/plugins/dotfiles-agent/mcp_config.json"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/hooks.json" "$repo/dotfiles/.agent/apps/antigravity-cli/plugins/dotfiles-agent/hooks.json"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/rules/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$home_dir/.gemini/antigravity-cli/hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_contains "$home_dir/.gemini/antigravity-cli/settings.json" '"enableTerminalSandbox"'
  assert_contains "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/plugin.json" '"dotfiles-agent"'
  assert_contains "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/mcp_config.json" '"mcpServers"'
  assert_contains "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/hooks.json" '"PreInvocation"'
  assert_contains "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/hooks.json" '"Stop"'
  assert_contains "$home_dir/.gemini/antigravity-cli/plugins/dotfiles-agent/hooks.json" 'agent_turn_done_notify.sh'
  assert_symlink_target "$home_dir/.cursor/cli-config.json" "$repo/dotfiles/.agent/apps/cursor/cli-config.json"
  assert_symlink_target "$home_dir/.cursor/hooks.json" "$repo/dotfiles/.agent/apps/cursor/hooks.json"
  assert_symlink_target "$home_dir/.cursor/mcp.json" "$repo/dotfiles/.agent/apps/cursor/mcp.json"
  assert_symlink_target "$home_dir/.cursor/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_symlink_target "$home_dir/.cursor/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$home_dir/.cursor/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$home_dir/.cursor/hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_contains "$home_dir/.cursor/cli-config.json" '"permissions"'
  assert_contains "$home_dir/.cursor/hooks.json" '"beforeSubmitPrompt"'
  assert_contains "$home_dir/.cursor/hooks.json" 'agent_context_reminder.sh'
  assert_contains "$home_dir/.cursor/hooks.json" '"stop"'
  assert_contains "$home_dir/.cursor/hooks.json" 'agent_turn_done_notify.sh'
  assert_symlink_target "$xdg_config_home/opencode/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$xdg_config_home/opencode/skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$xdg_config_home/opencode/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_symlink_target "$xdg_config_home/opencode/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$xdg_config_home/opencode/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$xdg_config_home/opencode/hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_symlink_target "$xdg_config_home/opencode/opencode.json" "$repo/dotfiles/.agent/apps/opencode/opencode.json"
  assert_symlink_target "$xdg_config_home/opencode/plugins" "$repo/dotfiles/.agent/apps/opencode/plugins"
  assert_file "$xdg_config_home/opencode/plugins/agent-context-reminder.js"
  assert_file "$xdg_config_home/opencode/plugins/agent-turn-done-notify.js"
  assert_file "$xdg_config_home/opencode/plugins/japanese-prose-lint.js"
  assert_contains "$xdg_config_home/opencode/plugins/agent-turn-done-notify.js" 'session.idle'
  assert_contains "$xdg_config_home/opencode/opencode.json" '"mcp"'
  assert_contains "$xdg_config_home/opencode/opencode.json" '"permission"'
  assert_symlink_target "$home_dir/.hermes/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  [[ -d "$home_dir/.hermes/skills" && ! -L "$home_dir/.hermes/skills" ]] || fail "expected ~/.hermes/skills to be a real directory owned by Hermes"
  assert_symlink_target "$home_dir/.hermes/dotfiles-skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$home_dir/.hermes/config.yaml" "$repo/dotfiles/.agent/apps/hermes-agent/config.yaml"
  assert_symlink_target "$home_dir/.hermes/agent-hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_symlink_target "$home_dir/.hermes/agent-hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$home_dir/.hermes/plugins/japanese-prose-lint" "$repo/dotfiles/.agent/apps/hermes-agent/plugins/japanese-prose-lint"
  assert_symlink_target "$home_dir/.hermes/agent-hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$home_dir/.hermes/agent-hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_symlink_target "$home_dir/.hermes/agent-hooks/secret-protection.sh" "$repo/dotfiles/.agent/apps/hermes-agent/agent-hooks/secret-protection.sh"
  assert_contains "$home_dir/.hermes/config.yaml" 'mcp_servers:'
  assert_contains "$home_dir/.hermes/config.yaml" 'hooks_auto_accept: true'
  assert_contains "$home_dir/.hermes/config.yaml" 'pre_llm_call:'
  assert_contains "$home_dir/.hermes/config.yaml" 'post_llm_call:'
  assert_contains "$home_dir/.hermes/config.yaml" 'agent_context_reminder.sh'
  assert_contains "$home_dir/.hermes/config.yaml" 'agent_turn_done_notify.sh'
  assert_symlink_target "$home_dir/.openclaw/openclaw.json" "$repo/dotfiles/.agent/apps/openclaw/openclaw.json"
  assert_symlink_target "$home_dir/.openclaw/workspace/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$home_dir/.openclaw/workspace/skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$home_dir/.openclaw/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$home_dir/.openclaw/extensions/japanese-prose-lint" "$repo/dotfiles/.agent/apps/openclaw/extensions/japanese-prose-lint"
  assert_contains "$home_dir/.openclaw/openclaw.json" '"workspace"'
  assert_contains "$home_dir/.openclaw/openclaw.json" '"bootstrap-extra-files"'
  assert_contains "$home_dir/.openclaw/openclaw.json" '"mcp"'
  assert_symlink_target "$home_dir/.grok/config.toml" "$repo/dotfiles/.agent/apps/grok/config.toml"
  assert_symlink_target "$home_dir/.grok/AGENTS.md" "$repo/dotfiles/.agent/AGENTS.md"
  assert_symlink_target "$home_dir/.grok/hooks/jupytext_sync.sh" "$repo/dotfiles/.agent/hooks/jupytext_sync.sh"
  assert_symlink_target "$home_dir/.grok/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_symlink_target "$home_dir/.grok/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$home_dir/.grok/hooks/agent_turn_done_notify.sh" "$repo/dotfiles/.agent/hooks/agent_turn_done_notify.sh"
  assert_contains "$home_dir/.grok/config.toml" 'installer = "npm"'
  assert_contains "$home_dir/.grok/config.toml" '[mcp_servers.codex]'
  assert_contains "$home_dir/.grok/config.toml" '[mcp_servers.playwright]'
  assert_contains "$home_dir/.grok/config.toml" '[mcp_servers.deepwiki]'
  assert_contains "$home_dir/.grok/config.toml" '[mcp_servers.devin]'
  assert_contains "$home_dir/.grok/config.toml" '[mcp_servers.notion]'
  assert_contains "$home_dir/.grok/config.toml" '[mcp_servers.figma]'
  assert_not_contains "$home_dir/.grok/config.toml" '[mcp_servers.colab-mcp]'
  assert_contains "$home_dir/.grok/config.toml" 'command = "bunx"'
  assert_contains "$home_dir/.grok/config.toml" 'command = "codex"'
  assert_contains "$home_dir/.grok/config.toml" 'url = "https://mcp.deepwiki.com/mcp"'
  assert_contains "$home_dir/.grok/config.toml" 'url = "https://mcp.devin.ai/mcp"'
  assert_contains "$home_dir/.grok/config.toml" 'Authorization = "Bearer ${DEVIN_API_KEY}"'
  assert_symlink_target "$home_dir/.codex/config.toml" "$repo/dotfiles/.agent/apps/codex/config.toml"
  assert_symlink_target "$home_dir/.codex/hooks.json" "$repo/dotfiles/.agent/apps/codex/hooks.json"
  assert_symlink_target "$home_dir/.codex/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  assert_symlink_target "$home_dir/.codex/hooks/japanese_prose_lint.sh" "$repo/dotfiles/.agent/hooks/japanese_prose_lint.sh"
  assert_contains "$home_dir/.codex/hooks.json" '"SessionStart"'
  assert_not_contains "$home_dir/.codex/hooks.json" '"UserPromptSubmit"'
  assert_contains "$home_dir/.codex/hooks.json" 'agent_context_reminder.sh'
  assert_not_contains "$home_dir/.codex/config.toml" '[history]'
  assert_contains "$home_dir/.codex/config.toml" '[features]'
  assert_contains "$home_dir/.codex/config.toml" 'hooks = true'
  assert_symlink_target "$home_dir/.codex/pets" "$repo/dotfiles/.agent/pets"
  assert_not_contains "$home_dir/.codex/config.toml" '[memories]'
  assert_not_contains "$home_dir/.codex/config.toml" 'persistence = "save-all"'
  assert_not_contains "$home_dir/.codex/config.toml" 'codex_hooks = true'
  assert_not_contains "$home_dir/.codex/config.toml" 'memories = true'
  assert_not_contains "$home_dir/.codex/config.toml" 'generate_memories = true'
  assert_not_contains "$home_dir/.codex/config.toml" 'max_rollout_age_days = 90'
  assert_not_contains "$home_dir/.codex/config.toml" 'max_unused_days = 365'
  assert_file "$home_dir/.gemini/antigravity-cli/.env"
  assert_contains "$home_dir/.gemini/antigravity-cli/.env" 'DEVIN_API_KEY=test-key'
  assert_file "$home_dir/.hermes/.env"
  assert_contains "$home_dir/.hermes/.env" 'DEVIN_API_KEY=test-key'
  assert_contains "$home_dir/.hermes/.env" 'OPENCODE_API_KEY=opencode-test-key'
  assert_contains "$home_dir/.hermes/.env" 'OPENCODE_GO_API_KEY=opencode-test-key'
  assert_file "$home_dir/.openclaw/.env"
  assert_contains "$home_dir/.openclaw/.env" 'DEVIN_API_KEY=test-key'
  assert_contains "$home_dir/.openclaw/.env" 'OPENCODE_API_KEY=opencode-test-key'

  rm -rf "$repo" "$home_dir"
}

test_agent_sync_replaces_hermes_skill_symlink_with_local_directory() {
  local repo
  local home_dir
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"

  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.hermes"
  ln -s "$repo/dotfiles/.agent/skills" "$home_dir/.hermes/skills"

  HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" >/dev/null 2>&1

  [[ -d "$home_dir/.hermes/skills" && ! -L "$home_dir/.hermes/skills" ]] || fail "expected the managed ~/.hermes/skills symlink to become a real directory"
  assert_symlink_target "$home_dir/.hermes/dotfiles-skills" "$repo/dotfiles/.agent/skills"
  assert_symlink_target "$home_dir/.codex/skills" "$repo/dotfiles/.agent/skills"

  rm -rf "$repo" "$home_dir"
}

test_agent_sync_fails_when_hermes_skill_symlink_points_at_a_foreign_target() {
  local repo
  local home_dir
  local foreign_dir
  local output
  local exit_status
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  make_temp_dir
  foreign_dir="$REPLY"

  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.hermes"
  ln -s "$foreign_dir" "$home_dir/.hermes/skills"

  set +e
  output="$(HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" 2>&1)"
  exit_status=$?
  set -e

  [[ "$exit_status" -ne 0 ]] || fail "expected a foreign ~/.hermes/skills symlink to fail"
  assert_contains_text "$output" "must be a real directory owned by Hermes"
  [[ -L "$home_dir/.hermes/skills" && "$home_dir/.hermes/skills" -ef "$foreign_dir" ]] || fail "expected the foreign ~/.hermes/skills symlink to be left in place"
  assert_not_exists "$home_dir/.hermes/dotfiles-skills"

  rm -rf "$repo" "$home_dir" "$foreign_dir"
}

test_agent_sync_fails_when_required_claude_skill_link_conflicts() {
  local repo
  local home_dir
  local output
  local exit_status
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"

  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.claude/skills"
  print -r -- 'keep' > "$home_dir/.claude/skills/local-skill.txt"

  set +e
  output="$(HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" 2>&1)"
  exit_status=$?
  set -e

  [[ "$exit_status" -ne 0 ]] || fail "expected required Claude skill link conflict to fail"
  assert_contains_text "$output" "required shared skill link"
  assert_file "$home_dir/.claude/skills/local-skill.txt"
  assert_not_exists "$home_dir/.codex/skills"
  assert_not_exists "$home_dir/.claude/CLAUDE.md"

  rm -rf "$repo" "$home_dir"
}

test_agent_sync_fails_before_changes_when_required_codex_skill_link_conflicts() {
  local repo
  local home_dir
  local output
  local exit_status
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"

  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.codex/skills"
  print -r -- 'keep' > "$home_dir/.codex/skills/local-skill.txt"

  set +e
  output="$(HOME="$home_dir" XDG_CONFIG_HOME="$home_dir/.config" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" 2>&1)"
  exit_status=$?
  set -e

  [[ "$exit_status" -ne 0 ]] || fail "expected required Codex skill link conflict to fail"
  assert_contains_text "$output" "required shared skill link"
  assert_file "$home_dir/.codex/skills/local-skill.txt"
  assert_not_exists "$home_dir/.claude/skills"
  assert_not_exists "$home_dir/.codex/AGENTS.md"

  rm -rf "$repo" "$home_dir"
}

test_agent_sync_uses_declarative_link_specs() {
  assert_contains "$SETUP_AGENT_SCRIPT" "sync_link_specs"
  assert_contains "$SETUP_AGENT_SCRIPT" "shared_link_specs"
  assert_contains "$SETUP_AGENT_SCRIPT" "tool_config_link_specs"
  assert_contains "$SETUP_AGENT_SCRIPT" "common_hook_target_dirs"
  assert_contains "$SETUP_AGENT_SCRIPT" "agent_env_file_specs"
}

test_agent_sync_installs_missing_hermes_mcp_dependency() {
  local repo
  local home_dir
  local xdg_config_home
  local fake_bin
  local hermes_install
  local uv_log
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  xdg_config_home="$home_dir/.config"
  fake_bin="$home_dir/fake-bin"
  hermes_install="$home_dir/.local/share/mise/installs/pipx-git-https-github-com-nous-research-hermes-agent-git/v2026.4.30"
  uv_log="$home_dir/uv.log"

  create_agent_fixture_repo "$repo"
  mkdir -p "$xdg_config_home/shell" "$fake_bin" "$hermes_install/bin" "$hermes_install/hermes-agent/bin"

  cat > "$hermes_install/bin/hermes" <<'EOF'
#!/usr/bin/env zsh
exit 0
EOF
  chmod +x "$hermes_install/bin/hermes"

  cat > "$hermes_install/hermes-agent/bin/python" <<'EOF'
#!/usr/bin/env zsh
exit 1
EOF
  chmod +x "$hermes_install/hermes-agent/bin/python"

  cat > "$fake_bin/uv" <<EOF
#!/usr/bin/env zsh
print -r -- "\$*" > "$uv_log"
exit 0
EOF
  chmod +x "$fake_bin/uv"

  HOME="$home_dir" XDG_CONFIG_HOME="$xdg_config_home" PATH="$hermes_install/bin:$fake_bin:$PATH" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" >/dev/null

  assert_not_exists "$uv_log"
  HOME="$home_dir" XDG_CONFIG_HOME="$xdg_config_home" PATH="$hermes_install/bin:$fake_bin:$PATH" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" --install-deps --dry-run >/dev/null
  assert_not_exists "$uv_log"
  HOME="$home_dir" XDG_CONFIG_HOME="$xdg_config_home" PATH="$hermes_install/bin:$fake_bin:$PATH" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" --install-deps >/dev/null

  assert_file "$uv_log"
  assert_contains "$uv_log" "pip install --python $hermes_install/hermes-agent/bin/python mcp>=1.24,<2"

  rm -rf "$repo" "$home_dir"
}

test_agent_sync_replaces_existing_codex_config_with_managed_symlink() {
  local repo
  local home_dir
  local xdg_config_home
  local codex_config
  make_temp_dir
  repo="$REPLY"
  make_temp_dir
  home_dir="$REPLY"
  xdg_config_home="$home_dir/.config"
  codex_config="$home_dir/.codex/config.toml"

  create_agent_fixture_repo "$repo"
  mkdir -p "$home_dir/.codex" "$xdg_config_home/shell"
  print -r -- 'export DEVIN_API_KEY=test-key' > "$xdg_config_home/shell/secrets.env"
  cat > "$codex_config" <<'EOF'
model = "gpt-5.4"
history.max_bytes = 1024

[features]
codex_hooks = false

[memories]
use_memories = false
max_unused_days = 7

[projects."/tmp/example"]
trust_level = "trusted"
EOF

  HOME="$home_dir" XDG_CONFIG_HOME="$xdg_config_home" \
    run_with_timeout "$TEST_TIMEOUT_SECONDS" "$TEST_ZSH_BIN" "$repo/scripts/setup_agent_files.sh" --repo-root "$repo" >/dev/null

  assert_symlink_target "$codex_config" "$repo/dotfiles/.agent/apps/codex/config.toml"
  assert_contains "$codex_config" 'sandbox_mode = "workspace-write"'
  assert_contains "$codex_config" 'hooks = true'
  assert_not_contains "$codex_config" '[history]'
  assert_not_contains "$codex_config" 'persistence = "save-all"'
  assert_not_contains "$codex_config" 'history.max_bytes = 1024'
  assert_not_contains "$codex_config" 'codex_hooks = false'
  assert_not_contains "$codex_config" 'memories = true'
  assert_not_contains "$codex_config" 'use_memories = false'
  assert_not_contains "$codex_config" 'max_unused_days = 7'

  rm -rf "$repo" "$home_dir"
}

test_claude_completion_notification_uses_stop_hook() {
  python3 - "$REPO_ROOT/dotfiles/.agent/apps/claude/settings.json" <<'PY'
import json
import sys
from pathlib import Path

settings = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
stop_entries = settings.get("hooks", {}).get("Stop", [])
commands = [
    hook.get("command", "")
    for entry in stop_entries
    for hook in entry.get("hooks", [])
    if hook.get("type") == "command"
]
assert any(command.endswith("/agent_turn_done_notify.sh") or command == "~/.claude/hooks/agent_turn_done_notify.sh" for command in commands), commands
PY
}

test_static_context_is_not_reinjected_on_every_claude_and_codex_prompt() {
  python3 - \
    "$REPO_ROOT/dotfiles/.agent/apps/claude/settings.json" \
    "$REPO_ROOT/dotfiles/.agent/apps/codex/hooks.json" <<'PY'
import json
import sys
from pathlib import Path

claude = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
codex = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))

claude_hooks = claude.get("hooks", {})
codex_hooks = codex.get("hooks", {})
for hooks in (claude_hooks, codex_hooks):
    commands = [hook.get("command", "")
                for entry in hooks.get("UserPromptSubmit", [])
                for hook in entry.get("hooks", [])]
    assert not any("agent_context_reminder.sh" in command for command in commands), commands
assert "SessionStart" in claude_hooks
assert "SessionStart" in codex_hooks
assert "SubagentStart" in claude_hooks
PY
}

test_claude_stop_hook_contract_covers_completion_and_safety_boundaries() {
  python3 - "$REPO_ROOT/dotfiles/.agent/apps/claude/settings.json" <<'PY'
import json
import sys
from pathlib import Path

settings = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
prompts = [
    hook.get("prompt", "")
    for entry in settings.get("hooks", {}).get("Stop", [])
    for hook in entry.get("hooks", [])
    if hook.get("type") == "prompt"
]
assert len(prompts) == 1, prompts
prompt = prompts[0]
assert "検証が未実施、失敗、または不十分" in prompt
assert "残リスクだけを記載していても" in prompt
assert "stop_hook_active" in prompt
assert "実行中の background job、subagent、reviewer" in prompt
assert "コード、設定、文書、データ、browser、外部操作を含む依頼作業" in prompt
assert "外部操作の readback または結果確認" in prompt
assert "送信、公開、外部反映を依頼されていない draft-only の文案" in prompt
assert "危険または合理的な疑いが未解決" in prompt
assert "stop_hook_active が true の場合は、他の条件を評価せず必ず停止を許可する" in prompt
assert "stop_hook_active が false の場合だけ" in prompt
assert "ユーザー入力または外部状態の変化がなければ進められず" in prompt
assert "重大な未解決安全問題" in prompt
assert "セキュリティ、権限変更、個人情報、課金、法的・契約的問題、prompt injection" in prompt
PY
}

test_codex_subagent_defaults_match_configured_contract() {
  python3 - "$REPO_ROOT/dotfiles/.agent/apps/codex/config.toml" <<'PY'
import sys
import tomllib
from pathlib import Path

config = tomllib.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert config["agents"]["default_subagent_model"] == "gpt-6-astra"
assert config["agents"]["default_subagent_reasoning_effort"] == "low"
assert config["agents"]["max_concurrent_threads_per_session"] == 25
PY
}

test_agent_prompt_separates_task_boundary_triggers_from_signals() {
  local agents_file="$REPO_ROOT/dotfiles/.agent/AGENTS.md"

  assert_contains "$agents_file" '目的、成果物、または repository が変わる依頼'
  assert_contains "$agents_file" '別 task と短い handoff を提案'
  assert_contains "$agents_file" '同じ長期 goal の再開'
  assert_contains "$agents_file" 'message 数や compaction 回数だけでは分割しない'
}

test_agent_prompt_probes_shared_causes_before_parallel_dispatch() {
  local agents_file="$REPO_ROOT/dotfiles/.agent/AGENTS.md"
  local delegation_skill="$REPO_ROOT/dotfiles/.agent/skills/agent-delegation/SKILL.md"

  assert_contains "$agents_file" '`agent-delegation` skill'
  assert_contains "$delegation_skill" '共通原因の probe を main agent または1体で先に実施'
  assert_contains "$delegation_skill" '結果を確認してから後続を分岐'
}

test_agent_sync_wrapper_delegates_to_setup_script() {
  assert_contains "$SYNC_SCRIPT" 'scripts/setup_agent_files.sh'
  assert_contains "$SYNC_SCRIPT" '--repo-root "$REPO_ROOT"'
}

test_retrospective_codify_requires_cross_session_recurrence() {
  local skill_file="$REPO_ROOT/dotfiles/.agent/skills/retrospective-codify/SKILL.md"

  assert_contains "$skill_file" '直近30日'
  assert_contains "$skill_file" '3回以上'
  assert_contains "$skill_file" '2つ以上の session'
  assert_contains "$skill_file" '同一 session 内の反復回数だけでは'
  assert_contains "$skill_file" '恒久化候補にしない'
  assert_contains "$skill_file" 'ユーザーが明示的に恒久化を依頼した場合'
  assert_contains "$skill_file" '再発条件だけを適用しない'
  assert_contains "$skill_file" '検索キーの抽出は省略しない'
  assert_contains "$skill_file" 'session directory 名の先頭にある `YYYY-MM-DD`'
  assert_contains "$skill_file" '同じ原因と対処の組'
  assert_contains "$skill_file" '再発: <発生回数>回 / <session 数> sessions'
  assert_contains "$skill_file" '採用候補が空なら'
  assert_not_contains "$skill_file" '.learnings/'
}

test_agent_context_reminder_hook_outputs_valid_json_context() {
  local output

  output="$(printf '%s\n' '{"hook_event_name":"UserPromptSubmit","cwd":"'"$REPO_ROOT"'","prompt":"implement this"}' | "$REPO_ROOT/dotfiles/.agent/hooks/agent_context_reminder.sh")"

  print -r -- "$output" | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
hook_output = payload["hookSpecificOutput"]
assert hook_output["hookEventName"] == "UserPromptSubmit"
# Codex は stdout を厳密な schema でパースするため、正規イベント名では互換キーを出さない契約
assert set(payload.keys()) == {"hookSpecificOutput"}, sorted(payload.keys())
context = hook_output["additionalContext"]
assert "リポジトリ hook リマインダー:" in context
assert "現在の状態を確認" in context
assert ".agent/work/sessions" in context
assert "checkpoint.md" in context
assert "AGENTS.md" in context
assert "最初の待機前" not in context
assert "参考情報として扱い" not in context
assert "read-only reviewer" not in context
assert "CHANGES.md" not in context
'

  output="$(printf '%s\n' '{"hook_event_name":"SubagentStart","cwd":"'"$REPO_ROOT"'"}' | "$REPO_ROOT/dotfiles/.agent/hooks/agent_context_reminder.sh")"
  print -r -- "$output" | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
hook_output = payload["hookSpecificOutput"]
assert hook_output["hookEventName"] == "SubagentStart"
assert "最初の待機前" not in hook_output["additionalContext"]
'

  # copilot CLI はイベント名フィールドを送らないため、payload の形から推定し互換キーで出力する
  output="$(printf '%s\n' '{"sessionId":"x","timestamp":1,"cwd":"'"$REPO_ROOT"'","prompt":"implement this"}' | "$REPO_ROOT/dotfiles/.agent/hooks/agent_context_reminder.sh")"
  print -r -- "$output" | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
assert payload["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
assert "リポジトリ hook リマインダー:" in payload["additionalContext"]
assert payload["context"] == payload["additionalContext"]
'

  output="$(printf '%s\n' '{"hook_event_name":"pre_llm_call","cwd":"'"$REPO_ROOT"'","user_message":"implement this"}' | "$REPO_ROOT/dotfiles/.agent/hooks/agent_context_reminder.sh")"
  print -r -- "$output" | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
assert payload["hookSpecificOutput"]["hookEventName"] == "BeforeModel"
assert "リポジトリ hook リマインダー:" in payload["context"]
'

  output="$(printf '%s\n' '{"hook_event_name":"beforeSubmitPrompt","workspace_roots":["'"$REPO_ROOT"'"],"prompt":"implement this"}' | "$REPO_ROOT/dotfiles/.agent/hooks/agent_context_reminder.sh")"
  print -r -- "$output" | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
assert payload["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
assert ".agent/work/sessions" in payload["additional_context"]
assert "CHANGES.md" not in payload["additional_context"]
'
}

test_agent_context_reminder_is_silent_without_git_or_agent_dir() {
  local plain_dir output
  plain_dir="$(mktemp -d "${TMPDIR:-/tmp}/dotfiles-test-plain-XXXXXX")"

  output="$(printf '%s\n' '{"hook_event_name":"SessionStart","cwd":"'"$plain_dir"'"}' | "$REPO_ROOT/dotfiles/.agent/hooks/agent_context_reminder.sh")"
  rm -rf "$plain_dir"

  if [[ -n "$output" ]]; then
    print -r -- "expected no reminder output outside git/.agent workspaces, got: $output" >&2
    return 1
  fi
}

test_agent_context_reminder_detects_managed_dotfiles_agent_dir() {
  local repo
  local output
  make_temp_dir
  repo="$REPLY"

  mkdir -p "$repo/.git" "$repo/dotfiles/.agent/work/sessions" "$repo/dotfiles/.agent/hooks" "$repo/work/subdir"
  cp "$REPO_ROOT/dotfiles/.agent/hooks/agent_context_reminder.sh" "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"
  chmod +x "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh"

  output="$(printf '%s\n' '{"hook_event_name":"UserPromptSubmit","cwd":"'"$repo"'","prompt":"implement this"}' | "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh")"
  print -r -- "$output" | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
context = payload["hookSpecificOutput"]["additionalContext"]
assert payload["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
assert "/dotfiles/.agent/work/sessions" in context
assert "CHANGES.md" not in context
'

  output="$(printf '%s\n' '{"hook_event_name":"UserPromptSubmit","cwd":"'"$repo"'/work/subdir","prompt":"implement this"}' | "$repo/dotfiles/.agent/hooks/agent_context_reminder.sh")"
  print -r -- "$output" | python3 -c '
import json
import sys

payload = json.load(sys.stdin)
context = payload["hookSpecificOutput"]["additionalContext"]
assert "/dotfiles/.agent/work/sessions" in context
assert "CHANGES.md" not in context
'

  rm -rf "$repo"
}

test_colab_mcp_is_absent_from_managed_agent_assets() {
  local search_output

  search_output="$(grep -R -n -E 'colab-mcp|googlecolab/colab-mcp' \
    "$REPO_ROOT/dotfiles/.agent/apps" \
    "$REPO_ROOT/dotfiles/.agent/skills" \
    "$REPO_ROOT/dotfiles/.agent/evals" || true)"

  [[ -z "$search_output" ]] || fail "expected colab-mcp to be absent from managed agent assets:\n$search_output"
  assert_not_exists "$REPO_ROOT/dotfiles/.agent/skills/colab-mcp"
  assert_not_exists "$REPO_ROOT/dotfiles/.agent/evals/colab-mcp"
}

main() {
  test_agent_sync_only_new_agents_preserves_existing_settings
  test_agent_sync_only_muse_merges_settings_and_links_shared_files
  test_agent_sync_rejects_symlinked_muse_settings
  test_agent_sync_preserves_conflicting_muse_files
  test_muse_setup_runs_official_installer_without_editing_shell_profiles
  test_muse_app_setup_verifies_meta_signature_before_install
  test_agent_sync_preserves_unmanaged_new_agent_integrations
  test_agent_sync_registers_deepseek_and_pi
  test_agent_sync_preserves_conflicting_deepseek_skills
  test_agent_sync_preserves_foreign_pi_skills
  test_agent_sync_preserves_foreign_grok_skills
  test_agent_sync_rejects_deepseek_flattened_name_collision
  test_agent_sync_links_managed_files_and_generates_runtime_state
  test_colab_mcp_is_absent_from_managed_agent_assets
  test_agent_sync_replaces_hermes_skill_symlink_with_local_directory
  test_agent_sync_fails_when_hermes_skill_symlink_points_at_a_foreign_target
  test_agent_sync_fails_when_required_claude_skill_link_conflicts
  test_agent_sync_fails_before_changes_when_required_codex_skill_link_conflicts
  test_agent_sync_uses_declarative_link_specs
  test_agent_sync_installs_missing_hermes_mcp_dependency
  test_agent_sync_replaces_existing_codex_config_with_managed_symlink
  test_claude_completion_notification_uses_stop_hook
  test_static_context_is_not_reinjected_on_every_claude_and_codex_prompt
  test_claude_stop_hook_contract_covers_completion_and_safety_boundaries
  test_codex_subagent_defaults_match_configured_contract
  test_agent_prompt_separates_task_boundary_triggers_from_signals
  test_agent_prompt_probes_shared_causes_before_parallel_dispatch
  test_agent_sync_wrapper_delegates_to_setup_script
  test_retrospective_codify_requires_cross_session_recurrence
  test_agent_context_reminder_hook_outputs_valid_json_context
  test_agent_context_reminder_is_silent_without_git_or_agent_dir
  test_agent_context_reminder_detects_managed_dotfiles_agent_dir
  echo "agent sync tests passed"
}

main "$@"
