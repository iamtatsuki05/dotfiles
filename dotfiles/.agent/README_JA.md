# AI エージェントの設定ファイル

[<img src="../../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../../README_JA.md) / [文書一覧](../../docs/README_JA.md) · [English](README.md)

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

CLI 本体は可能な限り `mise` で導入します。Herdr も `mise` で導入しますが、役割はターミナル多重化とエージェントの実行環境の提供です。管理対象のエージェントには数えません。

Homebrew Cask の `antigravity` はデスクトップアプリ、`antigravity-cli` は CLI（`agy`）の導入に使います。
このディレクトリの管理対象は、プロンプト、エージェント別の設定、MCP、フック、スキル、Waza の評価一式です。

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

[DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) は登録 ID に `deepseek`、実行コマンドに `dsh` を使います。[Pi](https://github.com/earendil-works/pi) はどちらも `pi` です。

動作を確認した組み合わせは DSH `0.2.0-rc.2`、Pi `1.10.0`、RTK `0.51.0` です。mise の両定義でバージョンを固定し、Node.js 24 を使います。

```sh
mise install npm:@deepseek-ai/dsh npm:@earendil-works/pi-coding-agent
zsh scripts/setup_agent_files.sh --only deepseek
zsh scripts/setup_agent_files.sh --only pi
```

`--only` で対象を指定すると、ほかのエージェントのホームには変更を加えません。省略時は全エージェントが対象です。実行前の確認には `--dry-run` を使ってください。新しい連携ファイルの名前が既存ファイルと衝突した場合は、反映前に停止します。

**Pi の設定と認証**

Pi の設定ファイルは実ファイルとして維持します。同期で更新するのはモデルの既定値と MCP サーバーの管理項目だけです。`deviceId`、ほかのサーバー、既存の拡張機能は保持します。

既定のモデルは `openai/gpt-6-luna`、推論強度は high です。`/login openai` から **Sign in with ChatGPT** を選んでください。認証情報はリポジトリの外でクライアントが管理します。

**共通指示とスキル**

共通指示のリンク先は `~/.dsh/AGENTS.md` と `~/.pi/agent/AGENTS.md` です。`scripts/sync_agent_skills.py` は Git の除外対象でない新規作成分も配布し、隠しディレクトリとクライアントの同期キャッシュを除外します。

- **DeepSeek** は `dotfiles-<relative-path>` の個別リンクを使います。パスの `/` は `--` に置き換えます。
- **Pi** は実ディレクトリ内にリンクを作成し、元の相対パスを保持します。

管理記録で個人の項目を保護し、変更済みのパスや外部管理のパスと衝突したら停止します。別の作業ツリーからの移行には、同じ Git リポジトリ内での `--migrate-from` の明示が必要です。移行するのはスキルだけで、モデルやフックは変更しません。

> [!IMPORTANT]
> Pi では既存の個人用スキルと同期スキルを元の場所への参照で保持します。これらを別途移すまでは、元の作業ツリーを残してください。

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

`muse-setup` は公式インストーラーを `MUSE_NO_MODIFY_PATH=1` で実行し、シェルの起動ファイルを変更しません。`~/.local/bin` は dotfiles の PATH に含まれています。

同期時には、共通指示を `${XDG_CONFIG_HOME:-~/.config}/muse/AGENTS.md`、共通スキルを同じ場所の `skills` にリンクします。既存の個人用 `AGENTS.md` がある場合は適用前に停止するため、上書きされません。

Muse は独自の設定がないときに `~/.claude/CLAUDE.md` と `~/.claude/skills` を読み込みます。Muse 用の場所にも設定を置くのは、同じ内容の二重読み込みを防ぐためです。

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

### 共通の指示

[`AGENTS.md`](AGENTS.md) のリンク先はクライアントによって異なります。

- **Codex** · `~/.codex/AGENTS.md`
- **Claude Code** · `~/.claude/CLAUDE.md`
- **Copilot** · `~/.copilot/copilot-instructions.md`
- **Antigravity** · `~/.gemini/config/plugins/dotfiles-agent/rules/AGENTS.md`, `~/.gemini/antigravity-cli/plugins/dotfiles-agent/rules/AGENTS.md`
- **Cursor** · `~/.cursor/AGENT.md`
- **OpenCode** · `~/.config/opencode/AGENTS.md`
- **Hermes** · `~/.hermes/AGENTS.md`
- **OpenClaw** · `~/.openclaw/workspace/AGENTS.md`
- **Grok** · `~/.grok/AGENTS.md`
- **DeepSeek Harness** · `~/.dsh/AGENTS.md`
- **Pi** · `~/.pi/agent/AGENTS.md`

### スキルと補助コマンド

- 管理対象skillのディレクトリ → `~/.pi/agent/skills/<relative-path>`
- `skills/**/SKILL.md` の親ディレクトリ → `~/.dsh/skills/dotfiles-<relative-path>`
- [`../../scripts/agent-run-compact`](../../scripts/agent-run-compact) → `~/.local/bin/agent-run-compact`

### クライアントの設定

- [`apps/claude/settings.json`](apps/claude/settings.json) → `~/.claude/settings.json`
- [`apps/claude/.mcp.json`](apps/claude/.mcp.json) → `~/.claude/.mcp.json`
- [`apps/copilot/settings.json`](apps/copilot/settings.json) → `~/.copilot/settings.json`
- [`apps/copilot/mcp-config.json`](apps/copilot/mcp-config.json) → `~/.copilot/mcp-config.json`
- [`apps/codex/config.toml`](apps/codex/config.toml) → `~/.codex/config.toml`
- [`apps/codex/hooks.json`](apps/codex/hooks.json) → `~/.codex/hooks.json`
- [`apps/cursor/cli-config.json`](apps/cursor/cli-config.json) → `~/.cursor/cli-config.json`
- [`apps/cursor/hooks.json`](apps/cursor/hooks.json) → `~/.cursor/hooks.json`
- [`apps/cursor/mcp.json`](apps/cursor/mcp.json) → `~/.cursor/mcp.json`
- [`apps/devin/config.json`](apps/devin/config.json) → `~/.config/devin/config.json`
- [`apps/antigravity-cli/read-full-dotfiles-rules.md`](apps/antigravity-cli/read-full-dotfiles-rules.md) → `~/.gemini/config/rules/read-full-dotfiles-rules.md`
- [`apps/antigravity-cli/settings.json`](apps/antigravity-cli/settings.json) → `~/.gemini/antigravity-cli/settings.json`
- [`apps/antigravity-cli/plugins/dotfiles-agent/plugin.json`](apps/antigravity-cli/plugins/dotfiles-agent/plugin.json) → `~/.gemini/config/plugins/dotfiles-agent/plugin.json`, `~/.gemini/antigravity-cli/plugins/dotfiles-agent/plugin.json`
- [`apps/antigravity-cli/plugins/dotfiles-agent/mcp_config.json`](apps/antigravity-cli/plugins/dotfiles-agent/mcp_config.json) → `~/.gemini/config/plugins/dotfiles-agent/mcp_config.json`, `~/.gemini/antigravity-cli/plugins/dotfiles-agent/mcp_config.json`
- [`apps/antigravity-cli/plugins/dotfiles-agent/hooks.json`](apps/antigravity-cli/plugins/dotfiles-agent/hooks.json) → `~/.gemini/config/plugins/dotfiles-agent/hooks.json`, `~/.gemini/antigravity-cli/plugins/dotfiles-agent/hooks.json`
- [`apps/hermes-agent/config.yaml`](apps/hermes-agent/config.yaml) → `~/.hermes/config.yaml`
- [`apps/opencode/opencode.json`](apps/opencode/opencode.json) → `~/.config/opencode/opencode.json`
- [`apps/opencode/plugins/`](apps/opencode/plugins/) → `~/.config/opencode/plugins/`
- [`apps/openclaw/openclaw.json`](apps/openclaw/openclaw.json) → `~/.openclaw/openclaw.json`
- [`apps/grok/config.toml`](apps/grok/config.toml) → `~/.grok/config.toml`

### スキルとフックのリンク先

`skills/` は対応する各エージェントのホームにリンクします。

- **Antigravity** の App と CLI は `~/.gemini/config/plugins/dotfiles-agent/skills` を参照し、従来の CLI 用リンクも維持します。
- **OpenClaw** のリンク先は `~/.openclaw/workspace/skills` です。
- **Hermes** では `~/.hermes/skills` を実ディレクトリのまま残します。組み込みスキルの同期、`.bundled_manifest`、hub、curator の書き込み先はここです。

Hermes の共有スキルは `~/.hermes/dotfiles-skills` にリンクし、管理対象の `config.yaml` の `skills.external_dirs` から読み込みます。Hermes はこのディレクトリを外部所有として扱いますが、ユーザー指示による `skill_manage` の編集はリポジトリに反映されます。

共通フックは次のディレクトリにリンクします。

- `~/.claude/hooks/`、`~/.codex/hooks/`、`~/.copilot/hooks/`
- `~/.cursor/hooks/`、`~/.config/devin/hooks/`、`~/.gemini/antigravity-cli/hooks/`
- `~/.config/opencode/hooks/`、`~/.hermes/agent-hooks/`

Hermes では `apps/hermes-agent/agent-hooks/` のファイルも `~/.hermes/agent-hooks/` に symlink します。

`agent_context_reminder.sh` は、Claude Code、Codex、Copilot、Cursor、Devin、Antigravity CLI、Hermes のセッション開始時やプロンプト処理時に、同じリポジトリ向けの注意事項を伝えます。

- **OpenCode** はプラグインのイベントを通じて、コンテキストの圧縮時に同じフックの出力を取り込みます。
- **OpenClaw** の起動時に管理対象ワークスペースの `AGENTS.md` を読み込むのは、組み込みフックの `bootstrap-extra-files` です。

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

AI ツールの編集対象はペアリングされた `.py` です。`.ipynb` を直接編集しないでください。対応するファイルの編集後に `hooks/jupytext_sync.sh` が実行され、ノートブックが同期されます。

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

`update` の既定の対象は、登録された全配布元の各ブランチの最新コミットです。
レビュープロンプトを生成して指定のエージェントを起動し、結果を `work/skill-upstream-reviews/` に保存します。

全レポートが次の条件を両方とも満たした場合に限り、更新を適用します。

- Critical または High の指摘がない。
- 推奨結果が `update recommendation: approve` になっている。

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
