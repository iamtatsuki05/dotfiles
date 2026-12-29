# dotfiles

[English](README.md)

macOS と Linux の環境を再現するための個人用 dotfiles です。パッケージと
宣言的なシェル設定は Nix、`$HOME` へ直接配置するファイルは chezmoi で
管理します。

## クイックスタート

macOS では、必要に応じて `main.sh` が Nix を導入します。Linux では先に Nix を
導入するか、[nix-portable の手順](docs/getting-started_JA.md#sudo-が使えない-linux)を
使ってください。

```sh
git clone https://github.com/iamtatsuki05/dotfiles.git
cd dotfiles
zsh main.sh
```

`main.sh` は macOS で `full`、Linux で `cli` を選びます。別のプロファイルを
使う場合や、制限のある Linux へ導入する場合は、先に
[導入ガイド](docs/getting-started_JA.md)を確認してください。

## ドキュメント

- [導入ガイド](docs/getting-started_JA.md): 前提条件、プロファイル、初回導入、
  導入後の確認。
- [設定の管理境界](docs/configuration-ownership_JA.md): Nix、chezmoi、mise、
  Homebrew、リポジトリがそれぞれ管理するもの。
- [日常のメンテナンス](docs/maintenance_JA.md): 既存 clone の更新、テスト、
  自動同期、キャッシュ整理。
- [パッケージ管理と移行](docs/package-management_JA.md): Nix のパッケージ一覧、
  Homebrew と Mac App Store の fallback、移行コマンド。
- [AI エージェント設定](docs/ai-agents_JA.md): 共通 prompt、アプリ別設定、同期、
  評価、Claude Code のプロファイル。
- [秘密情報と安全な操作](docs/secrets-and-safety_JA.md): ローカル認証情報、
  破壊的操作、バックアップ、dry-run の使い方。
- [トラブルシューティング](docs/troubleshooting_JA.md): セットアップ、drift、Nix、
  Homebrew、エージェント同期で起きやすい問題。

[ドキュメント一覧](docs/README_JA.md)からは、`config/`、`home/`、`scripts/`、
`tests/`、`dotfiles/.agent/` 内の詳細 README にも移動できます。

## Antigravity App と arXiv 原稿の準備

macOS の GUI セットアップで Antigravity App が入ります。`open /Applications/Antigravity.app` で起動し、**New Project** で作業するリポジトリを選びます。`mise run agent-sync` は App と CLI に共通規約・スキルを配布します。個人アカウントでは **Settings → Account → Enable telemetry** をオフにすると、対話のモデル改善への利用を停止できます。この選択はアカウントに保存されます。[Google の設定ガイド](https://antigravity.google/docs/settings)

`mise install` 後は、任意の作業ディレクトリから `arxiv_latex_cleaner "path/to/paper"` で提出用の LaTeX ソースを作れます。元の原稿は保持され、隣の `paper_arXiv/` は実行のたびに置き換わります。

## T3 Code で Gemini Task を使う（任意）

Apple Silicon の Mac で T3 Code を一度起動し、Python 3.11 以降と Node.js 24 以降を用意します。
リポジトリのルートで `python3 scripts/setup_gemini_web_acp.py` を実行します。
通常は T3 Code が専用の Chrome をヘッドレスで起動します。初回ログインや再認証には
次のコマンドで画面を開き、プロフィールごとに別の Google アカウントでログインします。

| T3 Code のプロバイダー | ログイン用コマンド | ローカルポート |
|---|---|---|
| Gemini Task | `gemini-web-acp launch-browser --show` | 18769 |
| Gemini Task (tatsuki) | `gemini-web-acp-tatsuki launch-browser --show` | 18771 |

ログイン後は専用ブラウザを終了するか、同じコマンドから `--show` を外して実行すると
ヘッドレスに戻せます。表示モードの切り替えは対象の Chrome を再起動するので、タスク終了後に行ってください。
既存環境ではタスク終了後に各コマンドで `stop-browser`、`stop-daemon` を実行し、
セットアップを再実行すると[ヘッドレス起動の差分](scripts/gemini_web_acp_headless.patch)が適用されます。

新規スレッドで使いたいプロバイダーと **Task** を選び、権限は **Supervised** にします。
表示されない場合はプロバイダーを更新してください。Node.js の実行パスが変わったらセットアップを再実行します。

追加するには [プロフィール設定](config/gemini-web-acp.toml) の `[profiles]` に
`work = 18772` のように名前と未使用ポートを記入し、セットアップを再実行します。
この例では `gemini-web-acp-work launch-browser --show` でログインします。
18769 と 18770 は予約済みです。メールアドレスや認証情報は設定に書かないでください。

[gemini-web-acp](https://github.com/Ch4nch1/gemini-web-acp) は非公式のブラウザ自動操作ツールです。
アカウントが制限される可能性があるため、検証用アカウントを推奨します。プロンプト、作業パス、ツールの説明や結果は Google に送られます。
専用の Chrome for Testing とブリッジはバージョンと SHA-256 を固定します。
[拡張機能の差分](scripts/gemini_web_acp.patch)で日本語のモード選択と停止確認に対応し、モデル切り替えと送信確認の待ち時間を延ばします。指定モデルを選べなければ送信前に停止します。
ブラウザの自動更新はありません。接続はローカルで、Tailscale Funnel は不要です。
停止時は該当コマンドに `stop-browser` と `stop-daemon` を順に指定します。
追加プロフィールを解除するには、設定から該当行を取り除き、T3 Code でもプロバイダーを削除します。
Chrome 本体は共用します。ログイン状態と履歴は `~/.local/share/<コマンド名>/runtime-data/` に個別に残ります。

## よく使うコマンド

```sh
# ホームファイルの変更内容を確認
zsh scripts/chezmoi_apply.sh --dry-run

# CLI 用 Nix 構成を、切り替えずにビルド
zsh scripts/nix_install.sh --cli-only --dry-run

# リポジトリ全体を検証
zsh tests/run.sh
```

`flake.nix`、`flake.lock`、`config/nix/` を変更した場合は、Nix を明示的に
適用してください。Git pull hook は Nix の switch や mise tool の導入を
実行しません。
