# Configuration Sources

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](../docs/README.md) · [日本語](README_JA.md)

Nix, chezmoi templates, and setup scripts read their configuration here. Check [configuration ownership](../docs/configuration-ownership.md) before editing a file in your home directory.

## Layout

| Path | Purpose |
| --- | --- |
| [`alacritty/`](alacritty/) | Alacritty terminal config source. |
| [`ghostty/`](ghostty/) | Ghostty terminal config source. |
| [`mise/`](mise/) | Repo-managed mise tools, tasks, and update commands. |
| [`gemini-web-acp.toml`](gemini-web-acp.toml) | [Gemini Task](../docs/gemini-task.md) profiles, ports, and concurrency limits. |
| [`mouse/`](mouse/) | [SteerMouse live settings and per-device exports](mouse/README.md). |
| [`nix/`](nix/) | Nix, nix-darwin, Home Manager, package lists, and migration reports. |
| [`nvim/`](nvim/) | Neovim config source used by Home Manager. |
| [`shell/`](shell/) | Shell startup wrappers and the local secret example used by chezmoi. |
| [`zellij/`](zellij/) | Zellij config source. |

Some empty or agent-named directories may exist as compatibility placeholders.
Check the scripts that consume a directory before removing it.

## Update Rules

- If a file is rendered into `home/`, keep the source and generated chezmoi state aligned.
- Edit `home/.chezmoidata.toml` for shell integration values (`EDITOR`, XDG
  defaults, named PATH candidates, aliases, and shell mise policy). Do not
  duplicate those values in Nix or in a second shell template.
- The Bash/Zsh common implementation lives only in
  `home/.chezmoitemplates/dotfiles-shell-common.sh`; the shell files under
  `config/shell/` are small wrappers or examples.
- Do not commit real secrets. Use `shell/secrets.env.example` as the tracked template.
- Nix package and module changes usually require checks from `nix/README.md`.
- mise tool changes should stay aligned with `home/.chezmoitemplates/mise-config.toml`.
- Shell ownership, fixed managed paths, and the Bash-only bootstrap are
  documented in [Configuration ownership](../docs/configuration-ownership.md).

## Common Checks

```bash
zsh tests/run.sh
zsh tests/test_chezmoi_source_state.sh
zsh tests/test_nix_migration.sh
```
