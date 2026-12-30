#!/usr/bin/env zsh
set -euo pipefail

fixture="$1"
script="$2"
shift 2

# A system zshenv can rewrite the environment even when zsh starts with -f.
export HOME="$fixture/home" PATH="$fixture/bin" TMPDIR="$fixture" TMPPREFIX="$fixture/zsh"
unset HOMEBREW_PREFIX NIX_PROFILE MISE_GLOBAL_CONFIG_FILE
case "$script" in
  cleanup_storage.sh) tools=(npm bun go docker sudo nix-collect-garbage tmutil) ;;
  cleanup_package_caches.sh) tools=(nix brew mise) ;;
  *) print -u2 -r -- "Unknown cleanup fixture: $script"; exit 1 ;;
esac
for tool in "${tools[@]}"; do
  stub="$fixture/bin/$tool"
  if [[ ! -f "$stub" || ! -x "$stub" || -L "$stub" || "$(whence "$tool")" != "$stub" ]]; then
    print -u2 -r -- "Missing or unsafe cleanup stub: $tool"
    exit 1
  fi
done

source "$fixture/scripts/$script" "$@"
