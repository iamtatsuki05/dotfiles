#!/usr/bin/zsh

set -euo pipefail

readonly SCRIPT_DIR="${0:A:h}"
readonly REPO_ROOT="${SCRIPT_DIR:h}"

source "$SCRIPT_DIR/lib/setup_profile.sh"
source "$SCRIPT_DIR/lib/update_options.sh"
LOCKFILE_BACKUP=""

usage() {
  cat <<EOF
Usage:
  zsh scripts/update_dotfiles.sh [update_managed_versions.sh options]

Brings this host up to date with changes made on other hosts:
  1. git pull --ff-only on the current branch
  2. applies chezmoi files, agent files, and git hooks (scripts/apply_updates.sh)
  3. installs and upgrades Nix, Homebrew fallback, mise, and Hermes packages
     (scripts/update_managed_versions.sh with the given options)

Steps that regenerate flake.lock stop for staged changes or a non-regular file.
Unstaged edits are backed up before the pull and restored if the pull fails.
With --only mise or --only hermes, Git handles any conflicts with local edits.

Examples:
  zsh scripts/update_dotfiles.sh
  zsh scripts/update_dotfiles.sh --with-gui-apps
EOF
}

log() {
  echo "===> $*"
}

restore_modified_lockfile() {
  if ! git -C "$REPO_ROOT" diff --cached --quiet -- flake.lock; then
    echo "ERROR: flake.lock has staged changes; commit or unstage them before updating" >&2
    return 1
  fi
  if [[ -L "$REPO_ROOT/flake.lock" || ! -f "$REPO_ROOT/flake.lock" ]]; then
    echo "ERROR: flake.lock must be a regular file before updating" >&2
    return 1
  fi
  git -C "$REPO_ROOT" diff --quiet -- flake.lock && return 0

  LOCKFILE_BACKUP="$(mktemp "${TMPDIR:-/tmp}/dotfiles-flake.lock.XXXXXX")"
  cp "$REPO_ROOT/flake.lock" "$LOCKFILE_BACKUP"
  git -C "$REPO_ROOT" checkout HEAD -- flake.lock
  log "Restored modified flake.lock to HEAD before pull (backup: $LOCKFILE_BACKUP)"
}

pull_repository() {
  local before
  local after
  local pull_status=0

  before="$(git -C "$REPO_ROOT" rev-parse HEAD)"
  # The git hooks run apply_updates.sh in the background and hide failures; this
  # script runs it in the foreground right after, so skip the hooks here.
  git -C "$REPO_ROOT" -c core.hooksPath=/dev/null pull --ff-only || pull_status=$?
  if (( pull_status != 0 )); then
    if [[ -n "$LOCKFILE_BACKUP" ]]; then
      if git -C "$REPO_ROOT" diff --quiet "$before" -- flake.lock; then
        cp "$LOCKFILE_BACKUP" "$REPO_ROOT/flake.lock"
        log "Restored local flake.lock after the failed pull"
      else
        echo "ERROR: flake.lock changed during pull; local edits remain in $LOCKFILE_BACKUP" >&2
      fi
    fi
    return "$pull_status"
  fi
  after="$(git -C "$REPO_ROOT" rev-parse HEAD)"

  if [[ "$before" == "$after" ]]; then
    log "Repository already up to date ($after)"
  else
    log "Pulled ${before[1,12]}..${after[1,12]}"
  fi
}

main() {
  local arg

  for arg in "$@"; do
    case "$arg" in
      -h|--help)
        usage
        return 0
        ;;
    esac
  done

  dotfiles_parse_update_args "$@"
  if ! git -C "$REPO_ROOT" rev-parse --abbrev-ref --symbolic-full-name '@{upstream}' >/dev/null 2>&1; then
    echo "ERROR: the current branch has no upstream; cannot pull $REPO_ROOT" >&2
    return 1
  fi

  log "Updating dotfiles repository: $REPO_ROOT"
  if [[ "$UPDATE_SCOPE" != mise && "$UPDATE_SCOPE" != hermes ]]; then
    restore_modified_lockfile
  fi
  pull_repository

  # Run the pulled versions of the helper scripts in fresh processes.
  zsh "$REPO_ROOT/scripts/apply_updates.sh"
  zsh "$REPO_ROOT/scripts/update_managed_versions.sh" "$@"
}

main "$@"
