# 共有の設定ファイル

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](../docs/README_JA.md) · [English](README.md)

エージェントの設定や tmux の原本など、リポジトリで共有するファイルを置いています。chezmoi が直接展開するファイルは [`home/`](../home/README_JA.md) にあります。

## 構成

| パス | 用途 |
| --- | --- |
| [`.agent/`](.agent/) | 共通の指示、アプリ設定、フック、スキル、評価、ペットのファイル |
| [`.tmux.conf`](.tmux.conf) | tmux 設定の原本 |

通常の home file は `home/` が chezmoi source state です。
chezmoi source tree の外で意図的に管理する file、または共有 AI agent runtime に属する file はこのディレクトリに置きます。

## 更新ルール

- `.agent/` の document と sync behavior は `dotfiles/.agent/README_JA.md` と揃えます。
- chezmoi で render するべき file は `home/` に置きます。
- local secret や generated cache はここに置きません。

## よく使う確認コマンド

```bash
zsh dotfiles/.agent/sync.sh
zsh tests/test_agent_sync.sh
git diff --check -- dotfiles
```
