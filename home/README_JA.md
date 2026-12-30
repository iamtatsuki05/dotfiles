# chezmoi のホーム設定

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](../docs/README_JA.md) · [English](README.md)

[`.chezmoiroot`](../.chezmoiroot) が指すこのディレクトリから、chezmoi がホームに設定を展開します。日英の README はリポジトリ内の案内用です。[`.chezmoiignore`](.chezmoiignore) で展開対象から外し、ホームにある同名のファイルを保護します。

## 構成

| パス | 用途 |
| --- | --- |
| `dot_*` | `$HOME` にドットで始まる名前で展開するファイル |
| [`.chezmoitemplates/`](.chezmoitemplates/) | chezmoi と同期テストで使う共通テンプレート |
| [`private_dot_config/`](private_dot_config/) | `~/.config/` に展開するファイル |

## 更新ルール

- chezmoi で `$HOME` に直接適用する file はここを編集します。
- `config/` に対応 source がある場合は、generated source state と source 側を揃えます。
- shell integration の値は `home/.chezmoidata.toml` を唯一の source とし、
  `config/nix/home-manager/session.nix` で重複して定義しません。
- Bash/Zsh 共通実装は `home/.chezmoitemplates/dotfiles-shell-common.sh` だけに置きます。
  Fish と csh/tcsh は、それぞれの `private_dot_config/` template にある native adapter です。
- 実 secret は commit しません。secret 関連は template または example にします。
- live home に適用する前に `scripts/chezmoi_apply.sh --dry-run` を使います。
- shell 専用 host では `bash scripts/setup_shell.sh --dry-run` を使います。
  chezmoiの展開対象は6つです。既存の本文を保持してcsh/tcshの起動部分も登録します。
  `.tcshrc` は新規作成しません。
- `home/.chezmoidata.toml` の `[features] macos` でMac用のシェルPATH・aliasと
  ZshのHomebrew補完、追加OS設定、Macアプリの導入・更新を切り替えます。
  OFFにしても、以前のOS設定には復元しません。
- shell の管理境界、固定 managed path、custom XDG、起動ルールは、[設定の管理境界](../docs/configuration-ownership_JA.md) にまとめています。

## よく使う確認コマンド

```bash
zsh scripts/chezmoi_apply.sh --dry-run
zsh tests/test_chezmoi_source_state.sh
zsh tests/test_chezmoi_rendered_home.sh
```
