# gwscli コマンドリファレンス

`gwscli version 1.0.6.1026726559` の help で確認した例。利用時には対象操作の `--help`、`--schema`、`--show-scopes` で現在の仕様を確認する。

## Calendar

```bash
gwscli calendar list_calendars
gwscli calendar list_events --calendarId primary \
  --startTime '2026-11-28T00:00:00' --endTime '2026-11-29T00:00:00' \
  --timeZone Asia/Tokyo --orderBy startTime --pageSize 10
```

上の期間は「2026年11月28日、日本時間」と指定された場合の例。startTime と endTime は原則として offset・Z を付けないローカル時刻。ユーザーがタイムゾーンを指定した場合は `--timeZone` に IANA 名を渡す。指定がない場合はサーバーがユーザーのタイムゾーンを解決する。ユーザーが UTC offset 自体を指定した場合は、その指定を使える。

期間の指定がないキーワード検索には `gwscli calendar search_events --help` を確認する。ページ上限までの取得だけで終日空いていると判断せず、必要なページとカレンダーを確認する。

予定作成は参加者への通知を伴い得るため、承認された内容で実行する。

```bash
gwscli calendar create_event --summary 'レビュー' \
  --startTime '2026-11-28T14:00:00' --endTime '2026-11-28T15:00:00' \
  --timeZone Asia/Tokyo --location '会議室A'
```

参加者や通知を設定する場合は `create_event --help` で `--attendees`、`--notificationLevel`、`--addGoogleMeetUrl` を確認する。

## Drive

```bash
gwscli drive list_recent_files --pageSize 10
gwscli drive search_files --query "title contains '報告書'" --pageSize 10 --excludeContentSnippets
gwscli drive search_files --query "parentId = 'FOLDER_ID'" --pageSize 20
gwscli drive get_file_metadata --fileId FILE_ID
gwscli drive download_file_content --fileId FILE_ID --destinationPath ./downloaded.pdf
gwscli drive create_file --title report.pdf --parentId FOLDER_ID \
  --filePath ./report.pdf --contentMimeType application/pdf --disableConversionToGoogleType
```

検索ではファイル名に `title`、直下の親に `parentId` を使う。全文は `fullText contains '語句'`、種類は `mimeType = 'application/pdf'`、配下全体は `'FOLDER_ID' in ancestors`。取得した ID で操作対象を確定する。

Google ドキュメントなどをダウンロードする場合は `--exportMimeType` で目的の形式を指定する。upload は既定で Google 形式へ変換され得る。元形式を保つ場合は `--disableConversionToGoogleType` を指定する。ゴミ箱への移動は `gwscli drive trash_file --fileId FILE_ID`。

## Gmail

```bash
gwscli gmail search_threads --query 'is:unread' --pageSize 10
gwscli gmail search_threads --query 'from:alice@example.com subject:報告書' --pageSize 10
gwscli gmail get_thread --threadId THREAD_ID
gwscli gmail get_message --messageId MESSAGE_ID
gwscli gmail create_draft --to alice@example.com --subject 'ご連絡' --body 'お世話になっております。'
gwscli gmail create_draft --replyToMessageId MESSAGE_ID --body '承知いたしました。'
```

検索結果の ID はスレッド ID。個別メッセージを読む場合は検索結果や `get_thread` からメッセージ ID を取得する。検索結果の抜粋は全メール本文を含まない。返信下書きでは宛先も返却内容で照合する。

送信の承認後に実行する例。

```bash
gwscli gmail send_message --draftId DRAFT_ID
gwscli gmail reply --messageId MESSAGE_ID --body '承知いたしました。'
```

`--body` はプレーンテキスト。整形が必要なら `--htmlBody` に HTML を指定する。`send_message --draftId` は既存下書きをそのまま送信するため、事前に `get_draft --draftId DRAFT_ID` で宛先・本文・添付を確認する。

## Tasks

```bash
gwscli tasks list_task_lists
gwscli tasks list_tasks --filter '{"taskListId":"TASK_LIST_ID"}' --pageSize 20
gwscli tasks create_task --taskListId TASK_LIST_ID --title '資料を確認する' \
  --deadlineDate '2026-11-30' --timeZone Asia/Tokyo
gwscli tasks complete_task --taskId TASK_ID
```

`list_tasks` は既定で未完了のみ。完了済みは `--filter '{"state":"COMPLETED"}'` で指定する。期限は `deadlineDate`、実行予定は `scheduledDate` と必要に応じた `scheduledTime` を使う。日付・時刻を渡すときはユーザーの `timeZone` も渡す。deadlineDate は日付のみで、繰り返しタスクに期限は設定できない。依頼どおり表現できない場合は制約を説明して確認する。
