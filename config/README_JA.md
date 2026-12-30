# 設定ファイル

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](../docs/README_JA.md) · [English](README.md)

Nix、chezmoi のテンプレート、セットアップ用スクリプトが参照する設定の原本です。ホームにあるファイルを変更する前に、[設定の管理境界](../docs/configuration-ownership_JA.md)で編集先を確認してください。

## 構成

| パス | 用途 |
| --- | --- |
| [`alacritty/`](alacritty/) | Alacritty の設定 |
| [`ghostty/`](ghostty/) | Ghostty の設定 |
| [`mise/`](mise/) | mise が管理するツール、タスク、更新コマンド |
| [`gemini-web-acp.toml`](gemini-web-acp.toml) | [Gemini Task](../docs/gemini-task_JA.md) のプロフィール、ポート、同時実行数 |
| [`mouse/`](mouse/) | [SteerMouse の設定とデバイス別の書き出し](mouse/README_JA.md) |
| [`nix/`](nix/) | Nix、nix-darwin、Home Manager、パッケージ一覧、移行結果 |
| [`nvim/`](nvim/) | Home Manager が使う Neovim 設定 |
| [`shell/`](shell/) | シェル起動時の設定と機密情報の記入例 |
| [`zellij/`](zellij/) | Zellij の設定 |

互換用に空または agent 名の directory が存在する場合があります。
削除前に、その directory を消費する script を確認してください。

## 更新ルール

- `home/` に render される file を変更する場合は、source と generated chezmoi state を揃えます。
- shell integration の値（`EDITOR`、XDG default、名前付き PATH 候補、alias、shell mise
  policy）は `home/.chezmoidata.toml` を編集します。Nix や別の shell template に同じ値を
  複製しません。
- Bash/Zsh 共通実装は `home/.chezmoitemplates/dotfiles-shell-common.sh` だけに置きます。
  `config/shell/` の shell file は小さな wrapper または example です。
- 実 secret は commit しません。追跡する template は `shell/secrets.env.example` を使います。
- Nix package / module の変更では通常 `nix/README_JA.md` の確認も必要です。
- mise tool 変更は `home/.chezmoitemplates/mise-config.toml` と同期させます。
- shell の管理境界、固定 managed path、Bash 専用 bootstrap は、[設定の管理境界](../docs/configuration-ownership_JA.md) にまとめています。

## よく使う確認コマンド

```bash
zsh tests/run.sh
zsh tests/test_chezmoi_source_state.sh
zsh tests/test_nix_migration.sh
```
