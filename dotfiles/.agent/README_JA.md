# AI Agent ファイル

English version: [README.md](README.md)

このディレクトリは、ローカル AI CLI agent 関連ファイルの source of truth です。

Agent CLI を内部で呼び出すコードやツールの対応状況は [AGENT_SUPPORT.md](AGENT_SUPPORT.md) にまとめています。対応 Agent を追加・削除する場合は、この matrix も更新してください。

管理対象:

- `codex`
- `claude-code`
- `copilot`
- `cursor-agent`
- `devin`
- `antigravity-cli`
- `hermes`
- `opencode`
- `openclaw`
- `grok`
- `deepseek` (`dsh`)
- `pi`
- `muse`

CLI 本体は可能な範囲で `mise` から導入します。Herdr も `mise` で導入しますが、canonical agent ではなく terminal multiplexer / agent runtime として扱います。Homebrew Cask の `antigravity` でデスクトップ App を、`antigravity-cli` で CLI（`agy`）を導入します。このディレクトリでは prompt、agent 別設定、MCP、hooks、skills、Waza eval suite を管理します。

## 構成

- `AGENTS.md`: 常時読む共通規約。対応する tool home に symlink します。[リポジトリ直下の規約](../../AGENTS.md) は別ファイルで、dotfiles 固有のルールだけを置きます。
- `skills/agent-delegation/` と `skills/agent-work-log/`: 委譲と作業記録の条件付き手順。読む条件は共通規約に置き、local wiki の詳細は大きな作業・長期作業時だけ読みます。
- `apps/`: agent 別の設定ファイル。詳細は [apps/README_JA.md](apps/README_JA.md) にまとめています。
- `hooks/`: `jupytext_sync.sh`、`agent_context_reminder.sh`、`agent_turn_done_notify.sh` などの共通 hook script。詳細は [hooks/README_JA.md](hooks/README_JA.md) にまとめています。
- `skills/`: Codex 互換 agent と Waza で使う共通 skill。階層、由来、各 skill の概要は [skills/README_JA.md](skills/README_JA.md) にまとめています。
- `evals/`: skill ごとの Waza eval suite。詳細は [evals/README_JA.md](evals/README_JA.md) にまとめています。
- `pets/`: packaged Codex pet asset。詳細は [pets/README_JA.md](pets/README_JA.md) にまとめています。
- `sync.sh`: `scripts/setup_agent_files.sh` への wrapper。
- `changes/`: 現在の作業メモ。ユーザー向けドキュメントではありません。

## 同期

`dotfiles/.agent/` 配下を変更したら次を実行します。

```bash
zsh dotfiles/.agent/sync.sh
```

`sync.sh` は `scripts/setup_agent_files.sh` を呼びます。各 tool home への symlink を作り、必要な agent 固有 env file を `~/.config/shell/secrets.env` から生成します。

## DeepSeek Harness / Pi

[DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) の登録IDは `deepseek`、実行コマンドは `dsh` です。[Pi](https://github.com/earendil-works/pi) はどちらも `pi` です。native連携の確認済みバージョンはDSH `0.2.0-rc.2`、Pi `1.1.0`、RTK `0.51.0` です。miseの両定義で固定し、Node.js 24を使います。

```sh
mise install npm:@deepseek-ai/dsh npm:@earendil-works/pi-coding-agent
zsh scripts/setup_agent_files.sh --only deepseek
zsh scripts/setup_agent_files.sh --only pi
```

`--only` は指定した新Agentだけを同期し、他AgentのHOMEは変更しません。省略すると通常の全Agent同期になります。`--dry-run` で事前確認できます。新しい連携ファイルの同名衝突は反映前にエラーで停止します。Pi設定は実ファイルのまま統合し、管理対象のモデル既定値とMCPサーバー定義だけを更新します。`deviceId`、無関係なサーバー、既存extensionは保持します。Piの既定は `openai/gpt-6-luna`、推論強度highです。`/login openai` で **Sign in with ChatGPT** を選んでください。認証情報はrepo外のクライアント所有ファイルに保存します。

共通指示は `~/.dsh/AGENTS.md` と `~/.pi/agent/AGENTS.md` にリンクします。管理skill（ignoreされていない新規作成分を含む）は `scripts/sync_agent_skills.py` で配布し、隠しディレクトリとクライアント同期cacheは除外します。DeepSeekには `dotfiles-<relative-path>` の個別リンク（`/` は `--` に置換）、Piには元の相対パスを保ったリンクを実ディレクトリ内に作ります。管理記録で個人の項目を保護し、変更済み・外部の管理パスとの衝突はエラーにします。別checkoutからの移行は同じGitリポジトリ内に限り、`--migrate-from` の明示が必要です。Piの既存の個人・同期skillは元の場所への参照で保持するため、別途移すまで旧checkoutを残してください。この移行はskillだけを変更し、モデルやhookは変更しません。

両native pluginはrepoの作業context、完了通知、paired `.py` のJupyter同期、成功した標準`write`/`edit`後の日本語lintを追加します。shellや独自toolによる書き込みは編集hookの対象外です。Piは公式RTK extensionを無変更で使い、Bashコマンドを自動変換します。DeepSeekの公開APIは引数変更を認めないため、RTK利用指示を追加します。こちらはモデルが指示に従うことが前提です。権限・sandbox設定は上書きしません。

MCP定義は既存Codexに合わせてDeepWiki、Devin、Figma、Notionを登録し、Playwrightは無効のままにします（DSH patchには追加しません）。Devinはプロセス環境の `DEVIN_API_KEY` を使います。MCP認証はクライアントごとに必要で、設定だけでは他クライアントのOAuth権限を引き継ぎません。Piは `pi mcp login <server>` に対応します。固定したDSH MCP clientにはFigma/Notion向けOAuthログイン機能がありません。

DeepSeekの`web`/`headless` profile設定と認証情報はクライアント所有のまま保持します。同梱の `llm-pi-ai/openai-codex` は公開authorization APIからChatGPTサブスク認証を行えますが、この版のModels画面にはAPI key入力しかありません。native OAuth後に、各profileの `cordis.patch.yml` へ次のモデル選択を設定します。

```yaml
- id: llm-pi-ai
  config:
    providers:
      openai-codex:
        transport: sse
- id: agent-default-model
  config:
    provider: openai-codex
    model: gpt-6-luna
    reasoningEffort: high
```

`transport: sse` は、同梱ライブラリの回答後のWebSocket解放待ち（[upstream報告](https://github.com/deepseek-ai/deepseek-harness/discussions/4190)）を避ける設定です。provider・モデル・認証・native tool実行は変えません。HOMEの連携patchは`web`と`headless`だけに適用し、同期時にその2つのprofileへlocal pluginをリンクします。plugin更新後は起動中のクライアントを再起動してください。

実行は `dsh headless -- "task"` または `pi --print --no-session -- "task"` です。Wazaの `--agent deepseek` / `--agent pi`（`all` も含む）、外部skillレビューの `--review-agent`、`agent-job-scheduler` で両IDを指定できます。DeepSeekは開発者向けプレビュー版です。両Agentは起動ユーザーの権限でツールを実行します。[DeepSeekの安全上の注意](https://github.com/deepseek-ai/deepseek-harness/blob/master/SAFETY.md)と[Piのセキュリティ説明](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/security.md)を参照してください。

## Muse Code

[Muse Code](https://dev.meta.ai/docs/muse-code) の登録ID・実行コマンドは `muse` です。公式installerだけで配布され、`~/.local/bin/muse` のlauncherが毎時自己更新するため、miseでは管理しません。確認済みバージョンは `1.4.24` です。

```sh
mise run muse-setup
zsh scripts/setup_agent_files.sh --only muse
muse login
```

`muse-setup` は公式installerを `MUSE_NO_MODIFY_PATH=1` で実行し、shellのrcファイルを書き換えません（`~/.local/bin` はdotfilesのPATHに含まれます）。同期では、共通指示を `${XDG_CONFIG_HOME:-~/.config}/muse/AGENTS.md`、共通skillを同じ場所の `skills` にリンクします。既存の個人用 `AGENTS.md` があれば上書きせずエラーで停止します。これらが無い場合、Museは `~/.claude/CLAUDE.md` と `~/.claude/skills` を互換fallbackとして読みますが、nativeの場所を置くことで二重読込を避けます。

`settings.json` はMuse自身やSuperset（`managed_hooks_path`）も書き込むため、symlinkにせず実ファイルのまま統合します。更新するのは管理対象のhookとMCPサーバーだけです。他のキー、ユーザーが追加したhook、無関係なMCPサーバーは保持し、`schema_version` が1以外ならエラーで停止します。hookはrepoの作業context（`SessionStart`）、完了通知（`Stop`）、`write_file`/`edit_file`後のpaired `.py` のJupyter同期（`PostToolUse`）を登録します。Jupyter同期が前提にする `tool_input.path` は、ログイン済みの実行で未確認です。日本語lintとRTKの連携はありません。MCPはDeepWiki、Devin、Figmaを `mode: optional` で登録し、接続失敗で実行を止めません。Devinはプロセス環境の `DEVIN_API_KEY` を使い、OAuthは `muse mcp login <server>` で行います。

project側の `AGENTS.md`・skills・hooksは、Museでworkspaceをtrustした後だけ読まれます。非対話実行は `muse exec --disable-approval -- "task"` です。承認promptだけを止め、OS sandboxは有効のまま残します。Wazaの `--agent muse`、外部skillレビューの `--review-agent muse`、`agent-job-scheduler` の `muse` で指定できます。

Metaのデスクトップ版AI agent [Muse for Mac](https://ai.meta.com/muse/download/)（`Muse.app`）は `mise run muse-app-setup` で導入します。CLIのMuse Codeとは別製品で、設定は共有しません。ダウンロードURLは期限付きの署名URLなのでNixでは固定できません。そのため、Sparkleのappcastから最新のdmgを取得し、Meta（Team ID `V9WTTPBFK9`）の署名と公証を確認してから `/Applications` に配置します。導入済みなら何もせず、以後の更新はアプリ自身が行います。macOS 14以上が必要です。

## Herdr

Herdr 本体は `mise` の `github:ogulcancelik/herdr` で導入します。公式 Herdr skill は upstream license と local safety overlay 付きで `skills/herdr/` に vendoring しています。

Herdr の integration installer は各 agent の config home を直接変更します。`sync.sh` はそれらの home をこの repo へ symlink するため、live home に対して installer を実行すると tracked config を直接汚す可能性があります。まず scratch home に生成し、差分を確認してから、必要な生成物だけをこの repo の管理ファイルとして取り込んでください。

```bash
scratch_home="$(mktemp -d)"
mkdir -p "$scratch_home/codex"
CODEX_HOME="$scratch_home/codex" herdr integration install codex
find "$scratch_home" -maxdepth 3 -type f -print
```

他の integration (`claude`, `copilot`, `devin`, `opencode`, `hermes`, `cursor`) も、対象 agent 側の documented config-home 変数を scratch home に向けて確認します。生成物を review した後、意図した変更だけを `dotfiles/.agent/apps/*` に反映し、必要なら `zsh dotfiles/.agent/sync.sh` を再実行してください。

## ファイル対応表

| Source | Destination |
|---|---|
| `AGENTS.md` | `~/.codex/AGENTS.md` |
| `AGENTS.md` | `~/.claude/CLAUDE.md` |
| `AGENTS.md` | `~/.copilot/copilot-instructions.md` |
| `AGENTS.md` | `~/.gemini/config/plugins/dotfiles-agent/rules/AGENTS.md`, `~/.gemini/antigravity-cli/plugins/dotfiles-agent/rules/AGENTS.md` |
| `AGENTS.md` | `~/.cursor/AGENT.md` |
| `AGENTS.md` | `~/.config/opencode/AGENTS.md` |
| `AGENTS.md` | `~/.hermes/AGENTS.md` |
| `AGENTS.md` | `~/.openclaw/workspace/AGENTS.md` |
| `AGENTS.md` | `~/.grok/AGENTS.md` |
| `AGENTS.md` | `~/.dsh/AGENTS.md` |
| `AGENTS.md` | `~/.pi/agent/AGENTS.md` |
| 管理対象skillのディレクトリ | `~/.pi/agent/skills/<relative-path>` |
| `skills/**/SKILL.md` の親ディレクトリ | `~/.dsh/skills/dotfiles-<relative-path>` |
| `../../scripts/agent-run-compact` | `~/.local/bin/agent-run-compact` |
| `apps/claude/settings.json` | `~/.claude/settings.json` |
| `apps/claude/.mcp.json` | `~/.claude/.mcp.json` |
| `apps/copilot/settings.json` | `~/.copilot/settings.json` |
| `apps/copilot/mcp-config.json` | `~/.copilot/mcp-config.json` |
| `apps/codex/config.toml` | `~/.codex/config.toml` |
| `apps/codex/hooks.json` | `~/.codex/hooks.json` |
| `apps/cursor/cli-config.json` | `~/.cursor/cli-config.json` |
| `apps/cursor/hooks.json` | `~/.cursor/hooks.json` |
| `apps/cursor/mcp.json` | `~/.cursor/mcp.json` |
| `apps/devin/config.json` | `~/.config/devin/config.json` |
| `apps/antigravity-cli/read-full-dotfiles-rules.md` | `~/.gemini/config/rules/read-full-dotfiles-rules.md` |
| `apps/antigravity-cli/settings.json` | `~/.gemini/antigravity-cli/settings.json` |
| `apps/antigravity-cli/plugins/dotfiles-agent/plugin.json` | `~/.gemini/config/plugins/dotfiles-agent/plugin.json`, `~/.gemini/antigravity-cli/plugins/dotfiles-agent/plugin.json` |
| `apps/antigravity-cli/plugins/dotfiles-agent/mcp_config.json` | `~/.gemini/config/plugins/dotfiles-agent/mcp_config.json`, `~/.gemini/antigravity-cli/plugins/dotfiles-agent/mcp_config.json` |
| `apps/antigravity-cli/plugins/dotfiles-agent/hooks.json` | `~/.gemini/config/plugins/dotfiles-agent/hooks.json`, `~/.gemini/antigravity-cli/plugins/dotfiles-agent/hooks.json` |
| `apps/hermes-agent/config.yaml` | `~/.hermes/config.yaml` |
| `apps/opencode/opencode.json` | `~/.config/opencode/opencode.json` |
| `apps/opencode/plugins/` | `~/.config/opencode/plugins/` |
| `apps/openclaw/openclaw.json` | `~/.openclaw/openclaw.json` |
| `apps/grok/config.toml` | `~/.grok/config.toml` |

`skills/` は各対応 agent の home に symlink します。Antigravity の App と CLI は `~/.gemini/config/plugins/dotfiles-agent/skills` を参照します。従来の CLI 用リンクも維持します。OpenClaw では `~/.openclaw/workspace/skills` に symlink します。Hermes も共有 skill の配置先を分けます。`~/.hermes/skills` は Hermes が所有する実ディレクトリのまま残し、bundled skill の同期、`.bundled_manifest`、hub、curator の書き込みをそこに集めます。共有 tree は `~/.hermes/dotfiles-skills` に symlink し、managed `config.yaml` の `skills.external_dirs` から読み込みます。Hermes はこの external tree を外部所有として扱いますが、ユーザー指示による `skill_manage` の編集は repository に書き込まれます。共通 hook は `~/.claude/hooks/`、`~/.codex/hooks/`、`~/.copilot/hooks/`、`~/.cursor/hooks/`、`~/.config/devin/hooks/`、`~/.gemini/antigravity-cli/hooks/`、`~/.config/opencode/hooks/`、`~/.hermes/agent-hooks/` に symlink します。

Hermes では `apps/hermes-agent/agent-hooks/` のファイルも `~/.hermes/agent-hooks/` に symlink します。

`agent_context_reminder.sh` は、Claude Code、Codex、Copilot、Cursor、Devin、Antigravity CLI、Hermes の session / prompt 系 hook で同じリポジトリ向け reminder を注入します。opencode は Claude 型の prompt hook ではなく plugin event 方式のため、plugin 経由で compaction context に同じ hook 出力を入れます。OpenClaw は bundled internal hook の `bootstrap-extra-files` で、managed workspace の `AGENTS.md` を bootstrap context として読みます。

`agent_turn_done_notify.sh` は、Claude Code、Copilot、Cursor、Devin、Antigravity CLI、Hermes、opencode の対応する turn 完了イベントに登録します。Claude Code の完了通知は `Stop` hook を使います。`Notification` は権限要求または入力 idle 通知用です。Codex は native の `notify` 設定を使い続け、同じ共有 hook も再利用できるように `~/.codex/hooks/` へ symlink します。

## Ignore と secrets

project-level の除外は agent の機能に合わせて分けています。

- Cursor は repo root の `.cursorignore` を使います。実体は `apps/cursor/.cursorignore` です。
- Copilot は `respectGitignore` により `.gitignore` を使います。
- Devin は `respect_gitignore` と `apps/devin/config.json` の permission deny を使います。
- Codex、Claude、Antigravity CLI、opencode、Cursor、Devin、Hermes はそれぞれ app config 側で ignore または permission rule を持ちます。OpenClaw は workspace、skills、bootstrap hook、`mcp.servers` を共通設定に寄せています。ファイル単位の secret deny は、既存の共通 shell hook と OpenClaw の hook/policy 面が直接互換ではないため、現時点では移植していません。

secret はこのディレクトリには置かず、`~/.config/shell/secrets.env` に置きます。`sync.sh` は現在 `DEVIN_API_KEY` を次のファイルへ書き出します。

- `~/.gemini/antigravity-cli/.env`
- `~/.hermes/.env`

Waza の model suite は `copilot-sdk` executor を使うため、`GITHUB_TOKEN` が必要です。

## Jupyter Notebook

AI tool は `.ipynb` ではなく、ペアリングされた `.py` を編集します。対応する file edit 後に `hooks/jupytext_sync.sh` が実行され、ペアリング済み notebook を同期します。

新規 notebook をペアリングする場合:

```bash
jupytext --set-formats ipynb,py:percent notebook.py
```

## Waza

Waza は Nix の CLI package set に `dotfiles.waza` として含めています。

よく使うコマンド:

```bash
mise run waza-check
mise run waza-eval
mise run waza-eval-all
mise run waza-eval-model -- --allow
mise run waza-eval-model -- --agent all --dry-run
mise run waza-dashboard
```

model eval task を特定の CLI agent で実行する場合:

```bash
mise run waza-eval-model -- --agent codex --allow
mise run waza-eval-model -- --agent claude --allow
mise run waza-eval-model -- --agent antigravity --allow
mise run waza-eval-model -- --agent copilot --allow
mise run waza-eval-model -- --agent devin --allow
mise run waza-eval-model -- --agent cursor --allow
mise run waza-eval-model -- --agent opencode --allow
mise run waza-eval-model -- --agent hermes --allow
mise run waza-eval-model -- --agent openclaw --allow
mise run waza-eval-model -- --agent grok --allow
mise run waza-eval-model -- --agent deepseek --allow
mise run waza-eval-model -- --agent pi --allow
```

AI CLI を起動せず対象 suite だけ確認する場合は `--dry-run` を使います。結果は `.waza-results/` に出力します。

## 外部 skill upstream

他人の skill を vendoring している場合は `skills/upstreams.json` で管理します。この manifest には upstream の GitHub repository(public gist を含む)、branch、固定 commit、local path、local tree hash を記録します。

よく使うコマンド:

```bash
python3 scripts/agent_skill_upstreams.py check
python3 scripts/agent_skill_upstreams.py updates
python3 scripts/agent_skill_upstreams.py update
mise run agent-skill-update
```

`update` は、デフォルトで登録済み upstream すべての最新 branch head を対象にします。review prompt を生成して選択した Agent を実行し、review report を `work/skill-upstream-reviews/` に保存します。全 report が Critical / High finding なしで `update recommendation: approve` の場合だけ更新を適用します。

```bash
python3 scripts/agent_skill_upstreams.py update --dry-run
python3 scripts/agent_skill_upstreams.py update --review-agent antigravity-cli
python3 scripts/agent_skill_upstreams.py update --review-agent claude-code
python3 scripts/agent_skill_upstreams.py update --id superpowers --commit <40-char-sha>
```

review agent の default は `codex` です。選択できる agent は `codex`、`claude-code`、`antigravity-cli`、`copilot`、`cursor-agent`、`devin`、`hermes`、`opencode`、`openclaw`、`grok`、`deepseek`、`pi`、`muse` です。既定の review prompt は日本語で、`skills/review-prompts/skill-upstream-security.md` に置いています。別 prompt を使う場合は `--review-prompt <path>` を指定します。`update recommendation` などの report key は updater が読むため英語のままにしてください。

手動 review 用に、低レベルコマンドも残しています。

```bash
python3 scripts/agent_skill_upstreams.py security-prompt \
  --id superpowers \
  --review-agent codex \
  --commit <40-char-sha>
```

```bash
python3 scripts/agent_skill_upstreams.py apply-update \
  --id superpowers \
  --commit <40-char-sha> \
  --review-agent codex \
  --review-report dotfiles/.agent/work/<review-report>.md \
  --security-reviewed
```

更新コマンドは vendored files、固定 commit、local tree hash、security review metadata を manifest に反映します。
