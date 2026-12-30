<h1 align="center"><img src="docs/assets/dotfiles.svg" width="100%" alt="dotfiles"></h1>

<p align="center"><strong>Nix、chezmoi、mise で管理する macOS と Linux の個人用設定です。</strong></p>

<p align="center">
  <a href="https://github.com/iamtatsuki05/dotfiles/actions/workflows/dotfiles-test.yml"><img alt="main のテスト結果" src="https://github.com/iamtatsuki05/dotfiles/actions/workflows/dotfiles-test.yml/badge.svg?branch=main"></a>
  <a href="docs/getting-started_JA.md#nix-全体の-profile-を選ぶ"><img alt="macOS の既定プロファイルは full" src="https://img.shields.io/badge/macOS-full-7262b6?logo=apple&amp;logoColor=white"></a>
  <a href="docs/getting-started_JA.md#nix-全体の-profile-を選ぶ"><img alt="Linux の既定プロファイルは cli" src="https://img.shields.io/badge/Linux-cli-137a77?logo=linux&amp;logoColor=white"></a>
</p>

<p align="center">
  <a href="README.md" lang="en">English</a> · <strong>日本語</strong>
  &nbsp; | &nbsp;
  <a href="docs/README_JA.md">文書一覧</a> · <a href="docs/maintenance_JA.md">更新</a> · <a href="docs/troubleshooting_JA.md">困ったとき</a>
</p>

## クイックスタート

今使っている端末に適用する前に、[前提条件](docs/getting-started_JA.md#前提を導入する)を確認してください。
リポジトリを取得したら、表から導入方法を1つ選びます。

```sh
git clone https://github.com/iamtatsuki05/dotfiles.git
cd dotfiles
```

| 環境 | コマンド |
| --- | --- |
| [macOS 標準](docs/getting-started_JA.md#nix-全体の-profile-を選ぶ) | `zsh main.sh` |
| [Linux 標準](docs/getting-started_JA.md#nix-全体の-profile-を選ぶ) | `zsh main.sh` |
| macOS CLI のみ | `zsh main.sh --cli-only` |
| [シェルのみ](docs/getting-started_JA.md#bash-専用-shell-の導入) | `bash scripts/setup_shell.sh` |

macOS の既定はアプリやシステム設定を含む `full` です。必要なら Nix も導入します。
Linux の既定は `cli` です。先に Nix を導入するか、[sudo が使えない場合の手順](docs/getting-started_JA.md#sudo-が使えない-linux)を参照してください。

シェル設定だけなら Bash と chezmoi で導入できます。パッケージとログインシェルは変更しません。

## よく使うコマンド

既存の環境では、適用前に変更予定を確認できます。出力には設定内容が含まれることがあるため、共有前に目を通してください。

```sh
# ホームファイルとエージェント設定の変更をプレビュー
zsh main.sh --only config,agent --dry-run

# 展開済みのホームファイルを照合
zsh scripts/chezmoi_apply.sh --verify

# Bash と zsh の構文を検査
zsh tests/run.sh --syntax-only
```

<details>
<summary>ホームファイルの差分確認と Nix のビルドを個別に行う</summary>

```sh
zsh scripts/chezmoi_apply.sh --dry-run
zsh scripts/nix_install.sh --cli-only --dry-run
```

Nix のコマンドはビルドまで行い、現在の設定は切り替えません。`flake.nix`、`flake.lock`、`config/nix/` を変更したら、[Nix を明示的に適用](docs/package-management_JA.md#nix-をビルド適用する)してください。Git フックは Nix の切り替えや mise のツール導入を行いません。

</details>

## ドキュメント

Nix はパッケージとシェル設定、chezmoi はホームファイルの展開、mise はツールのバージョン管理とタスク実行を担当します。

| やりたいこと | ガイド |
| --- | --- |
| 初めて導入する、設定だけを反映する | [導入ガイド](docs/getting-started_JA.md) |
| 編集するファイルを探す | [設定の管理境界](docs/configuration-ownership_JA.md) · [パッケージ管理](docs/package-management_JA.md) |
| 更新・検証・キャッシュ整理を行う | [メンテナンス](docs/maintenance_JA.md) · [秘密情報と安全な操作](docs/secrets-and-safety_JA.md) |
| エージェントの設定・フック・アカウントを管理する | [AI エージェント設定](docs/ai-agents_JA.md) |
| エラーの原因と復旧手順を調べる | [トラブルシューティング](docs/troubleshooting_JA.md) |

ディレクトリ別の案内とルートにある設定の役割は[文書一覧](docs/README_JA.md)にまとめています。
一部の試験は一時領域の外にも書き込めるため、[全体テスト](tests/README_JA.md)には使い捨ての環境を用意してください。

### T3 Code と CLI で Gemini Task を使う（任意）

Apple Silicon の Mac での導入、ログイン、プロフィールの追加、同時実行数の設定は
[Gemini Task ガイド](docs/gemini-task_JA.md)を参照してください。[Mac の作業ディレクトリとの接続](docs/ai-agents_JA.md#mac-の作業ディレクトリを-gemini-task-につなぐ)は別の手順です。

### Antigravity App と arXiv 原稿の準備

<details>
<summary>Antigravity App でプロジェクトを開く</summary>

macOS のデスクトップ環境には Antigravity App が含まれます。`open /Applications/Antigravity.app` で起動し、**New Project** でリポジトリを選んでください。`mise run agent-sync` で App と CLI に共通規約とスキルを配布できます。

個人アカウントでは **Settings → Account → Enable telemetry** をオフにすると、対話のモデル改善への利用を停止できます。設定の保存先はアカウントです。[Google の設定ガイド](https://antigravity.google/docs/settings)

</details>

<details>
<summary>arXiv 提出用の LaTeX ソースを作る</summary>

`mise install` の後、任意の作業ディレクトリから `arxiv_latex_cleaner "path/to/paper"` を実行します。元の原稿は保持され、**隣の `paper_arXiv/` ディレクトリは実行のたびに置き換わります**。

</details>
