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

## Gemini Task in T3 Code (optional)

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
For existing installations, finish pending tasks, run each profile's command with `stop-browser`
and `stop-daemon`, then rerun setup to apply the [headless patch](scripts/gemini_web_acp_headless.patch).

In a new T3 Code thread, select the desired provider, **Task** mode and **Supervised** permissions.
Refresh providers if the entry is missing.
Rerun setup when the path to Node.js changes.

To add another profile, enter a name and an unused port such as `work = 18772` under
`[profiles]` in the [profile configuration](config/gemini-web-acp.toml), then rerun setup.
For this example, sign in with `gemini-web-acp-work launch-browser --show`.
Ports 18769 and 18770 are reserved. Keep email addresses and credentials out of this file.

[gemini-web-acp](https://github.com/Ch4nch1/gemini-web-acp) uses unofficial browser automation.
Use a test account because Google may restrict it. Prompts, workspace paths, tool descriptions and results go to Google.
Setup pins the versions and SHA-256 hashes of Chrome for Testing and the bridge.
The [extension patch](scripts/gemini_web_acp.patch) recognizes Japanese mode and cancellation controls,
waits longer for model and submission confirmation, and stops before sending if model selection fails.
The dedicated browser does not update automatically. The bridge uses loopback and requires
no Tailscale Funnel. Run the profile's command with `stop-browser` and then `stop-daemon` to stop it.
To disconnect an additional profile, remove its configuration line and its T3 Code provider.
Profiles share the Chrome binary. Each retains its own sign-in state and history under
`~/.local/share/<command-name>/runtime-data/`.

## Common commands

```sh
# Preview home-file changes.
zsh scripts/chezmoi_apply.sh --dry-run

# Build the CLI Nix configuration without switching.
zsh scripts/nix_install.sh --cli-only --dry-run

# Run the repository checks.
zsh tests/run.sh
```

For changes to `flake.nix`, `flake.lock`, or `config/nix/`, apply Nix
explicitly. Git pull hooks do not run a Nix switch or install mise tools.
