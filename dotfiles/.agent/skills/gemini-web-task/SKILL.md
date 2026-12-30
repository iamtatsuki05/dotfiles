---
name: gemini-web-task
description: Gemini Web の Task モードに CLI（gemini-web-acp）や T3 Code から依頼し、モデル・Reasoning・利用枠・実行結果・既存の Mac MCP 連携を確認する。Gemini Task、Neon High、Gemini Task On Mac を使う依頼が対象。Google の Gemini CLI、API、Notebook、Google Tasks は対象外。
---

# Gemini Web Task

新しい単発の依頼には `gemini-web-acp run` を使う。T3 Code を指定された場合や既存スレッドの続きには [T3 Code](#t3-code) を使う。進捗照会や送信の成否が不明なときは新規に送らない。Web の会話 URL が指定された場合は、対象アカウントでその会話を確認する。

## 単発の依頼

| アカウント | コマンド兼 T3 プロバイダー ID | T3 の表示名 |
|---|---|---|
| メイン | `gemini-web-acp` | Gemini Task |
| tatsuki | `gemini-web-acp-tatsuki` | Gemini Task (tatsuki) |

依頼ごとにコマンド名でアカウントを選ぶ。Google に送ってよい情報と許可された操作を確認する。長文、複数行、ファイル由来の依頼は標準入力で渡す。次の例は別々の依頼で、実行すると利用枠を消費する。

```sh
printf '%s\n' '37 + 15 の答えだけを返して' | gemini-web-acp run --json -
gemini-web-acp-tatsuki run --model Neon --effort high --json - < request.txt
```

- 既定は Task、Neon、High。`--model` は `Neon`、`Helium`、`Carbon`、`default`（Web の現在のモデル）。アカウントごとの提供状況は `gemini-web-acp models --mode task` で確認する。
- `--effort` は `low`、`medium`、`high`、`web`（Web の設定に従い、強度を照合しない）。利用できない組み合わせを別モデルや別アカウントで代行しない。
- `run` は毎回新規の依頼を作る。作業ディレクトリは共有されない。入力ファイルは本文として送られる。別クライアントの `gemini-task run`、`--account`、`--dry-run` はこのコマンドでは使わない。

## 既存の Mac MCP を使う

接続が必要な依頼だけに `--app` を付ける。両アカウントで確認した登録名は `Gemini Task On Mac 2`。同名に近い登録もあるため、対象アカウントで接続済みのアプリと現在の Mac の接続先、起動ディレクトリ、権限を照合する。末尾の番号だけで選ばない。

```sh
gemini-web-acp-tatsuki run --app 'Gemini Task On Mac 2' --json - <<'PROMPT'
連携先の作業ディレクトリを基準に、read_file で dotfiles/README_JA.md の冒頭だけを読み、見出しを返してください。ほかのファイルの参照、変更、コマンド実行は禁止です。
PROMPT
```

上の相対パスは接続元が `~/src` の場合の例。`gemini-task` は Mac 側のサーバー起動用。既存接続を再起動したり、Funnel の公開範囲や承認設定を変更したりしない。`--dev --yolo` では任意のコマンドが端末の承認なしで実行できる。ユーザーが許可した操作だけを具体的に指示する。接続の確認方法は `~/src/dotfiles/docs/ai-agents_JA.md` の「Mac の作業ディレクトリを Gemini Task につなぐ」を参照。

## T3 Code

新規スレッドで対象プロバイダー、Task、モデル、Reasoning を選ぶ。権限は Supervised を推奨。Reasoning がない場合は「設定」→「プロバイダー」→「プロバイダーのステータスを更新」を試す。CLI では登録済みの対象プロジェクト内から実行する。

```sh
t3 thread start . - --provider gemini-web-acp-tatsuki --model Neon \
  --option mode=task --option reasoningEffort=high --local --wait --json <<'PROMPT'
@Gemini Task On Mac 2 の read_file で dotfiles/README_JA.md の冒頭だけを読み、見出しを返してください。T3 のローカルツール、ほかのファイルの参照、変更、コマンド実行は禁止です。
PROMPT
```

- T3 では作業パスやツールの情報も Google に送られる場合がある。Mac 連携には依頼文で `@Gemini Task On Mac 2` とツール名・対象・許可範囲を明示する。上は同じ Mac 接続を使う例。ローカル連携が不要ならアプリ名やファイル操作を含めない。
- T3 の通常設定は `loopback`。依頼文のアプリ指定は経路を強制しない。Mac 側での実行を証明するには、対象と時刻を絞って Desktop Commander の `~/.claude-server-commander/tool-history.jsonl` などの実行記録と結果を照合する。検証用ファイルは T3 のプロジェクト外に置き、内容を指示文に含めない。履歴全体を表示・転送しない。
- 既存の `threadId` は `t3 thread configure "$thread_id" --json` で設定、`t3 thread show "$thread_id" --messages 5 --json` で状態を確認する。追加入力を頼まれたときだけ `t3 thread send "$thread_id" - --wait --json < request.txt` を使う。

## 結果の判定

- 単発 CLI は終了コードと JSON を両方確認する。成功時の `status` は `completed`。回答は `reply`、識別子は `taskId`。Neon High の証拠は `mode=task` と Gemini が返した `reportedModel`（例 `Neon High`）。`model` と `effort` は指定値。Low はモデル名だけで返る場合がある。
- T3 の `threadId` とブリッジの `taskId` は別。T3 は `status=completed` と `reply` を確認する。実際の強度を問われたら、対象プロジェクト、時刻、依頼中の固有の識別子でタスクを特定し、`~/.local/share/<コマンド名>/runtime-data/daemon.log` の `task_model_verified` と `reportedModel` を照合する。ログを丸ごと出力しない。対象を一意に特定できなければ「High 指定済み・実行時の強度は未確認」と伝える。
- 個別の進捗は既存の T3 スレッドか元の Web 会話で確認する。単発 CLI の `taskId` しかない場合は、対象プロフィールの `runtime-data/tasks.sqlite3` を読み取り専用で開き、`tasks.task_id` が一致する行の `status`、`error_code`、`conversation_url` だけを調べる。ローカルの失敗記録だけでは Web 側の中止は確定しない。

## 失敗・利用枠・接続

- 失敗時は `code`、`error`、取得できた ID を残す。`ERR_EFFORT_MISMATCH` は報告モデルの不一致、`ERR_EFFORT_UNVERIFIED` は確認不能。タイムアウトや切断も含め、回答の生成、利用枠の消費、Mac 側の操作がすでに行われた可能性がある。元の会話と実行先を確認し、送達不明のまま再送しない。`ERR_INTERACTIVE_REQUIRED` は人の確認が必要。承認を自動化しない。
- デーモンと接続の状態は `gemini-web-acp status`、Google の利用枠は `gemini-web-acp quota`、ローカルの使用実績は `gemini-web-acp usage`。別アカウントならコマンド名を置き換える。照会時に対象のデーモンが停止中と確認できたら、同じプロフィールで `restart-daemon` を使う。`ERR_QUOTA_LIMIT` ならリセット時刻を確認する。上限回避のためにアカウントを切り替えない。`status` の `activeSessionsCount` と `maxParallel` を確認し、ユーザー指定とサービス側の上限も守る。
- 未導入・更新・並列数の設定は `~/src/dotfiles/README_JA.md` の「T3 Code と CLI で Gemini Task を使う」を参照。再認証は対象のタスク終了後に同じプロフィールの `launch-browser --show` で本人に依頼する。Cookie やパスワードを取得しない。
