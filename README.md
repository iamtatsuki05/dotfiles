# dotfiles

[日本語](README_JA.md)

Personal dotfiles for reproducible macOS and Linux environments. Nix manages
packages and declarative shell configuration, while chezmoi deploys files that
belong directly under `$HOME`.

## Quick start

On macOS, `main.sh` installs Nix when needed. On Linux, install Nix first or
use the [nix-portable path](docs/getting-started.md#linux-without-sudo).

```sh
git clone https://github.com/iamtatsuki05/dotfiles.git
cd dotfiles
zsh main.sh
```

`main.sh` selects `full` on macOS and `cli` on Linux. Review the
[getting-started guide](docs/getting-started.md) before using a different
profile or setting up a restricted Linux host.

## Documentation

- [Getting started](docs/getting-started.md): prerequisites, profiles, initial
  setup, and post-install checks.
- [Configuration ownership](docs/configuration-ownership.md): which files are
  managed by Nix, chezmoi, mise, Homebrew, and the repository.
- [Maintenance](docs/maintenance.md): updating an existing clone, tests,
  automatic synchronization, and cleanup.
- [Package management and migration](docs/package-management.md): Nix package
  lists, Homebrew and Mac App Store fallbacks, and migration commands.
- [AI agent configuration](docs/ai-agents.md): shared prompts, app settings,
  synchronization, evaluation, and Claude Code profiles.
- [Secrets and safety](docs/secrets-and-safety.md): local credentials,
  destructive commands, backups, and dry-run conventions.
- [Troubleshooting](docs/troubleshooting.md): common setup, drift, Nix,
  Homebrew, and agent-sync failures.

The [documentation index](docs/README.md) also links to the focused READMEs
inside `config/`, `home/`, `scripts/`, `tests/`, and `dotfiles/.agent/`.

## Antigravity App and arXiv submissions

The macOS GUI setup installs Antigravity App. Launch it with `open /Applications/Antigravity.app`, then choose **New Project** and select your repository. Run `mise run agent-sync` to share rules and skills with the App and CLI. For a personal account, turn off **Settings → Account → Enable telemetry** to opt out of using interactions for model improvement. Google saves this preference with your account. [Google settings guide](https://antigravity.google/docs/settings)

After `mise install`, run `arxiv_latex_cleaner "path/to/paper"` from any working directory to prepare LaTeX sources for submission. The cleaner keeps the source and replaces the adjacent `paper_arXiv/` directory on each run.

## Gemini Task in T3 Code and the CLI (optional)

On an Apple Silicon Mac, start T3 Code once and make sure Python 3.11+ and Node.js 24+ are available.
Run `python3 scripts/setup_gemini_web_acp.py` from this repository. T3 Code launches Chrome headlessly
by default. For initial sign-in or reauthentication, open the browser with the commands below.
Use a different Google account for each profile.

| T3 Code provider | Sign-in command | Local port |
|---|---|---|
| Gemini Task | `gemini-web-acp launch-browser --show` | 18769 |
| Gemini Task (tatsuki) | `gemini-web-acp-tatsuki launch-browser --show` | 18771 |

After sign-in, quit the browser or run the same command without `--show` to return to headless mode.
Switching modes restarts that profile's Chrome process, so wait for active tasks to finish.
Before an upgrade, wait for tasks to finish, run each profile's command with `stop-browser`
and then `stop-daemon`, and rerun setup. Repeat this when the path to Node.js changes.

In a new T3 Code thread, select the provider, **Task** mode and **Supervised** permissions.
Model and **Reasoning** are independent selectors. They default to **Neon / High**.
If Reasoning is missing after an upgrade, open Settings → Providers → Refresh provider status.
For the T3 Code CLI, pass `--provider gemini-web-acp --model Neon --option reasoningEffort=high`
to `t3 thread start`. The standalone CLI uses the same profiles for one-off requests.

```sh
printf '%s\n' 'Return only the sum of 37 and 15' | gemini-web-acp run --json -
gemini-web-acp-tatsuki run --model Neon --effort high --json 'Return only the sum of 37 and 15'
gemini-web-acp models --mode task
gemini-web-acp quota
gemini-web-acp status
```

Use `--effort low`, `medium`, `high` or `web` (Web default). The bridge checks explicit
effort against the response's `reportedModel`. Low can appear as the bare model name.
A mismatch or missing evidence is an error. Check the Task in Gemini before retrying.
An error after submission can still consume quota or trigger actions.

`run` never attaches the current directory automatically. To use an existing [Mac MCP connection](docs/ai-agents.md#connect-a-mac-working-directory-to-gemini-task),
add `--app 'Exact connected app name in Gemini'`. Existing approval settings apply.
T3 Code retains its local tool connection. Setup adds no tunnels or MCP servers.

To add another profile, enter a name and an unused port such as `work = 18772` under
`[profiles]` in the [profile configuration](config/gemini-web-acp.toml), rerun setup,
then sign in with `gemini-web-acp-work launch-browser --show`. Ports 18769 and 18770 are reserved.
Under `[parallel]`, set `default = 1` or `tatsuki = 2` to limit simultaneous Tasks across
T3 Code and the CLI for each profile. Omitted profiles have no local cap. Stop the profile
and rerun setup to apply changes. Keep email addresses and credentials out of this file.

The [fork](https://github.com/iamtatsuki05/gemini-web-acp) uses unofficial browser automation.
It sets Task reasoning on Gemini Web requests in a managed tab. Google may change the protocol
or restrict accounts. Use a test account. Google receives prompts and any workspace paths,
tool descriptions and results shared by T3 Code or connected apps.
Setup pins the fork commit and Chrome for Testing version and checks SHA-256 hashes. Updates are manual.
Profiles share Chrome but keep sign-in state and history in separate `~/.local/share/<command>/runtime-data/` directories.
To disconnect an additional profile, remove its configuration entries and its T3 Code provider.

## Common commands

```sh
# Preview home-file changes.
zsh scripts/chezmoi_apply.sh --dry-run

# Build the CLI Nix configuration without switching.
zsh scripts/nix_install.sh --cli-only --dry-run

# Check Bash and zsh syntax.
zsh tests/run.sh --syntax-only
```

Follow the [test instructions](tests/README.md) to run `zsh tests/run.sh`
on a disposable host. Some tests can write outside their temporary directories.

For changes to `flake.nix`, `flake.lock`, or `config/nix/`, apply Nix
explicitly. Git pull hooks do not run a Nix switch or install mise tools.
