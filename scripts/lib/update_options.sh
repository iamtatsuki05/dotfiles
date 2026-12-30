#!/usr/bin/env zsh

dotfiles_parse_update_args() {
  SELECTED_SHELL="zsh"
  INSTALL_GUI_APPS=0
  UPDATE_SCOPE="all"
  NIX_INPUT="all"
  local profile_args=()

  while (($#)); do
    case "$1" in
      --shell)
        shift
        if ((! $#)); then
          echo "ERROR: --shell requires zsh or bash" >&2
          return 1
        fi
        SELECTED_SHELL="$1"
        ;;
      --shell=*)
        SELECTED_SHELL="${1#--shell=}"
        ;;
      --profile)
        profile_args+=("$1")
        shift
        if ((! $#)); then
          echo "ERROR: --profile requires full or cli" >&2
          return 1
        fi
        profile_args+=("$1")
        ;;
      --profile=*|--cli-only|--full)
        profile_args+=("$1")
        ;;
      --only)
        shift
        if ((! $#)); then
          echo "ERROR: --only requires all, lock, nix, mise, or hermes" >&2
          return 1
        fi
        UPDATE_SCOPE="$1"
        ;;
      --only=*)
        UPDATE_SCOPE="${1#--only=}"
        ;;
      --nix-input)
        shift
        if ((! $#)); then
          echo "ERROR: --nix-input requires all, nixpkgs, home-manager, or nix-darwin" >&2
          return 1
        fi
        NIX_INPUT="$1"
        ;;
      --nix-input=*)
        NIX_INPUT="${1#--nix-input=}"
        ;;
      --with-gui-apps)
        INSTALL_GUI_APPS=1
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

  case "$SELECTED_SHELL" in
    zsh|bash)
      ;;
    *)
      echo "ERROR: unsupported shell: $SELECTED_SHELL" >&2
      echo "Choose one of: zsh, bash" >&2
      return 1
      ;;
  esac

  if ! command -v "$SELECTED_SHELL" >/dev/null 2>&1; then
    echo "ERROR: shell not found in PATH: $SELECTED_SHELL" >&2
    return 1
  fi

  case "$UPDATE_SCOPE" in
    all|lock|nix|mise|hermes)
      ;;
    *)
      echo "ERROR: unsupported update scope: $UPDATE_SCOPE" >&2
      echo "Choose one of: all, lock, nix, mise, hermes" >&2
      return 1
      ;;
  esac

  case "$NIX_INPUT" in
    all|nixpkgs|home-manager|nix-darwin)
      ;;
    *)
      echo "ERROR: unsupported nix input: $NIX_INPUT" >&2
      echo "Choose one of: all, nixpkgs, home-manager, nix-darwin" >&2
      return 1
      ;;
  esac

  if [[ "$NIX_INPUT" != all && ( "$UPDATE_SCOPE" == mise || "$UPDATE_SCOPE" == hermes ) ]]; then
    echo "ERROR: --nix-input cannot be used with --only $UPDATE_SCOPE" >&2
    return 1
  fi

  dotfiles_parse_profile_args "scripts/update_managed_versions.sh" "${profile_args[@]}"
}
