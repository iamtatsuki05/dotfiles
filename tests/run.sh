#!/usr/bin/zsh

set -euo pipefail

readonly SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
readonly REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
readonly TEST_ZSH_BIN="${DOTFILES_TEST_ZSH_BIN:-/bin/zsh}"
readonly TEST_BASH_BIN="${DOTFILES_TEST_BASH_BIN:-/bin/bash}"
readonly TEST_PYTHON_BIN="${DOTFILES_TEST_PYTHON:-python3}"
readonly TEST_NODE_BIN="${DOTFILES_TEST_NODE_BIN:-node}"

LIST_ONLY=0
SYNTAX_ONLY=0
SKIP_CHEZMOI=0

usage() {
  cat <<EOF
Usage:
  zsh tests/run.sh [options]

Options:
  --list          List checks without running them.
  --syntax-only   Check shell syntax with Bash and zsh.
  --skip-chezmoi  Skip chezmoi source/rendered-home/bootstrap integration checks.
  -h, --help      Show this help.
EOF
}

parse_args() {
  while (($#)); do
    case "$1" in
      --list)
        LIST_ONLY=1
        ;;
      --syntax-only)
        SYNTAX_ONLY=1
        ;;
      --skip-chezmoi)
        SKIP_CHEZMOI=1
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        echo "ERROR: unknown argument: $1" >&2
        usage >&2
        return 1
        ;;
    esac
    shift
  done
}

log_step() {
  echo "===> $*"
}

list_checks() {
  cat <<'EOF'
syntax
unit
source-state
chezmoi-render
nix-static
EOF
}

run_syntax_checks() {
  local file_path header interpreter diagnostic
  log_step "Running shell syntax checks"
  for file_path in "$REPO_ROOT/main.sh" "$REPO_ROOT"/{scripts,tests,dotfiles/.agent/hooks}/**/*.sh(.N); do
    IFS= read -r header < "$file_path" || [[ -n "$header" || ! -s "$file_path" ]]
    case "$header" in
      '#!'*bash) interpreter="$TEST_BASH_BIN" ;;
      '#!'*zsh)  interpreter="$TEST_ZSH_BIN" ;;
      '#!'*)
        echo "ERROR: unsupported shell in $file_path: $header" >&2
        return 1
        ;;
      *) interpreter="$TEST_ZSH_BIN" ;;
    esac
    # Bash 3.2 can print a syntax error for a malformed array and still exit 0.
    if ! diagnostic="$("$interpreter" -n "$file_path" 2>&1)" || [[ -n "$diagnostic" ]]; then
      printf 'ERROR: %s -n %s\n%s\n' "$interpreter" "$file_path" "$diagnostic" >&2
      return 1
    fi
  done
}

run_unit_tests() {
  log_step "Running unit tests"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_fixture_isolation.sh"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_feature_flags.sh"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_runtime.py"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_steermouse_setup.sh"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_repair_antigravity_cli.sh"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_doctor_homebrew_fallback.sh"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_pi_extensions_setup.sh"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_tokeneconomizer_setup.sh"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_hallmark_setup.sh"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_pstack_setup.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_macos_entrypoints.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_macos_update_features.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_update_dotfiles.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_cleanup_storage.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_macos_nix_features.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_agent_delegation_analysis.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_agent_html_preview_review.sh"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_agent_run_compact.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_gemini_notebook.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_gemini_task_docs.py"
  "$TEST_PYTHON_BIN" -B "$REPO_ROOT/tests/test_gemini_task_web.py"
  "$TEST_PYTHON_BIN" -B "$REPO_ROOT/tests/test_gemini_task_chrome.py"
  "$TEST_NODE_BIN" --test "$REPO_ROOT/tests/test_gemini_task_chrome.mjs"
  "$TEST_PYTHON_BIN" -B "$REPO_ROOT/tests/test_gemini_web_acp.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_rtk_setup.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_skill_hooks.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_html_plan.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_managed_skill_sync.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_synced_skill_deduplication.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_skill_distribution.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_consulting_skill_safety.py"
  "$TEST_NODE_BIN" --test "$REPO_ROOT/tests/test_consulting_cdp_safety.mjs"
  "$TEST_PYTHON_BIN" -B "$REPO_ROOT/tests/test_colab_control.py"
  "$TEST_PYTHON_BIN" -B "$REPO_ROOT/tests/test_kaggle_control.py"
  "$TEST_NODE_BIN" --experimental-strip-types --test "$REPO_ROOT/tests/test_pi_integration.mjs"
  "$TEST_NODE_BIN" --test "$REPO_ROOT/tests/test_deepseek_integration.mjs"
  "$TEST_NODE_BIN" --test "$REPO_ROOT/tests/test_spotlight_exclude.mjs"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_selective_setup.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_agent_sync.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_agent_support_matrix.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_agent_skill_upstreams.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_claude_account.sh"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_agent_accounts.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_agent_account_usage.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_codex_account_provider.py"
  "$TEST_PYTHON_BIN" "$REPO_ROOT/tests/test_agy_account_provider.py"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_chezmoi_migration.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_dotfiles_test_runner.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_hermes_agent_setup.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_japanese_prose_lint.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_nix_migration.sh"
}

run_source_state_tests() {
  log_step "Checking chezmoi source state"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_chezmoi_source_state.sh"
  if (( SKIP_CHEZMOI )); then
    "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_multi_shell_config.sh" --selector source --skip-chezmoi
  else
    "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_multi_shell_config.sh" --selector source
  fi
}

run_chezmoi_render_test() {
  if (( SKIP_CHEZMOI )); then
    echo "SKIP: chezmoi rendered-home checks disabled by --skip-chezmoi"
    echo "SKIP: multi-shell render/runtime checks disabled by --skip-chezmoi"
    echo "SKIP: shell bootstrap integration checks disabled by --skip-chezmoi"
    return 0
  fi

  log_step "Rendering chezmoi source state into a temporary home"
  "$TEST_BASH_BIN" "$REPO_ROOT/tests/test_setup_shell.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_chezmoi_rendered_home.sh"
  "$TEST_ZSH_BIN" "$REPO_ROOT/tests/test_multi_shell_config.sh" --selector render
}

run_nix_static_tests() {
  log_step "Checking Nix files"

  if command -v nix-instantiate >/dev/null 2>&1; then
    nix-instantiate --parse "$REPO_ROOT/flake.nix" >/dev/null
  else
    echo "SKIP: nix-instantiate is not installed"
  fi
}

main() {
  parse_args "$@"

  if (( LIST_ONLY )); then
    list_checks
    return 0
  fi

  run_syntax_checks
  if (( SYNTAX_ONLY )); then
    return 0
  fi

  run_unit_tests
  run_source_state_tests
  run_chezmoi_render_test
  run_nix_static_tests

  echo "dotfiles tests passed"
}

main "$@"
