#!/usr/bin/env zsh

set -euo pipefail

readonly SCRIPT_DIR="${0:A:h}"
readonly LIB_DIR="$SCRIPT_DIR/lib"
readonly DEFAULT_OLDER_THAN="14d"

source "$LIB_DIR/command.sh"

APPLY=0
WITH_SUDO=0
PRUNE_DOCKER=0
THIN_LOCAL_SNAPSHOTS=0
OLDER_THAN="$DEFAULT_OLDER_THAN"
FAILED_STEPS=()

usage() {
  cat <<EOF
Usage:
  zsh scripts/cleanup_storage.sh [options]

Reclaim space from package generations, caches, and logs.
Docker and Time Machine cleanup each require a separate opt-in plus --apply.

Options:
  --dry-run            Print targets, sizes, and commands without removing anything. This is the default.
  --apply              Run the default cleanup and any explicitly selected steps.
  --prune-docker       Also prune stopped containers, unused images, networks and build
                       cache on the entire Docker daemon. Volumes are kept.
  --thin-local-snapshots
                       Also remove local Time Machine restore points on macOS.
                       This can remove every local restore point.
  --with-sudo          Also delete old Nix generations of every profile, including system ones, with sudo.
  --older-than Nd      Keep Nix generations newer than Nd (user and, with --with-sudo, system). Default: $DEFAULT_OLDER_THAN.
  -h, --help           Show this help.

Steps:
  1. scripts/cleanup_package_caches.sh --include-mise (Nix user profile, Homebrew, mise)
  2. npm cache clean --force, bun pm cache rm, go clean -modcache
  3. With --prune-docker: docker system prune --all --force
  4. Hugging Face hub/xet/datasets caches (tokens are kept), legacy bun cache,
     gcloud logs, Chrome cache. Paths containing symlinks below HOME are skipped.
  5. With --with-sudo: sudo nix-collect-garbage --delete-older-than Nd
  6. With --thin-local-snapshots: tmutil thinlocalsnapshots / 999999999999 4
EOF
}

parse_args() {
  while (($#)); do
    case "$1" in
      --dry-run)
        APPLY=0
        ;;
      --apply)
        APPLY=1
        ;;
      --with-sudo)
        WITH_SUDO=1
        ;;
      --prune-docker)
        PRUNE_DOCKER=1
        ;;
      --thin-local-snapshots)
        THIN_LOCAL_SNAPSHOTS=1
        ;;
      --older-than)
        shift
        if ((! $#)); then
          echo "ERROR: --older-than requires a value such as 14d" >&2
          return 1
        fi
        OLDER_THAN="$1"
        ;;
      --older-than=*)
        OLDER_THAN="${1#--older-than=}"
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

  if [[ ! "$OLDER_THAN" =~ '^[0-9]+d$' ]]; then
    echo "ERROR: --older-than must look like 14d" >&2
    return 1
  fi
}

log() {
  echo "===> $*"
}

warn() {
  echo "===> $*" >&2
}

# A failed step must not stop the remaining independent cleanups; failures are
# collected and reported through the exit status at the end.
run_step() {
  local name="$1"
  shift

  if (( ! APPLY )); then
    dotfiles_print_command "$@"
    return 0
  fi

  if ! "$@"; then
    warn "FAILED: $name"
    FAILED_STEPS+=("$name")
  fi
}

run_tool_step() {
  local tool="$1"
  shift

  if ! command -v "$tool" >/dev/null 2>&1; then
    log "Skipping $tool cache because $tool is not installed"
    return 0
  fi

  log "$tool cache"
  run_step "$tool" "$tool" "$@"
}

clean_package_caches() {
  local -a args=(--include-mise --older-than "$OLDER_THAN")

  (( APPLY )) && args+=(--apply)
  log "Package manager caches"
  if ! zsh "$SCRIPT_DIR/cleanup_package_caches.sh" "${args[@]}"; then
    warn "FAILED: package caches"
    FAILED_STEPS+=("package caches")
  fi
}

clean_docker() {
  if (( ! PRUNE_DOCKER )); then
    log "Skipping Docker (use --prune-docker)"
    return 0
  fi
  if ! command -v docker >/dev/null 2>&1; then
    log "Skipping docker because docker is not installed"
    return 0
  fi
  if (( APPLY )) && ! docker info >/dev/null 2>&1; then
    log "Skipping docker because the docker daemon is not running"
    return 0
  fi

  log "Docker stopped containers, unused images, networks, and build cache on the entire daemon"
  run_step docker docker system prune --all --force
}

clean_directory() {
  local dir="${HOME%/}"
  local part

  for part in "${(@s:/:)1}"; do
    dir+="/$part"
    if [[ -L "$dir" ]]; then
      warn "Skipping $1 because $dir is a symlink (possibly shared storage)"
      return 0
    fi
    [[ -d "$dir" ]] || return 0
  done

  log "$(du -sh "$dir" 2>/dev/null | cut -f1) $dir"
  if (( ! APPLY )); then
    printf '  rm -rf %q/*\n' "$dir"
    return 0
  fi

  # Running apps (Chrome) can recreate files while they are removed; what is left
  # is small, so a partial removal is reported but not treated as a failure.
  if ! rm -rf "$dir"/*(DN); then
    warn "Partially removed $dir (files in use)"
  fi
}

clean_directories() {
  clean_directory .cache/huggingface/hub
  clean_directory .cache/huggingface/xet
  clean_directory .cache/huggingface/datasets
  clean_directory .bun/install/cache
  clean_directory .config/gcloud/logs
  clean_directory Library/Caches/Google/Chrome
}

clean_system_nix() {
  if (( ! WITH_SUDO )); then
    log "Skipping Nix system generations (use --with-sudo)"
    return 0
  fi
  if ! command -v nix-collect-garbage >/dev/null 2>&1; then
    log "Skipping Nix system generations because nix-collect-garbage is not installed"
    return 0
  fi

  log "Nix system generations older than $OLDER_THAN"
  run_step "nix system generations" sudo nix-collect-garbage --delete-older-than "$OLDER_THAN"
}

thin_local_snapshots() {
  if (( ! THIN_LOCAL_SNAPSHOTS )); then
    log "Skipping Time Machine local snapshots (use --thin-local-snapshots)"
    return 0
  fi
  if ! command -v tmutil >/dev/null 2>&1; then
    log "Skipping Time Machine local snapshots because tmutil is not installed"
    return 0
  fi

  log "Time Machine thinning can remove every local restore point"
  run_step "local snapshots" tmutil thinlocalsnapshots / 999999999999 4
}

main() {
  parse_args "$@"

  clean_package_caches
  run_tool_step npm cache clean --force
  run_tool_step bun pm cache rm
  run_tool_step go clean -modcache
  clean_docker
  clean_directories
  clean_system_nix
  thin_local_snapshots

  if (( ${#FAILED_STEPS[@]} )); then
    echo "Storage cleanup finished with failures: ${(j:, :)FAILED_STEPS}" >&2
    return 1
  fi

  if (( ! APPLY )); then
    echo "DRY-RUN: nothing was removed. Re-run with --apply."
    return 0
  fi

  echo "Storage cleanup complete"
  df -h "$HOME"
}

main "$@"
