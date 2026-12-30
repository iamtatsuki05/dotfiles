# Chezmoi Home Source

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](../docs/README.md) · [日本語](README_JA.md)

[`.chezmoiroot`](../.chezmoiroot) selects this directory as the source for home files. The two README files are documentation. [`.chezmoiignore`](.chezmoiignore) keeps them out of `$HOME` and leaves any existing copies there untouched.

## Layout

| Path | Purpose |
| --- | --- |
| `dot_*` | Files rendered to `$HOME` with leading dots. |
| [`.chezmoitemplates/`](.chezmoitemplates/) | Canonical shared templates consumed by chezmoi source files and sync checks. |
| [`private_dot_config/`](private_dot_config/) | Source files rendered under `~/.config/`. |

## Update Rules

- Edit this directory for files that chezmoi should apply directly to `$HOME`.
- Keep generated source state aligned with the corresponding files under `config/` when both exist.
- `home/.chezmoidata.toml` is the single source for shell integration values;
  `config/nix/home-manager/session.nix` reads it instead of repeating values.
- `home/.chezmoitemplates/dotfiles-shell-common.sh` is the sole Bash/Zsh
  common implementation. Fish and csh/tcsh remain native adapters in their
  respective `private_dot_config/` templates.
- Do not commit real secrets. Use templates or examples for secret-related files.
- Use `scripts/chezmoi_apply.sh --dry-run` before applying changes to the live home.
- For a shell-only host, use `bash scripts/setup_shell.sh --dry-run`; it has a
  fixed six-target chezmoi allowlist and also registers csh/tcsh startup blocks
  while preserving existing rc content. It does not create a new `.tcshrc`.
- `[features] macos` in `home/.chezmoidata.toml` controls macOS shell PATH,
  aliases, Zsh Homebrew completions, optional OS settings, and macOS app
  installation/updates. Turning it off does not restore earlier OS settings.
- Shell ownership, fixed managed paths, custom XDG behavior, and startup
  boundaries are documented in [Configuration ownership](../docs/configuration-ownership.md).

## Common Checks

```bash
zsh scripts/chezmoi_apply.sh --dry-run
zsh tests/test_chezmoi_source_state.sh
zsh tests/test_chezmoi_rendered_home.sh
```
