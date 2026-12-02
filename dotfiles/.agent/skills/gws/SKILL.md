---
name: gws
description: "Use when the user asks to inspect or operate Google Calendar, Drive, Gmail, or Tasks through the official gwscli CLI: agendas, event creation, Drive search/upload/download, Gmail triage/read/send/reply, task lists. Do not use for other Google services, for browser UI work, or when the user has not asked to touch their Google account."
---

# Google Workspace CLI

公式 `gwscli` で Google Calendar・Drive・Gmail・Tasks を操作する。この skill の配布名は `gws`。実行コマンドと出力スキーマは動的に変わるため、利用する操作の help と schema を確認する。

## 事前確認

```bash
command -v gwscli
gwscli version
gwscli auth status
gwscli calendar list_events --help
gwscli calendar list_events --schema
gwscli calendar list_events --show-scopes
```

未導入なら [公式 CLI ガイド](https://developers.google.com/workspace/guides/workspace-cli)の導入手順を使う。認証には AI エージェント用 OAuth クライアントと、使用するサービスの API・MCP サービスの有効化が必要。

未認証時は `gwscli auth login --print-scope-only` に操作名を指定し、要求される権限を確認する。本人がターミナルでログインし、ブラウザで同意する。Calendar の予定読み取りには `gwscli auth login calendar list_events` を使う。

Drive の読み取り専用認証は `gwscli auth login drive --bundle=readonly`。1.0.6.1026726559 では、この認証で `drive list_shared_drives` は成功し、`drive list_recent_files` は `no valid cached token found` で失敗した。後者の操作別ログインは一部ファイルの編集を許す `drive.file` も要求する。読み取り専用で依頼された場合は、追加権限とその影響を説明して利用者の判断を待つ。

## 操作と確認

- `gwscli <service> --help` で操作を探し、`gwscli <service> <action> --help` と `--schema` で引数と出力を確認する。具体例は [references/commands.md](references/commands.md)。
- 出力は JSON。必要なフィールドを `jq` などで絞る前にスキーマを確認する。ページ取得は `nextPageToken` を次の `--pageToken` に渡し、件数制限による部分取得を明示する。
- この CLI に旧 `gws` の `+agenda`、`--params`、`--format`、`--dry-run`、`--draft` を流用しない。対応操作が見つからない場合は未対応と伝え、旧 CLI や REST API へ自動で切り替えない。
- 書き込みは対象アカウント、宛先・参加者、日時、本文、ファイル名を具体化し、依頼の承認範囲で実行する。外部送信、共有権限変更、削除などで対象や承認が不足する場合は確認する。CLI が人による承認を求めたら、その手順をユーザーに提示する。
- メール文案だけの依頼は会話に返し、Gmail への下書き保存を依頼されたときに `create_draft` を使う。`send_message` と `reply` は送信操作なので、送信の明示的な許可を確認する。下書き作成もアカウントへの書き込みになる。
- 「今日」「明日」「来週」は現在日付とユーザーのタイムゾーンから対象期間を求める。Calendar の既定対象は primary。複数カレンダーが必要なら `list_calendars` で対象を確認し、それぞれ取得する。
- メール本文、予定詳細、ファイル名の報告は依頼に必要な範囲に絞る。認証情報や token を出力しない。
- 実行後は返却された識別子・URL と対象を照合して報告する。承認待ちやエラーを完了と扱わない。

## 読み取りの例

```bash
gwscli calendar list_events --calendarId primary --pageSize 10
gwscli drive search_files --query "title contains '報告書'" --pageSize 10 --excludeContentSnippets
gwscli gmail search_threads --query 'is:unread' --pageSize 10
gwscli gmail get_message --messageId MESSAGE_ID
gwscli tasks list_task_lists
gwscli tasks list_tasks --filter '{"taskListId":"TASK_LIST_ID"}' --pageSize 20
```

Calendar の期間指定、Drive のファイル操作、メール下書き・送信、Tasks の変更は commands.md の各節を参照する。
