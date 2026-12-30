# T3 Code と CLI で Gemini Task を使う

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](README_JA.md) · [English](gemini-task.md)

[導入](#導入とログイン) · [タスクの開始](#タスクを開始する) · [結果の確認](#実行結果を確認する) · [更新](#プロフィールの管理と更新)

T3 Code と単発のコマンドは同じ Gemini Web プロフィールを使います。ログイン状態、履歴、ローカルポートはプロフィールごとに独立しています。

> [!IMPORTANT]
> [連携ツール](https://github.com/iamtatsuki05/gemini-web-acp)は非公式です。専用タブから Gemini Web に送るリクエストで思考レベルを指定します。仕様変更やアカウント制限の可能性があるため、検証用のアカウントを使ってください。
>
> プロンプトと、T3 Code や連携アプリが共有する作業パス、ツールの説明、実行結果が Google に送られます。

## 導入とログイン

Apple Silicon の Mac で Python 3.11 以降と Node.js 24 以降を用意します。T3 Code を一度起動してから、リポジトリのルートで[セットアップスクリプト](../scripts/setup_gemini_web_acp.py)を実行してください。

```sh
python3 scripts/setup_gemini_web_acp.py
```

通常、T3 Code は専用の Chrome をヘッドレスで起動します。初回ログインや再認証の際は、対象のプロフィールで画面を開いてください。プロフィールごとに別の Google アカウントが必要です。

| プロバイダー | ポート | ログイン用コマンド |
| --- | ---: | --- |
| Gemini Task | 18769 | `gemini-web-acp launch-browser --show` |
| Gemini Task (tatsuki) | 18771 | `gemini-web-acp-tatsuki launch-browser --show` |

表示モードを切り替えると、そのプロフィールの Chrome が再起動します。実行中のタスクが終了したら、専用ブラウザを終了するか、同じコマンドから `--show` を外してヘッドレスに戻してください。

## タスクを開始する

T3 Code の新しいスレッドでプロバイダーと **Task** を選び、権限を **Supervised** にします。モデルと **Reasoning** の初期値はそれぞれ **Neon** と **High** です。更新後に Reasoning が表示されない場合は「設定」→「プロバイダー」→「プロバイダーのステータスを更新」を実行してください。

T3 Code の CLI では、`t3 thread start` に `--provider gemini-web-acp --model Neon --option reasoningEffort=high` を渡します。

単発の依頼には、次のコマンドの**どちらか一方**を使ってください。実行するたびに新しいタスクを送信し、利用枠を消費します。

```sh
printf '%s\n' '37 + 15 の答えだけを返して' | gemini-web-acp run --json -
gemini-web-acp-tatsuki run --model Neon --effort high --json '37 + 15 の答えだけを返して'
```

`run` は作業ディレクトリを自動で共有しません。既存の [Mac の MCP 接続](ai-agents_JA.md#mac-の作業ディレクトリを-gemini-task-につなぐ)を使う場合だけ `--app 'Gemini 上の連携アプリの正確な名前'` を付けてください。既存の承認設定が適用されます。T3 Code は従来のローカル接続を使います。セットアップはトンネルや MCP サーバーを追加しません。

## 実行結果を確認する

`--effort` で `low`、`medium`、`high` を指定すると、回答時のモデル名 `reportedModel` と強度を照合します。Low ではモデル名だけが返る場合もあります。Web の設定に従う指定は `--effort web` です。

> [!WARNING]
> 強度を確認できない場合や指定と異なる場合はエラーになります。すでに利用枠を消費している場合や、処理が進んでいる場合があるため、再実行の前に Gemini で元の会話を確認してください。

```sh
gemini-web-acp models --mode task
gemini-web-acp quota
gemini-web-acp status
```

## プロフィールの管理と更新

- **追加**　[config/gemini-web-acp.toml](../config/gemini-web-acp.toml) の `[profiles]` に `work = 18772` のように名前と未使用のポートを指定します。18769 と 18770 は予約済みです。セットアップを再実行し、`gemini-web-acp-work launch-browser --show` でログインしてください。
- **同時実行数**　`[parallel]` の `default = 1` や `tatsuki = 2` は、各プロフィールで T3 Code と CLI を合わせた同時実行数の上限です。未指定ならローカルの上限はありません。メールアドレスや認証情報はこのファイルに書かないでください。
- **設定反映・更新**　タスクの終了を待ち、対象のプロフィールごとに `stop-browser`、`stop-daemon` の順に実行してから、セットアップをやり直します。Node.js のパスが変わった場合も同じ手順です。
- **追加プロフィールの解除**　該当する設定と T3 Code のプロバイダーを削除します。

セットアップでは個人 fork のコミットと Chrome for Testing のバージョンを固定し、SHA-256 を照合します。更新は手動です。Chrome 本体は共用し、ログイン状態と履歴は `~/.local/share/<コマンド名>/runtime-data/` に分けて保存します。
