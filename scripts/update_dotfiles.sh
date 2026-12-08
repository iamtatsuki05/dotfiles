#!/usr/bin/zsh

set -euo pipefail

readonly SCRIPT_DIR="${0:A:h}"
readonly REPO_ROOT="${SCRIPT_DIR:h}"

usage() {
  cat <<EOF
Usage:
  zsh scripts/update_dotfiles.sh [update_managed_versions.sh options]

Brings this host up to date with changes made on other hosts:
  1. git pull --ff-only on the current branch
  2. applies chezmoi files, agent files, and git hooks (scripts/apply_updates.sh)
  3. installs and upgrades Nix, Homebrew fallback, mise, and Hermes packages
     (scripts/update_managed_versions.sh with the given options)

A locally modified flake.lock is backed up and restored to HEAD before the pull,
because step 3 regenerates it. With --only mise or --only hermes, flake.lock is
left as is and git refuses the pull if it conflicts.

Examples:
  zsh scripts/update_dotfiles.sh
  zsh scripts/update_dotfiles.sh --with-gui-apps
EOF
}

log() {
  echo "===> $*"
}

scope_regenerates_lockfile() {
  local arg
  local scope="all"

  while (($#)); do
    arg="$1"
    case "$arg" in
      --only)
        (($# > 1)) && scope="$2"
        ;;
      --only=*)
        scope="${arg#--only=}"
        ;;
    esac
    shift
  done

  [[ "$scope" != "mise" && "$scope" != "hermes" ]]
}

restore_modified_lockfile() {
  local backup_file

  git -C "$REPO_ROOT" diff --quiet HEAD -- flake.lock && return 0

  backup_file="$(mktemp "${TMPDIR:-/tmp}/dotfiles-flake.lock.XXXXXX")"
  cp "$REPO_ROOT/flake.lock" "$backup_file"
  git -C "$REPO_ROOT" checkout HEAD -- flake.lock
  log "Restored modified flake.lock to HEAD before pull (backup: $backup_file)"
}

pull_repository() {
  local before
  local after

  if ! git -C "$REPO_ROOT" rev-parse --abbrev-ref --symbolic-full-name '@{upstream}' >/dev/null 2>&1; then
    echo "ERROR: the current branch has no upstream; cannot pull $REPO_ROOT" >&2
    return 1
  fi

  before="$(git -C "$REPO_ROOT" rev-parse HEAD)"
  # The git hooks run apply_updates.sh in the background and hide failures; this
  # script runs it in the foreground right after, so skip the hooks here.
  git -C "$REPO_ROOT" -c core.hooksPath=/dev/null pull --ff-only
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

  log "Updating dotfiles repository: $REPO_ROOT"
  if scope_regenerates_lockfile "$@"; then
    restore_modified_lockfile
  fi
  pull_repository

  # Run the pulled versions of the helper scripts in fresh processes.
  zsh "$REPO_ROOT/scripts/apply_updates.sh"
  zsh "$REPO_ROOT/scripts/update_managed_versions.sh" "$@"
}

main "$@"
