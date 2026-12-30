# Nix の設定

[<img src="../../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../../README_JA.md) / [文書一覧](../../docs/README_JA.md) · [English](README.md)

Nix のパッケージ一覧、nix-darwin と Home Manager のモジュール、移行結果を管理します。導入と更新は[パッケージ管理と移行](../../docs/package-management_JA.md)を参照してください。

## 構成

### システムとユーザーの設定

- [`darwin/`](darwin/) · nix-darwin が macOS の設定、Homebrew、定期更新を管理します。
- [`home-manager/`](home-manager/) · macOS と Linux で共有する Home Manager のモジュールです。
- [`nix.conf`](nix.conf) · Nix クライアントの設定です。

### パッケージ一覧

- [`package-names.nix`](package-names.nix) · コマンドラインツールのパッケージ名を列挙します。
- `gui-*-package-names.nix` · GUI パッケージの一覧をプラットフォーム別に管理します。
- [`packages.nix`](packages.nix) / [`gui-packages.nix`](gui-packages.nix) · 名前の一覧を Nix のパッケージに変換します。
- [`packages/`](packages/) · `dotfiles-packages.nix` が読み込む独自パッケージの定義です。
- [`dotfiles-packages.nix`](dotfiles-packages.nix) · Waza などの独自パッケージを flake から利用できるようにします。

### Mac のアプリと移行

- [`homebrew-fallback.nix`](homebrew-fallback.nix) · Nix に移せないパッケージを Homebrew 用に生成した一覧です。
- [`mas-apps.nix`](mas-apps.nix) · `scripts/install_mas_apps.sh` が参照する Mac App Store のアプリ一覧です。
- `*-to-*.tsv`, `migrated-*`, [`unmapped-homebrew.tsv`](unmapped-homebrew.tsv) · Homebrew と Mac App Store から Nix への移行表と結果です。

## 更新ルール

- Homebrew fallback より Nix package を優先します。
- Nix に移せないものは `unmapped-homebrew.tsv` に理由を残します。
- fallback や migration report は `scripts/migrate_brew_to_nix.sh` で再生成します。generator で表現できない修正以外は手編集を避けます。
- mise 管理 tool に関わる変更では、`config/mise/config.toml` と `home/.chezmoitemplates/mise-config.toml` を揃えます。
- `darwin/` や `home-manager/` 配下の変更は、Nix test または dry-run build で確認します。

## よく使う確認コマンド

```bash
zsh scripts/nix_install.sh --cli-only --dry-run
zsh tests/test_nix_migration.sh
mise run nix-build
```
