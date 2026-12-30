<p align="center"><a href="../README_JA.md"><img src="assets/home.svg" width="72" height="72" alt="dotfiles"></a></p>

<h1 align="center">ドキュメント一覧</h1>

<p align="center">
  <a href="../README_JA.md">dotfiles</a> &nbsp; / &nbsp; <a href="README.md" lang="en">English</a> · <strong>日本語</strong>
</p>

## 導入と確認

| やりたいこと | 手順 |
| --- | --- |
| 新しい端末に導入する | [macOS・Linux](getting-started_JA.md#nix-全体の-profile-を選ぶ) · [sudo が使えない Linux](getting-started_JA.md#sudo-が使えない-linux) |
| 既存の環境を使う | [設定だけを反映](getting-started_JA.md#設定だけを反映する) · [シェルだけを導入](getting-started_JA.md#bash-専用-shell-の導入) |
| 導入結果を確かめる | [動作確認](getting-started_JA.md#導入結果を確認する) · [トラブルシューティング](troubleshooting_JA.md) |

前提条件から順に進める場合は[導入ガイド](getting-started_JA.md)を参照してください。
更新前には[設定の管理境界](configuration-ownership_JA.md)と[復旧手段を減らす操作](secrets-and-safety_JA.md#復旧手段を減らす操作を把握する)も確認できます。

## 日常のメンテナンス

- **[更新と整理](maintenance_JA.md)** · リポジトリの更新、パッケージの選択、削除予定の確認。[Docker と Time Machine](maintenance_JA.md#docker-と-time-machine-の削除を個別に指定する) は個別に指定します。
- **[パッケージ管理](package-management_JA.md)** · Nix のパッケージ変更、Homebrew と Mac App Store のアプリ管理、Brewfile からの移行。
- **[秘密情報と安全な操作](secrets-and-safety_JA.md)** · 認証情報の保存場所、適用前の確認、バックアップの保護。

## AI エージェント

- [設定とフックの同期](ai-agents_JA.md#同期して検証する) · [アカウント切替](ai-agents_JA.md#codexantigravitypideepseek-harnesshermes-のアカウント切替) · [Claude Code のプロファイル](ai-agents_JA.md#claude-codeをアカウント別に起動する)
- [T3 Code で Gemini Task を使う](gemini-task_JA.md) · [Mac との接続](ai-agents_JA.md#mac-の作業ディレクトリを-gemini-task-につなぐ) · [Gemini Notebook](ai-agents_JA.md#このプロジェクトで-gemini-notebook-を使う)
- [スキルの評価](ai-agents_JA.md#skill-と-prompt-を評価する) · [外部スキルの更新](ai-agents_JA.md#外部-skill-の由来と-review-を保つ) · [設定の全項目](ai-agents_JA.md)

## ディレクトリ別の案内

[リポジトリ直下にある隠しファイルの役割](configuration-ownership_JA.md#リポジトリ直下のファイル)

| ディレクトリ | 主な内容 |
| --- | --- |
| [`config/`](../config/README_JA.md) | エディタ、ターミナル、シェルの設定と mise のタスク |
| [`config/nix/`](../config/nix/README_JA.md) | パッケージ一覧、Home Manager、nix-darwin のモジュール |
| [`home/`](../home/README_JA.md) | chezmoi がホームに展開するファイルとテンプレート |
| [`dotfiles/`](../dotfiles/README_JA.md) | tmux の設定などの共有ファイル |
| [`dotfiles/.agent/`](../dotfiles/.agent/README_JA.md) | 共通規約、クライアント別設定、フック、スキル |
| [`scripts/`](../scripts/README_JA.md) | 導入、更新、移行、同期に使うコマンド |
| [`tests/`](../tests/README_JA.md) | テストの依存関係、隔離手順、個別に実行する試験 |

コマンドの挙動が文書と異なる場合は、手元の `--help`、設定ファイル、テストを確認してください。挙動を変更する際は、関連する文書も一緒に更新します。
