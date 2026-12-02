---
name: google-workspace
description: "Use the official gwscli to work with Gmail, Calendar, Drive, Docs, Sheets, and Google Contacts from Hermes."
version: 2.0.0
author: Nous Research
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Google, Gmail, Calendar, Drive, Sheets, Docs, Contacts, Email, OAuth]
    homepage: https://github.com/NousResearch/hermes-agent
    related_skills: [himalaya]
---

# Google Workspace

Run the official `gwscli` executable for agent requests. Use `gwscli version` and `gwscli auth status` to check the installation and account. Use `gwscli <service> --help` to find actions. Each action exposes its arguments with `--help` and its JSON response structure with `--schema`.

## Account setup

When an account needs authorization, direct the user to the [official CLI setup guide](https://developers.google.com/workspace/guides/workspace-cli). The user registers a desktop AI-agent OAuth client in their own terminal with `gwscli auth setup` and completes sign-in in their browser. Keep client secrets, tokens, and redirect URLs out of chat.

Check the requested permissions with `gwscli auth login --print-scope-only` followed by the action or bundle. For Calendar event reads, the user can run `gwscli auth login calendar list_events`. For read-only Drive access, the user can run `gwscli auth login drive --bundle=readonly`. With version 1.0.6.1026726559, this grant worked for `drive list_shared_drives`, while `drive list_recent_files` returned `no valid cached token found`. Action-specific sign-in for recent files also requests `drive.file`, which permits edits to eligible files. Explain that permission and let the user decide whether to grant it.

## Read Workspace data

```bash
gwscli gmail search_threads --query 'is:unread' --pageSize 10
gwscli gmail get_thread --threadId THREAD_ID
gwscli calendar list_events --calendarId primary --pageSize 10
gwscli drive search_files --query "title contains 'budget'" --excludeContentSnippets
gwscli docs read_doc --documentId DOCUMENT_ID
gwscli sheets get_values --spreadsheetId SPREADSHEET_ID --range 'Sheet1!A1:D10'
gwscli people search_contacts --query 'Alex'
```

Gmail searches return threads. Use message IDs within a thread for message-level actions. Follow the next page token even if a page has no visible threads. Report any counts and reasons in `omittedContent.omittedReasonCounts` as lower bounds. Some messages are filtered before search and never counted.

For a relative day, resolve the requested day in the user's timezone and pass the local day boundaries as `--startTime` and `--endTime`. If the user names a timezone, pass its IANA name with `--timeZone`. Follow pagination within the requested scope before reporting a total or a free time slot.

Use [Gmail search syntax](references/gmail-search-syntax.md) for complex queries and the [daily brief procedure](references/daily-brief.md) for meeting preparation and morning summaries.

## Changes and approvals

Confirm the account, target, and intended change with the user before sending mail, creating or deleting events, moving files to Trash, or editing Docs or Sheets. Return a requested email composition in chat. Use `gmail create_draft` when the user wants a draft saved in Gmail. For approved edits, inspect the live arguments for `docs update_doc` or `sheets update_values`. If the CLI requests human confirmation, give the user the approval instructions and wait. Verify the result before reporting success.

## Limits and existing scripts

- The current Drive commands can inspect permissions and request access. Granting a sharing permission and permanently deleting a file have no equivalent action. Moving a file to Trash changes the requested outcome.
- Contact search requires a project enrolled in the People API Developer Preview. The CLI offers contact search, without an equivalent to the wrapper's contact-list operation.
- Docs and Sheets have no standalone create actions. Check `drive create_file --help` for supported creation options. Verify any requested initial text, tab names or other content before promising the same result.

If an operation is unavailable, tell the user which part cannot be completed. Do not retry with a Python client, the community CLI, or a direct REST call. The scripts in `scripts/` remain available to existing direct callers with their original arguments, authentication and JSON formats. Their output contracts do not apply to `gwscli`.
