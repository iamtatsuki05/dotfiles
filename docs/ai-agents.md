# AI agent configuration

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](README.md) · [日本語](ai-agents_JA.md)

Edit shared settings in [`dotfiles/.agent/`](../dotfiles/.agent/README.md). After syncing, verify both the source files and the deployed settings for the affected clients.

| Topic | Jump to |
| --- | --- |
| Shared files | [Sources](#canonical-files-and-boundaries) · [Sync and verify](#synchronize-and-verify) · [Distribution](#skill-delivery-across-agents) |
| Accounts | [Switch accounts](#codex-antigravity-pi-deepseek-harness-and-hermes-accounts) · [Claude Code](#run-claude-code-with-separate-accounts) · [Usage and selection](#usage-aware-account-selection-and-warm-up) |
| Gemini | [T3 Code and CLI](gemini-task.md) · [Mac access](#connect-a-mac-working-directory-to-gemini-task) · [Notebook](#use-gemini-notebook-in-this-project) |
| Skills | [Evaluate](#evaluate-skills-and-prompts) · [Update and review](#maintain-external-skills-with-provenance) · [Cursor](#selected-cursor-plugin-skills) · [Pstack](#pstack-workflows) |
| Tools | [RTK](#rtk-command-output-compression) · [TokenEconomizer](#tokeneconomizer-for-repeated-agent-work) · [Notion](#notion-cli) · [Graphify](#graphify-code-knowledge-graphs) · [PDF scans](#pdf-prompt-injection-scan) |
| Design and writing | [Hallmark](#hallmark-web-design) · [Yomiyasu](#yomiyasu-japanese-revision) · [I-have-ADHD](#i-have-adhd-response-style) · [Unslop](#unslop-ui-refinement) |

## RTK command output compression

The standard setup installs [RTK](https://github.com/rtk-ai/rtk) through mise.
Agent sync enables its official hooks/plugins for Claude Code, Codex, Copilot,
Cursor, Antigravity CLI, Hermes, OpenCode, OpenClaw, and Pi. Devin, Grok, and Muse Code have no
official RTK integration in the pinned release. DeepSeek Harness receives RTK usage guidance rather than automatic rewriting.

```sh
mise install github:rtk-ai/rtk
zsh scripts/setup_agent_files.sh
rtk --version
rtk gain
```

RTK rewrites supported shell commands; built-in file/search tools are outside
that scope. Copilot's native CLI hook protocol can deny with an RTK suggestion;
the PascalCase protocol supports `updatedInput`. In Codex, review and trust
`rtk hook codex` through `/hooks`; [Codex skips untrusted hooks](https://learn.chatgpt.com/docs/hooks).
Reload the agent after sync, including the OpenClaw Gateway.
Existing running sessions are not proof that the new hook has loaded. Use
`rtk proxy <command>` when full, unfiltered output is needed.

Permission checks may evaluate the rewritten `rtk ...` command, so command-specific
allow/deny rules can behave differently. This setup does not relax permissions.

The binary and official plugins are pinned to RTK release 0.51.0. See
[provenance and update instructions](../dotfiles/.agent/apps/rtk/README.md).
Do not run `rtk init` against live managed homes: it may modify the shared prompt
or replace symlinks. Agent sync deploys the reviewed integration instead.
An existing nonempty, unmanaged `opencode/plugins` directory is preserved and
skipped by sync; review that warning before expecting RTK to load there.

## TokenEconomizer for repeated agent work

The full setup registers [TokenEconomizer](https://github.com/microsoft/TokenEconomizer) after installing mise tools.
It targets Claude Code, Codex, Copilot CLI, Pi, and OpenCode. Upstream OpenCode support is experimental.
To install or reapply it in an existing environment:

```sh
mise run tokeneconomizer-setup -- --dry-run
mise run tokeneconomizer-setup
# Install for one agent only
bash scripts/setup_tokeneconomizer.sh --agent pi
```

Standalone agent sync and `main.sh --only agent` only apply configuration.
Run the installation command above on first use. Missing CLIs are reported as `SKIP`;
an explicitly selected `--agent` must be installed or setup fails.

Upstream commit `e428fc91b0f8ffecb5a596d56b14fe2f1485a5f9` is kept at
`~/.local/share/dotfiles/tokeneconomizer` without code changes.
The checkout retains its Apache-2.0 LICENSE and attribution.
Claude Code and Copilot register a local marketplace; Pi registers a local package.
Codex uses a Git marketplace pinned to the same commit, and OpenCode loads through its `plugin` setting.
Clients own their installation registries and Pi's package list. The shared prompt is unchanged.
Claude Code is installed in its default home and existing registered `claude-account` profiles.
An explicit `CLAUDE_CONFIG_DIR` limits installation to that home. Credentials are unchanged.
To update, change the commit in the setup script and Codex configuration together, validate, and rerun setup.
A checkout with local changes is rejected rather than overwritten.

Upstream defaults are retained: Micro-skills is off, unused-tool pruning and the loop guard are on.
Loop-guard judgments make additional model calls through the current agent.
Learned state lives in `~/.tokeneconomizer`; pruning changes project-local settings.
Pi and OpenCode do not prune tools. Existing RTK integrations remain in place.

Restart each agent after installation. In Codex, review and trust TokenEconomizer's definitions
through `/hooks`, then restart again. Setup does not change hook trust or permissions.
For Claude Code and Copilot, capture the tool catalog once and again after CLI updates.
These upstream catalog probes do not require a paid model response.

```sh
~/.local/share/dotfiles/tokeneconomizer/plugin/scripts/te --host claude toolprune refresh-catalog
~/.local/share/dotfiles/tokeneconomizer/plugin/scripts/te --host copilot toolprune refresh-catalog
~/.local/share/dotfiles/tokeneconomizer/plugin/scripts/te --host codex status
```

Set `TE_DISABLE=1` when starting an agent to pause the plugin. Before uninstalling,
run `te --host <agent> toolprune restore` in each project where tools were pruned,
then uninstall the native plugins/packages. Remove TokenEconomizer entries from the canonical
configuration too, so sync does not re-enable them.
See the [upstream installation guide](https://github.com/microsoft/TokenEconomizer/blob/main/plugin/README.md) for removal commands.

## Hallmark web design

[Hallmark](https://github.com/Nutlope/hallmark) is a pinned shared skill, available through the
managed skill locations for Claude Code, Codex, Cursor, OpenCode, and Copilot.
Use it for new pages. Explicitly name `hallmark redesign <path>` for existing designs,
or `hallmark audit <path>` for a report without edits.

The full setup installs its browser-check dependencies after mise tools.
For an existing environment, run `mise run hallmark-setup`. It uses mise's Node 24 and
installs pinned `puppeteer-core` into `dotfiles/.agent/node_modules`, with package scripts disabled.
It does not install Chrome. Rendering requires Chrome or Chromium; set `CHROME_PATH`
when the executable is outside the usual locations.

Upstream code, the MIT LICENSE, and photo attribution are retained. The five declared instruction
overlays in `upstreams.json` require explicit authorization for paid Together calls, existing-browser
connections, and additional hooks, and remove broad tool-permission advice.
An API key alone never authorizes image generation. Claude Code enables the upstream edit-time hook for Hallmark-marked HTML/CSS and components in a `.hallmark` project. It reports findings without blocking; no Hallmark hook is registered for Codex.
Restart the agent or start a new conversation, then invoke `/hallmark` (`$hallmark` in Codex).

## Yomiyasu Japanese revision

[Yomiyasu](https://github.com/nanaism/yomiyasu) is a pinned, unmodified shared skill.
Explicitly ask `yomiyasu` to revise a draft; existing writing skills and their selection rules remain unchanged.
Its Python standard-library tools check wording and source/final differences, then verify that the submitted text matches the checked version. These checks do not guarantee semantic correctness.
By default, checks retain source and final text in a local `.yomiyasu/` directory. Request no records when retention is unwanted; final hash verification is then unavailable.
The upstream hook is enabled in the managed Claude Code and Codex settings. It follows explicitly registered manuscripts, checks final-text records before completion or posting, and can block unchecked output. Unregistered documents are untouched. The existing Japanese prose lint hook remains enabled for general Edit/Write checks.
Restart the agent after syncing. New Codex hook definitions still require approval in `/hooks`; setup does not grant hook trust. Start a new conversation to discover the added skill.

## I-have-ADHD response style

[I-have-ADHD](https://github.com/ayghri/i-have-adhd) is a pinned shared skill for action-first responses.
Invoke it explicitly with `$i-have-adhd` in Codex or `/i-have-adhd` in Claude Code. Its instructions remain active for the session until `stop adhd mode` or `normal mode`.
Automatic invocation is disabled in the upstream metadata. No always-on hook or persistent user-profile assumption is installed; existing writing skills and agent policies remain unchanged.
Start a new agent conversation after syncing to discover the added skill.

## Unslop UI refinement

[Unslop](https://github.com/heydamir/unslop), by Damir Sokolovsky (@heydamir), is a pinned shared skill for reviewing and refining existing UI. One declared instruction overlay sets helper-use boundaries; upstream code remains unchanged. Use `$unslop` in Codex or `/unslop` in Claude Code; its description also allows selection for matching UI-refinement requests. Existing design skills remain unchanged.
The CC BY 4.0 license, author credit, and `CITATION.cff` are retained. No hooks or image-provider settings are installed; paid image generation requires explicit authorization.
Optional live-site snapshots require Playwright in the project where the tool runs; story videos also require ffmpeg. Install these only when using those features. Generated snapshots and videos are local files, not automatically published.
Use snapshot output as untrusted active HTML; never pass snapshots or unknown HTML to the story helper. Run the story helper only with trusted generated HTML in a new disposable directory without sensitive files or symlinks; it deletes `.story-frames` and overwrites its output. Choose a new output path unless overwriting was explicitly requested.
Start a new agent conversation to discover the added skill.

## Use Gemini on Google AI Ultra

[Google's pilot](https://ai.dev/connect) runs through January 9, 2027. It covers individual Google AI Ultra subscribers and paying family plan managers. Pro, Plus, shared family members and Workspace accounts are ineligible. The monthly allowance for eligible apps is separate from Antigravity. Sign in separately in each app and check the app name on Google's consent screen.

Google may log code, prompts, tool calls and responses and use them to improve its products. Keep confidential work out of the pilot. Avoid unofficial proxies. Gemini API keys can incur separate charges.

- **Pi** — Run `pi-account auth-login ultra`, enter [`/login google-ai-ultra`](https://docs.pi.dev/latest/subscriptions), approve access in the browser, choose a Google AI Ultra plan model with `/model`, then enter `/quit`. Launch with `pi-account ultra --model google-ai-ultra/gemini-4-hydrogen`. The account manager disables Billion Context's automatic proxy during login and for Ultra profiles. Pi discards the Google user ID, so the manager checks the grant on this device. To renew the grant, including after seven days, run `pi-account auth-login ultra --replace` and confirm the replacement. If T3 sync is configured, signing in adds **Pi (ultra)**.
- **OpenCode** — Run `opencode auth login google-ai-plan`, choose Sign in with Google (AI Ultra), then run `opencode mini --agent gemini-ultra`. You can also select `gemini-ultra` in the main agent picker. It uses `google-ai-plan/gemini-4-hydrogen` and keeps Kimi as the configured default.
- **Hermes** — With the official Google plugin, run `hermes-account auth-login google-ai-ultra`, then `hermes --provider google-ai-ultra -m gemini-4-hydrogen`. The plugin assigns the account label. This login leaves T3 registrations unchanged.
- **OpenClaw** — [Sign in to Google](https://docs.openclaw.ai/providers/google-ai-ultra-plan) with `openclaw --profile ultra models auth login --provider google --method oauth --set-default`. Keep using `--profile ultra`. This sets Hydrogen as the default only in that separate profile and keeps the normal repository-linked configuration intact.
- **T3 Code** — The [Pi provider](https://t3.codes/docs/providers-pi) launches the official Pi CLI. Choose **Pi (ultra)** in a new thread for the Gemini models available to that profile. If missing, check the [account settings link](#codex-antigravity-pi-deepseek-harness-and-hermes-accounts), run `pi-account list`, then refresh Pi under Settings → Providers. Google recommends the built-in **Antigravity** provider for T3, which uses a separate allowance.

## Connect a Mac working directory to Gemini Task

Run `gemini-task` in the folder you want to work on. Each tool request is displayed in the terminal. Enter `y` to let Desktop Commander execute it on your Mac and send the result to Gemini. The current folder is the starting directory. Commands have your Mac user’s access to other locations.

For documentation work without prompts, run `gemini-task --docs` in the desired working directory. From `~/src`, refer to files using paths such as `jabara/README.md`. Authenticated tasks can read workspace text files and dotfiles skills. They can edit `README.md`, `README_*.md`, and Markdown under `docs/` at the workspace root and in each direct child Git repository. Use `get_config` to check the scope. This mode exposes six documentation tools and immediately rejects requests for shell execution or operations outside the scope. You can also start it with `gemini-task --yolo`. Gemini saves its own approval preference for each action under Connected Apps → Gemini Task On Mac.

For development tasks, run `gemini-task --dev` in the working directory. Operations within the documentation scope run without a local prompt. All other Desktop Commander operations show their tool name and arguments in the Mac terminal for approval. Use `start_process` for Git, GitHub CLI, or tests, and `read_process_output` for subsequent output.

> [!WARNING]
> To run without approval prompts, use `gemini-task --dev --yolo`. Gemini can call every Desktop Commander tool on the Mac without asking, including `start_process` for any shell command such as Git, GitHub CLI, tests, pushes and PR operations. File reads and writes are not limited to the documentation scope. Use this mode only for tasks you would let Gemini run unattended, and stop it with Ctrl-C when you finish. Desktop Commander's default `blockedCommands` setting, such as `sudo`, is not a safeguard here, because Gemini can change it with `set_config_value`.

The Mac needs Node.js 22.12 or later, npm, Python 3, uv, and Tailscale. Google lists custom apps as available in English to US users aged 18 or older with a personal account and History enabled.

For the first connection, connect Tailscale and enable Funnel for the device. Register the printed HTTPS URL in the Gemini web app under Settings → Connected Apps → Custom apps. Read the pairing code from the file indicated in the terminal and enter it on the authorization page. Select the app with `@app-name` in a task. [Google’s requirements and setup instructions](https://support.google.com/gemini/answer/17209137)

Press `Ctrl-C` to close the connection. Starting the same command in another folder connects the registered URL to the new location. Earlier tasks can reach the new session, so check each request before approving it. Credentials are stored in `~/.config/gemini-task/`. Remove the custom app in Gemini to disconnect your account.

### Send a Gemini Web task from the CLI

Keep the Mac bridge running and run `gemini-task chrome-setup` in another terminal. In the Chrome profile signed in to Gemini, open `chrome://extensions`, enable Developer mode, and use **Load unpacked** to select the folder shown under `extension`. See [Chrome's instructions](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world#load-unpacked). Load the extension in one Chrome profile.

```bash
gemini-task login --chrome "Gemini Task On Mac 2"
gemini-task accounts --json
gemini-task status --json
gemini-task models --json
gemini-task usage --json
gemini-task run --dry-run --json
gemini-task run --json < request.txt
gemini-task run --model helium --effort medium "Review the README structure"
gemini-task limit --parallel 1
```

Pass the exact connected app name to `--chrome`. The client checks its URL against this Mac's running bridge. The default profile is `personal`. For another Google account in Chrome, run `login --account work --chrome "My Mac" --user 1`, for example, then use `--account work` with each command. The `--user` value is the Google account index. Use `--email` to check an expected account.

The extension uses dedicated tabs on `gemini.google.com` and connects to the local CLI via [Chrome Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging). It does not read cookies or passwords. The file `~/.config/gemini-task/accounts/NAME/chrome.json` holds only an email hash for account checks, account index, and app name. Other processes running as the same macOS user can send requests through the CLI. Allow only trusted programs to do so. Click the extension icon to reconnect. To disconnect, remove the extension and run `gemini-task chrome-setup --remove` to unregister the host. The existing MCP configuration stays in place.

After an update, if `status --json` shows `reload_required` as `true`, click the reload button for Gemini Task on Mac · CLI in `chrome://extensions`. Your linked profile stays in place.

The defaults for `run` are `neon` and `high`. Select `low`, `medium`, or `high` with `--effort`. The `--dry-run` check verifies the account, connector, and Task model without submitting a prompt. Setting a thinking level on outgoing Task requests is unofficial and may break or trigger account restrictions. `sent_effort` is the outgoing setting and `reported_model` is Google's response label. The `verification` field is `matched`, `unknown` when the level is missing, or `mismatch`. It cannot measure actual server compute. If the status is `outcome_unknown`, check Gemini before resubmitting.

The `usage` command reports `used_ratio` as a fraction (1 means exhausted). Chrome reports reset times as displayed. Check connection settings and active runs with `status`. Set the local cap per profile on this Mac with `limit`. The default is one concurrent run. Avoid concurrent writes to the same files. The local setting leaves Google's limits unchanged.

To use a dedicated [Gemini-Web2API v0.2.4](https://github.com/Mag1cFall/Gemini-Web2API/releases/tag/v0.2.4) file, choose a separate profile with `login --account api --storage-state /path/to/storage-state.json`. The first build requires Go. If the file omits the email, pass `--email`. The client leaves the source file untouched. This dedicated session grants access to the account. Never share or commit it.

## Use Gemini Notebook in this project

The project configurations connect Claude Code and Antigravity CLI to Google's `gemini-notebook-api`. For the public preview, sign in to [Gemini Notebook](https://notebook.google.com/) once with a personal Google Account.

In Google Auth Platform, select a Desktop OAuth client for the personal project and set `client_json` to the downloaded JSON file. Store credentials outside the repository. [Google authentication guide](https://developers.google.com/notebook/docs/authentication)

Run these commands from the repository root. Substitute your personal Cloud project ID. Setup enables the API on that project and saves Application Default Credentials (ADC) for the account you select in the browser in a dedicated directory.

```bash
project_id='YOUR_PERSONAL_PROJECT_ID'
profile_dir="$HOME/.config/gemini-notebook/gcloud"
client_json="/path/to/desktop-client.json"
gcloud services enable notebook.googleapis.com --project="$project_id"
(
  export CLOUDSDK_CONFIG="$profile_dir"
  gcloud auth application-default login --client-id-file="$client_json" --project="$project_id" \
    --scopes=https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/notebook &&
    gcloud auth application-default set-quota-project "$project_id"
)
python3 scripts/gemini_notebook.py check
```

If `set-quota-project` returns `SERVICE_DISABLED` for `cloudresourcemanager.googleapis.com`, the Cloud Resource Manager API is disabled on the selected project. gcloud uses that API to check your permissions.

`check` verifies access by reading up to one notebook and prints only the Model Context Protocol (MCP) tool names.

The [project files at the repository root](configuration-ownership.md#files-at-the-repository-root) let Claude Code, Antigravity CLI, and Devin launch `gemini-notebook stdio`. Codex, Copilot, Cursor, Hermes, OpenCode, OpenClaw, Grok, DeepSeek Harness, Pi, and Muse use the same command. It authenticates each request to Google's MCP server with the dedicated ADC. On a new machine, run `zsh scripts/setup_agent_files.sh` to install the command and configurations, then restart the agents. Clients may ask you to approve the project or MCP server on first use.

For example, ask the agent to add a URL to a specific notebook and confirm the source reaches `ACTIVE` with `get_source`. To upload a PDF, Office document, image, or audio file via REST, select a file approved for upload and the destination notebook:

```bash
python3 scripts/gemini_notebook.py upload notebooks/NOTEBOOK_ID ./report.pdf
```

The command uses the filename as the source name, prints its resource ID after acceptance, and checks the processing result. After a timeout or connection loss, check `list_sources` or `get_source` before submitting the file again. Use the Notebook app for questions and audio overviews. API usage is free during the public preview, with limits of 200 MiB and 500,000 words per uploaded file. [Official MCP guide](https://developers.google.com/notebook/docs/mcp) · [Supported sources](https://developers.google.com/notebook/docs/sources) · [Pricing and quotas](https://developers.google.com/notebook/docs/rate-limits)

## Notion CLI

The official Notion CLI `ntn` is a mise tool (`"npm:ntn" = "latest"`). The shared `notion-cli` skill is pinned from [makenotion/skills](https://github.com/makenotion/skills). Three declared overlays change the upstream text. Installation points to mise instead of the upstream curl installer. The nonexistent `ntn pages update` becomes `ntn pages edit`, with notes that it replaces the whole page and that deletion or confirmation-skipping flags need an explicit request. The token check confirms that `NOTION_API_TOKEN` is set without printing its value or running `ntn auth token`.
Authenticate with `ntn login`, or export a personal access token as `NOTION_API_TOKEN`. Both methods act with your own Notion permissions, so an agent can read every page your account can read and change every page it can edit. Guests and restricted members can neither log in nor create personal access tokens. With several workspaces, select one per command with `NOTION_WORKSPACE_ID`, or pass a per-workspace token in `NOTION_API_TOKEN` only to the command that needs it. Avoid exporting a token in shell startup files.
Start a new agent conversation to discover the added skill.

## Graphify code knowledge graphs

The [Graphify](https://github.com/Graphify-Labs/graphify) (Apache-2.0) CLI is a mise tool (`"pipx:graphifyy"`, version `0.9.128`). Only the CLI is installed; `graphify install` is not run. That command writes guidance into each project's `AGENTS.md` or `CLAUDE.md` and registers hooks before Read and Bash calls, which conflicts with the existing rules and pstack routing.

Run it by hand in the target repository when reading a large codebase.

```sh
GRAPHIFY_BACKEND=none graphify extract . --code-only
graphify query "<question>"
graphify path "A" "B"
```

Code is parsed locally with tree-sitter and is not sent anywhere. The semantic pass over docs, PDFs and images picks a provider from the API keys that are set; Kimi routes to servers in China. Pass `GRAPHIFY_BACKEND=none` and `--code-only` to avoid sending content. Output goes to `graphify-out/` in the target repository; add it to `.gitignore` when needed.

## PDF prompt-injection scan

The [pif](https://github.com/erodner/pif) (AGPL-3.0) CLI is a mise tool (`"pipx:erodner/pif"`, tag `v2.0.0`). It is not published on PyPI, so mise installs it from the GitHub tag. Only the base package is installed, so scans use the rule and rendering checks and run offline. The `ml` and `ocr` extras are not installed; the OCR extra has no Python 3.13 wheels.

Scan a PDF or a directory before an agent reads it.

```sh
pif scan paper.pdf
pif scan docs/ -f sarif --fail-on medium
```

`--fail-on` exits with code 1 when a finding reaches the given severity. A finding is a lead, not proof of an attack, so review the reported text.

## Pstack workflows

Claude Code and Codex use the pinned [michael-denyer/pstack-claude](https://github.com/michael-denyer/pstack-claude) port (`7a08148e166b`, version `1.0.3`) in `dotfiles/.agent/apps/pstack/canonical`. Cursor retains `cursor/plugins@3f7f415a493a`, version `0.15.51`, in `dotfiles/.agent/apps/pstack/cursor`. The two standalone principles retain their separate source and explicit-invocation policy.

Run `mise run pstack-setup` to register the corresponding package with installed Claude Code, Codex and Cursor Agent clients; `--agent claude|codex|cursor` limits the target and `--dry-run` previews without writing. Full setup also runs this task after mise tools. The local marketplace ID remains `pstack@dotfiles-pstack`. Both native marketplaces point to the unified `canonical` package and select its runtime-specific manifest. Claude installation is followed by a scoped update so both its source path and cached version metadata change. Existing Claude account profiles are included unless `CLAUDE_CONFIG_DIR` selects one profile.

Cursor receives only the retained package at `~/.cursor/plugins/local/pstack`. Repeat setup preserves an unchanged copy and updates only a managed copy whose recorded content is intact. An unmanaged or locally modified directory causes an error. `cursor-agent --plugin-dir <repo>/dotfiles/.agent/apps/pstack/cursor` is the explicit per-launch path. Changes to `canonical` do not replace Cursor's package.

Restart the client, then use Codex `$pstack:poteto-mode` or Claude `/pstack:poteto-mode`. The fork has 69 skills: it adds `babysit`, `deslop`, `fix-ci`, `fix-merge-conflicts`, `get-pr-comments`, `make-pr-easy-to-review`, `thermo-nuclear-code-quality-review`, `thermo-nuclear-review`, `thermos`, `what-did-i-get-done`, and `no-prose`, and omits `make-bot-ui` from the prior canonical package. Cursor has 59 skills. Both packages include `reframe`. The old Benny automation templates are not included in the native port; they remain in the retained Cursor package. Existing running automations are not changed by setup. Namespaced `pstack:unslop` remains distinct from the standalone UI-design `unslop`.

The new Claude Code/Codex SessionStart hook reads the model sheet and emits routing guidance for multi-file changes, design work and non-obvious debugging. It performs no network requests or persistent writes. Codex requires the host's hook trust flow; setup does not grant that trust. An existing `session hook: off` setting is honored. Installation does not run `setup-pstack`, change model sheets, bootstrap helpers, start automations, or authorize commits, publication or paid services. The retained local integration policy limits every entrypoint; unavailable models, tools or execution paths must not be silently substituted.

## Selected Cursor plugin skills

The 2026-11-02 review covered all 129 plugin entries at `cursor/plugins@ae5650f`. We selected nine instruction-only skills from four sources; full pstack remains separately installed. These use the existing shared skill locations, without registering new hooks, always-on rules, MCP services or custom agents.

- `cursor-team-kit`: `control-cli`, `control-ui`, `deslop`, `verify-this`. These add local UI/CLI evidence and supply pstack's named control/cleanup dependencies.
- `cli-for-agent`: `cli-for-agents`, for non-interactive CLI design and review.
- `create-plugin`: `create-plugin-scaffold`, `review-plugin-submission`, for repository-managed plugin source and static submission checks.
- `teaching`: `create-learning-path`, `run-learning-retrospective`, for learning plans and evidence-based progress reviews.

MIT licenses and Cursor attribution are retained. Declared overlays preserve task scope, existing comments and user-owned processes; require headless CLI failures instead of silent interactive fallback; and separate scaffold creation from live activation. Tools must follow the current host's browser/terminal rules. Actual browser operations and new plugin publication are not performed by installation.

The remaining 124 entries were deferred: overlapping workflows, automatic memory/loop policies, unfinished canvas content, or host/service/SDK requirements without a current use case. The 112 third-party service adapters are not enabled; existing connectors remain unchanged. This is a selective skill import, not installation of every component in those four plugins.

## Skill delivery across agents

Pi and DeepSeek use owned per-skill links rather than importing client caches. For an explicitly requested move from another checkout of this same Git repository, run from the chosen source checkout:

```sh
python3 -B scripts/sync_agent_skills.py --repo-root "$PWD" --agent pi --migrate-from /absolute/previous-checkout/dotfiles/.agent/skills --dry-run
python3 -B scripts/sync_agent_skills.py --repo-root "$PWD" --agent pi --migrate-from /absolute/previous-checkout/dotfiles/.agent/skills
# Use --agent deepseek for the corresponding DeepSeek links.
```

The old checkout and personal/synced skill files are not deleted. Pi preserves them at their original locations; moving or deleting that checkout requires a separate migration of those references. Normal sync refuses an unapproved source switch or conflicting user files. The direct helper leaves model and hook settings unchanged.

Antigravity's dotfiles-agent manifest explicitly lists managed nested skill directories because native discovery only covers direct children by default. Existing direct-child candidates remain available. Keep the native plugin root a real directory; its child paths may be symlinks.

Grok uses `[skills].paths` pointing to individual managed directories through `~/.grok/dotfiles-skills`. It preserves the native bundled `docx` instead of overriding it; `pptx` is not added from synced caches. No broad `ignore` filter is applied because it would also remove candidates from other compatibility roots. New managed skills must be added to the appropriate delivery lists; `tests/test_skill_distribution.py` checks their coverage.

## Canonical files and boundaries

- [`AGENTS.md`](../AGENTS.md) contains dotfiles-only rules and is not deployed to agent homes.
- `dotfiles/.agent/AGENTS.md` is the always-loaded shared policy; it routes delegation and work-record tasks to `agent-delegation` and `agent-work-log`.
- `dotfiles/.agent/apps/` contains app-specific configuration and hooks.
- `dotfiles/.agent/skills/` contains local and reviewed vendored skills.
- `dotfiles/.agent/evals/` contains Waza evaluation suites.
- `dotfiles/.agent/sync.sh` deploys the supported files to agent homes.

The repository-root policy is a separate regular file, not a symlink to the
shared policy. Some managed destinations are symlinks back to the canonical
tree; a deployed file is not a second source of truth.

The exact support matrix, file mappings, ignore rules, and hook behavior change
more often than the repository-level documentation. Read the
[AI agent directory README](../dotfiles/.agent/README.md) before editing them.

## Synchronize and verify

```sh
zsh dotfiles/.agent/sync.sh
zsh tests/test_agent_sync.sh
zsh tests/test_agent_support_matrix.sh
```

Use `zsh main.sh --only agent` to apply agent settings alone.
Add `--dry-run` to preview deployment without displaying secret values.
`zsh dotfiles/.agent/sync.sh --dry-run` uses the same sync implementation.

Standalone sync no longer installs dependencies automatically.
Use `zsh dotfiles/.agent/sync.sh --install-deps` when the existing Hermes MCP dependency installation is also needed.
This option changes the environment and may access the network.
Full `main.sh` setup passes it explicitly to retain its previous behavior.
See the [getting started guide](getting-started.md) for the settings and secret-file scope.

Syncing files does not prove that an already-running agent process reloaded its
configuration. Restart or reload the relevant client when its documented
behavior requires it, then verify the live configuration separately.

## Evaluate skills and prompts

Use a dry-run first when checking the Waza command routing:

```sh
mise run waza-eval-model -- --agent all --dry-run
```

The focused commands and suite layout are documented in
`dotfiles/.agent/README.md`. Evaluation output is evidence about the selected
suite and agent; it is not a substitute for sync tests or live-client checks.

## Maintain external skills with provenance

External skills are registered in `dotfiles/.agent/skills/upstreams.json` and
maintained with `scripts/agent_skill_upstreams.py`. Preserve the pinned upstream
commit, license and attribution, local overlay, security review, and focused
validation. Do not update a vendored skill by copying files directly over the
reviewed tree.

```sh
python3 scripts/agent_skill_upstreams.py check
```

## Codex, Antigravity, Pi, DeepSeek Harness and Hermes accounts

Bash and Zsh provide `codex-account`, `agy-account`, `pi-account`, `dsh-account` and `hermes-account` (Python 3.11+). Register each account once through its browser login. Selecting a default routes new invocations of `codex`, `agy`, `pi` or `dsh` (Hermes has no profiles). An explicit profile takes precedence, and `--clear` restores native launches.

```sh
codex-account auth-login work
codex-account default work
codex-account list
codex-account work exec "Explain this project"
codex-account default --clear

agy-account auth-login personal
agy-account default personal
agy-account list
agy-account personal --model MODEL
agy-account default --clear
```

Each registered profile has a private home below `${XDG_CONFIG_HOME:-$HOME/.config}/TOOL-account/accounts/PROFILE/home`. Renew a login with `auth-login PROFILE`. To intentionally replace its identity, use `auth-login PROFILE --replace` and confirm the profile name. Exit managed shell sessions for that profile before logging in again.

- **Codex** uses a separate `CODEX_HOME` with file-based ChatGPT credentials, settings and session history. Registration checks the user and workspace via the app-server account API (verified with Codex 0.173.0). To link T3 Code, create `~/.config/codex-account/` and symlink `t3-settings.json` there to `~/.t3/userdata/settings.json` (adjust the paths for custom configuration locations). Run `codex-account list` to synchronize existing profiles and `codex-account default PROFILE` to route T3's built-in Codex provider. Successful logins also synchronize their named providers. Clearing the default restores the previous T3 routing.
- **Antigravity** uses Google personal sign-in with agy 1.5.18 or later. Named launches give agy and its subprocesses a private `HOME` and XDG directories. Settings and tools that resolve files such as `~/.gitconfig` from home use this profile. The list checks the identity in the locally stored login. Google can revoke a login between checks. To use the same login in T3, link `t3-settings.json` in the `agy-account` directory to T3’s settings file as described above for Codex. Run `agy-account list` and select **Antigravity (PROFILE)** in a new T3 thread. Each named provider runs `agy-account PROFILE acp --stdio` as a local command and checks the registered identity on launch. Future logins synchronize automatically. The built-in Antigravity provider keeps its own login. [T3 local ACP commands](https://t3.codes/docs/providers-acp#add-an-agent)
- **Pi** uses `pi-account`. It gives each profile its own `PI_CODING_AGENT_DIR`, links the extensions and settings from `~/.pi/agent`, and keeps only `auth.json` separate. Pi writes the default model choice into `settings.json`, so each profile gets its own copy on first use. `pi-account auth-login PROFILE` starts Pi. Run `/login`, choose ChatGPT, Claude or [Google AI Ultra](#use-gemini-on-google-ai-ultra), then `/quit`. A profile holds exactly one subscription login. ChatGPT logins are identified by the account ID in the stored token, or by the user ID for Pi's `openai` login. Claude logins are identified through Anthropic's OAuth profile API, which has not been exercised against a real Pi login. To link T3, create the `t3-settings.json` link in the `pi-account` directory as for Codex. `pi-account list` adds **Pi (PROFILE)** to T3's Pi driver. That path does not re-check the identity at launch, so use the list to confirm the state.
- **DeepSeek Harness (dsh)** uses `dsh-account`. It gives each profile its own `DSH_HOME`, links the contents of `~/.dsh`, and keeps only `.credentials.yaml` separate. `dsh-account auth-login PROFILE` starts `dsh web`; sign in to ChatGPT or Claude under Settings, then press Ctrl-C. Reading the login requires PyYAML. With the same `t3-settings.json` link in the `dsh-account` directory, each profile in T3 runs `dsh-account PROFILE --profile acp` as a local ACP command and checks the registered identity on launch.
- **Hermes Agent** keeps several logins in its own credential pool, so there are no profiles. `hermes-account auth-login LABEL openai-codex|anthropic` runs `hermes auth add` for an OAuth login, and `hermes-account list` runs `hermes auth list`. If `~/.config/hermes-account/t3-settings.json` links to T3's settings file, either command registers a single **Hermes** provider in T3. Rotation between logins and cooldown on usage limits follow Hermes's own rotation settings.

Pi and Hermes started directly by T3 inherit any `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` or `GOOGLE_API_KEY` in T3's environment. Keep those keys out of T3's environment to stay on the subscription.

Before using a Claude subscription with Pi, dsh or Hermes, check Anthropic's terms for whether subscription use from third-party tools is allowed.

## Run Claude Code with separate accounts

Requires Claude Code 2.1.261 or later. Each account uses a fixed `CLAUDE_CONFIG_DIR` with its own regular `auth login`. The [official authentication documentation](https://code.claude.com/docs/en/authentication) states that macOS Keychain entries are also scoped to this directory. A credential-free probe confirmed distinct Keychain lookups on 2.1.261.

Register each account once, checking the account and organization in the browser. Profile names use lowercase letters, numbers, dots, hyphens, and underscores. Existing shared logins and setup-tokens are not imported, so old profiles need one new login without copying tokens.

```sh
claude-account auth-login personal
claude-account auth-login work
claude-account list
```

If a login lock remains busy, inspect and stop managed processes:

```sh
claude-account ps                 # PID, parent PID and terminal for all profiles
claude-account ps elyza
claude-account kill elyza --force # Force-stop managed processes for elyza
claude-account kill --all --force # Force-stop all managed profiles
claude-account --help
claude-account man
```

Forced termination sends SIGKILL and may lose running or unsaved work. Prefer `/exit`; run forced termination from a separate terminal outside the target session. Targets are the current user's login lock holders and their descendants. Native Claude launches, detached processes and processes started after discovery are excluded. Check `ps` again afterwards. Lock files are never deleted. Process commands require `python3`, `ps` and `lsof`.

`claude-account man` opens the repository manual directly. After chezmoi apply, the page is also installed under `~/.local/share/man/man1/`; `man claude-account` works when that directory is on the manual search path.


Select an account by name. Other accounts' sessions can keep running:

```sh
claude-account personal --model fable
claude-account work --model fable --dangerously-skip-permissions
```

After exiting a rate-limited session, resume from its project directory using another account with available allowance. Other sessions are unaffected.

```sh
claude-account work --resume SESSION_ID --model fable
```

Add `--fork-session` if you want to keep the original session open. Do not update one session ID from two processes simultaneously. Resuming under another organization sends the previous conversation and code using that organization's credentials. Choose an account authorized to receive the data.

Only repeat `claude-account auth-login work` when authentication needs renewal. Login is blocked while that profile has running sessions; other profiles are unaffected. Switching profiles does not require logging in each time.

Successful login also records interactive onboarding completion. If an older registered profile shows the first-run login screen despite being authenticated, exit that profile's sessions and run `claude-account repair work`. This checks and prepares the same shared settings links as a normal launch, then verifies the current identity. It only adds the onboarding-completion flag to the profile state JSON; it does not log in again or copy credentials or project trust settings.

If the first registration used the wrong account, run `claude-account auth-login personal --replace`. Type `personal` at the confirmation prompt, then choose the correct account and organization in the browser. Ordinary login rejects a different identity. Replacement is also blocked while that profile has running sessions. Cancellation or login failure preserves the registry, but Claude itself may already have changed its saved credentials; log in again if needed.

Select the account used by ordinary `claude` launches:

```sh
claude-account default personal
claude --model fable
claude --resume SESSION_ID --model fable --dangerously-skip-permissions
claude-account default
```

The selection is stored in `~/.config/claude-account/default-profile`, or under `XDG_CONFIG_HOME` when set. It applies to Bash and Zsh after loading the updated dotfiles shell configuration, including new terminals. Running sessions keep their account. `claude-account work ...` explicitly uses `work` regardless of the default. Invalid default credentials stop the launch without falling back to another login. Replacing the selected profile changes the identity used by its future launches too.

Use `claude-account default --clear` to remove the selection. When no default is set, native Claude authentication and arguments are preserved. `command claude ...`, direct executable invocations, and scripts that do not load the shell function bypass this selection. After setting a default, use `claude-account auth-login PROFILE` for authentication, not `claude auth login`.

To have T3 Code follow the default, link its existing settings file once, then run `claude-account default PROFILE`:

```sh
ln -s "$HOME/.t3/userdata/settings.json" "${XDG_CONFIG_HOME:-$HOME/.config}/claude-account/t3-settings.json"
```

Selecting a profile sets the built-in Claude provider’s `config.homePath`. Clearing the default removes that field. T3 reloads the setting for new sessions. Run `claude-account list` to add a named Claude provider for each registered profile. Profiles marked `login required` appear disabled. A successful `auth-login` adds or enables that profile immediately. Repeating `list` refreshes the named providers without duplicating them. Remove the link to stop syncing.

Profiles live in `~/.config/claude-account/accounts/PROFILE/`, or under `XDG_CONFIG_HOME` when set. Credentials, account metadata, plugins, and daemon state are independent. Existing settings.json, .mcp.json, CLAUDE.md, skills, hooks, commands, agents, rules, and projects under `~/.claude` are shared through links. Sharing projects makes existing transcripts resumable. Profile directories use mode 700, and the email-plus-organization identity hash uses mode 600. Legacy shared credentials, registries, and setup-tokens are preserved.

Arguments are forwarded except authentication-changing `--settings`, `--setting-sources`, `--managed-settings`, and `--bare`. Agent View is disabled; background, cloud, and Remote Control launches are outside this workflow. In-session `/login` and `/logout` are hidden; use `auth-login` for credential changes.

Subscription authentication does not prove Fable entitlement or remaining included allowance. The wrapper does not change models, purchase credits, or enable additional billing, but it cannot disable credits already enabled for the account. To avoid additional charges, disable usage credits in Claude's usage settings and check Fable's own allowance. Decline any credit prompt and check the plan, quota, and authentication. Real-account Fable billing and resume remain deployment acceptance checks.

CodexBar monitoring accounts are independent of this wrapper. For simultaneous display, register each account's Web session in CodexBar and check:

```sh
codexbar usage --provider claude --all-accounts --format json --pretty
```

This list does not discover `CLAUDE_CONFIG_DIR` profiles. No synchronization of setup-tokens or short-lived OAuth tokens is added. Renew expired Web sessions in CodexBar. Cookies are login credentials: never put them in Git or chat. See [CodexBar's authentication and multi-account documentation](https://github.com/steipete/CodexBar/blob/v0.56.3/docs/claude.md). You can also run `claude-account work /usage` to inspect the selected profile directly.

## Usage-aware account selection and warm-up

When enabled in a config file, `claude-account`, `codex-account` and `agy-account` choose the account for each launch from its usage and reset times. They also send a small request to idle accounts so that their five-hour and weekly windows start counting down. Without the config file nothing changes.

Name the tools and profiles explicitly in `~/.config/agent-account-usage/config.toml` (under `XDG_CONFIG_HOME` when set):

```toml
[claude]
profiles = ["elyza", "personal"]
auto_select = true   # pick a profile for unnamed claude launches
warmup = true        # start idle profiles' windows from the launchd job

[codex]
profiles = ["work", "personal"]
auto_select = true

[agy]
profiles = ["tatsuki", "satuki"]
warmup = true
```

`profiles` accepts registered profiles only. Unregistered names, unknown keys and non-boolean values are errors.

### How a launch picks a profile

With `auto_select = true`, unnamed launches (the `claude`, `codex` and `agy` shell functions and `run-default`) pick a profile in this order and print the reason on stderr. Named launches such as `claude-account work` still use that profile.

1. Skip profiles whose five-hour or weekly window is at 90% or more, until that window resets.
2. When resuming with `--resume` or `--continue` (also `resume` for codex and `--conversation` for agy), use the profile that ran the conversation. Claude looks up the session ID in each profile's `history.jsonl`, and Codex in each profile's `sessions/`. Without an ID, when it is not found, and always for agy, the profile last used in the same directory is used.
3. Keep a profile that is running in the same directory, or that ended there within the last hour. Concurrent sessions then share the prompt cache for the system prompt and tool definitions.
4. Otherwise pick the profile whose weekly window resets first, so quota that is about to expire is spent first. Profiles with only an estimate, and profiles whose windows have not started, come later.

If every profile is near its limit, the one that becomes usable first is chosen. A running session never moves to another account.

Usage comes from the following sources. Readings are cached for five minutes, and concurrent launches share one fetch.

- Claude: the profile's Keychain OAuth access token reads `https://api.anthropic.com/api/oauth/usage`. Claude Code keeps refreshing the token; expired tokens are never sent.
- Codex: `codex app-server` runs with the profile's `CODEX_HOME` and answers `account/rateLimits/read`.
- Antigravity: there is no official usage source, so the five-hour window is estimated from launches and warm-ups made through this wrapper. Usage from other launchers such as T3 Code is not counted.

### Inspect the state

```sh
claude-account usage            # usage, reset times and running sessions per profile, plus the next pick
claude-account usage --refresh  # ignore the cache
codex-account usage
agy-account warmup --dry-run    # list the profiles a warm-up would touch
```

### Warm-up

With `warmup = true`, the nix-darwin launchd job `agent-account-usage` checks the profiles every 15 minutes. It sends a minimal "reply OK" prompt only to profiles whose windows have not started. Claude uses Haiku without tools or MCP servers, Codex uses low reasoning effort, and neither saves the session. agy uses its default model in print mode. Each profile is warmed up at most once an hour; when a manual run overlaps the launchd job, the later one does nothing. A reply slower than five minutes stops the whole process group. Run `claude-account warmup` to do it by hand.

The prompt consumes a little real quota. For Claude, hooks registered in the shared `settings.json` also run on each warm-up. Apply the job with `darwin-rebuild switch`. Logs go to `~/Library/Logs/agent-account-usage.log`.
