# Managed Dotfiles

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](../docs/README.md) · [日本語](README_JA.md)

This directory holds shared assets, including agent settings and the tmux configuration. See [`home/`](../home/README.md) for files deployed directly by chezmoi.

## Layout

| Path | Purpose |
| --- | --- |
| [`.agent/`](.agent/) | Shared AI agent prompts, app configs, hooks, skills, evals, and pet assets. |
| [`.tmux.conf`](.tmux.conf) | tmux configuration source. |

`home/` is the chezmoi source state for most home files.
Use this directory when a file is intentionally managed outside the chezmoi source tree or belongs to the shared AI agent runtime.

## Update Rules

- Keep `.agent/` documentation and sync behavior aligned with `dotfiles/.agent/README.md`.
- If a file should be rendered by chezmoi, put it under `home/` instead.
- Do not put local secrets or generated caches here.

## Common Checks

```bash
zsh dotfiles/.agent/sync.sh
zsh tests/test_agent_sync.sh
git diff --check -- dotfiles
```
