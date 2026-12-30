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

macOS の GUI セットアップで Antigravity App が入ります。`open /Applications/Antigravity.app` で起動し、**New Project** で作業するリポジトリを選んでください。`mise run agent-sync` で App と CLI の両方に共通規約とスキルを配布できます。

個人アカウントでは **Settings → Account → Enable telemetry** をオフにすると、対話のモデル改善への利用を停止できます。設定の保存先はアカウントです。[Google の設定ガイド](https://antigravity.google/docs/settings)

`mise install` 後は、任意の作業ディレクトリから `arxiv_latex_cleaner "path/to/paper"` で提出用の LaTeX ソースを作れます。元の原稿は保持され、隣の `paper_arXiv/` は実行のたびに置き換わります。

## T3 Code と CLI で Gemini Task を使う（任意）

Apple Silicon の Mac で T3 Code を一度起動してください。必要な実行環境は
Python 3.11 以降と Node.js 24 以降です。リポジトリのルートで
`python3 scripts/setup_gemini_web_acp.py` を実行します。

通常、T3 Code は専用の Chrome をヘッドレスで起動します。初回ログインや再認証の際は、
次のコマンドで画面を開き、プロフィールごとに別の Google アカウントでログインしてください。

| T3 Code のプロバイダー | ログイン用コマンド | ローカルポート |
|---|---|---|
| Gemini Task | `gemini-web-acp launch-browser --show` | 18769 |
| Gemini Task (tatsuki) | `gemini-web-acp-tatsuki launch-browser --show` | 18771 |

ログイン後は専用ブラウザを終了するか、同じコマンドから `--show` を外して実行すると
ヘッドレスに戻せます。表示モードの切り替えは対象の Chrome を再起動するので、タスク終了後に行ってください。
更新前にはタスクの終了を待ち、各プロフィールで `stop-browser`、`stop-daemon` の順に停止してセットアップを再実行します。
Node.js のパスが変わったときも同じ手順です。

新規スレッドではプロバイダーと **Task** を選び、権限を **Supervised** にします。
モデルと **Reasoning** は個別に選択できます。初期値は **Neon / High** です。
更新後も Reasoning が出ない場合は、T3 Code の「設定」→「プロバイダー」→「プロバイダーのステータスを更新」を実行します。

T3 Code の CLI で指定する場合は `t3 thread start` に `--provider gemini-web-acp --model Neon --option reasoningEffort=high` を渡します。
単発の依頼には同じプロフィールを使う次のコマンドが便利です。

```sh
printf '%s\n' '37 + 15 の答えだけを返して' | gemini-web-acp run --json -
gemini-web-acp-tatsuki run --model Neon --effort high --json '37 + 15 の答えだけを返して'
gemini-web-acp models --mode task
gemini-web-acp quota
gemini-web-acp status
```

`--effort` の選択肢は `low`、`medium`、`high`、`web`（Web の既定値）です。
明示した強度は回答時のモデル名 `reportedModel` と照合します。Low ではモデル名だけが返ることがあります。

強度を確認できない場合や指定と異なる場合はエラーになります。送信後のエラーでも
利用枠を消費したり、処理が進んだりするため、再実行前に Gemini で元のタスクを確認してください。

`run` は作業ディレクトリを自動で共有しません。Mac の既存の [MCP 接続](docs/ai-agents_JA.md#mac-の作業ディレクトリを-gemini-task-につなぐ)を使う場合だけ、
`--app 'Gemini 上の連携アプリの正確な名前'` を付けてください。既存の承認設定が適用されます。
T3 Code は従来のローカル接続を使います。セットアップは新しいトンネルや MCP サーバーを追加しません。

[プロフィール設定](config/gemini-web-acp.toml) の `[profiles]` に `work = 18772` のように未使用ポートを指定し、
セットアップ後に `gemini-web-acp-work launch-browser --show` でログインするとアカウントを追加できます。
18769 と 18770 は予約済みです。`[parallel]` の `default = 1` や `tatsuki = 2` は、
T3 Code と CLI を合わせた同時実行数の上限です。未指定のプロフィールにローカル上限はありません。
設定を反映するには対象を停止してセットアップを再実行します。メールアドレスや認証情報は設定に書かないでください。

[個人 fork](https://github.com/iamtatsuki05/gemini-web-acp) は非公式のブラウザ自動操作ツールです。
専用タブから Gemini Web に送るリクエストで Task の思考レベルを指定します。
仕様変更やアカウント制限の可能性があるため、検証用アカウントの利用をお勧めします。

プロンプトと、T3 Code や連携アプリで共有した作業パス・ツールの説明・実行結果は Google に送られます。
セットアップは fork のコミットと Chrome for Testing のバージョンを固定し、SHA-256 を照合します。自動更新はありません。
Chrome 本体を共用し、ログイン状態と履歴は `~/.local/share/<コマンド名>/runtime-data/` に分けて保存します。
追加プロフィールを解除するには、設定から該当行を取り除き、T3 Code でもプロバイダーを削除します。

## よく使うコマンド

```sh
# ホームファイルの変更内容を確認
zsh scripts/chezmoi_apply.sh --dry-run

# CLI 用 Nix 構成を、切り替えずにビルド
zsh scripts/nix_install.sh --cli-only --dry-run

# Bash と zsh の構文を確認
zsh tests/run.sh --syntax-only
```

全体テストの `zsh tests/run.sh` は、[テスト手順](tests/README_JA.md)に従い、
使い捨ての環境で実行してください。一部の試験は実機への書き込みを遮断しません。

`flake.nix`、`flake.lock`、`config/nix/` を変更した場合は、Nix を明示的に
適用してください。Git pull hook は Nix の switch や mise tool の導入を
実行しません。
