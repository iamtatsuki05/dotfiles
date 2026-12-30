<h1 align="center"><img src="docs/assets/dotfiles.svg" width="100%" alt="dotfiles"></h1>

<p align="center"><strong>My macOS and Linux setup, managed with Nix, chezmoi, and mise.</strong></p>

<p align="center">
  <a href="https://github.com/iamtatsuki05/dotfiles/actions/workflows/dotfiles-test.yml"><img alt="Dotfiles tests on main" src="https://github.com/iamtatsuki05/dotfiles/actions/workflows/dotfiles-test.yml/badge.svg?branch=main"></a>
  <a href="docs/getting-started.md#choose-a-full-profile"><img alt="macOS default profile: full" src="https://img.shields.io/badge/macOS-full-7262b6?logo=apple&amp;logoColor=white"></a>
  <a href="docs/getting-started.md#choose-a-full-profile"><img alt="Linux default profile: cli" src="https://img.shields.io/badge/Linux-cli-137a77?logo=linux&amp;logoColor=white"></a>
</p>

<p align="center">
  <strong>English</strong> · <a href="README_JA.md" lang="ja">日本語</a>
  &nbsp; | &nbsp;
  <a href="docs/README.md">Docs</a> · <a href="docs/maintenance.md">Updates</a> · <a href="docs/troubleshooting.md">Help</a>
</p>

## Quick start

Clone the repository, then choose **one** setup path. Review the [prerequisites](docs/getting-started.md#install-prerequisites) before applying these personal settings to a machine you already use.

```sh
git clone https://github.com/iamtatsuki05/dotfiles.git
cd dotfiles
```

| Setup | Command |
| --- | --- |
| [macOS desktop](docs/getting-started.md#choose-a-full-profile) | `zsh main.sh` |
| [Linux CLI](docs/getting-started.md#choose-a-full-profile) | `zsh main.sh` |
| macOS CLI only | `zsh main.sh --cli-only` |
| [Shell only](docs/getting-started.md#bash-only-shell-onboarding) | `bash scripts/setup_shell.sh` |

On macOS, the default `full` profile includes apps and system settings. It can install Nix when needed.
Linux defaults to `cli`. Install Nix first or see [Linux without sudo](docs/getting-started.md#linux-without-sudo).

The shell-only setup needs Bash and chezmoi. It leaves packages and the login shell untouched.

## Common commands

Preview changes on an existing machine before applying them. Review the output before sharing it. It can include your configuration.

```sh
# Preview home files and agent settings
zsh main.sh --only config,agent --dry-run

# Check deployed home files
zsh scripts/chezmoi_apply.sh --verify

# Check Bash and zsh syntax
zsh tests/run.sh --syntax-only
```

<details>
<summary>Preview home files or build the Nix profile separately</summary>

```sh
zsh scripts/chezmoi_apply.sh --dry-run
zsh scripts/nix_install.sh --cli-only --dry-run
```

The Nix command builds the profile without switching to it. After changing `flake.nix`, `flake.lock`, or `config/nix/`, [apply Nix explicitly](docs/package-management.md#build-or-apply-nix). Git hooks leave Nix and mise installations to you.

</details>

## Documentation

Nix manages packages and shell settings, chezmoi deploys home files, and mise selects tool versions and runs tasks.

| Task | Guide |
| --- | --- |
| Set up a machine or apply selected settings | [Getting started](docs/getting-started.md) |
| Find the file to edit | [Configuration ownership](docs/configuration-ownership.md) · [Packages](docs/package-management.md) |
| Update, verify, or clean up an installation | [Maintenance](docs/maintenance.md) · [Secrets and safety](docs/secrets-and-safety.md) |
| Configure agents, hooks, or accounts | [AI agents](docs/ai-agents.md) |
| Diagnose a failure | [Troubleshooting](docs/troubleshooting.md) |

See the [documentation index](docs/README.md) for directory guides and project files. Run the [full test suite](tests/README.md) on a disposable host. Some tests can write outside their temporary directories.

### Gemini Task in T3 Code and the CLI (optional)

On an Apple Silicon Mac, follow the [Gemini Task guide](docs/gemini-task.md) to set up profiles, sign in, and manage concurrent tasks. Connecting a [Mac working directory](docs/ai-agents.md#connect-a-mac-working-directory-to-gemini-task) is a separate step.

### Antigravity App and arXiv submissions

<details>
<summary>Open a project in Antigravity App</summary>

The macOS desktop setup installs Antigravity App. Run `open /Applications/Antigravity.app` and choose **New Project**. Use `mise run agent-sync` to share rules and skills with the App and CLI.

For personal accounts, turn off **Settings → Account → Enable telemetry** to opt out of using interactions for model improvement. Google saves this preference with your account. See [Google's settings guide](https://antigravity.google/docs/settings).

</details>

<details>
<summary>Prepare LaTeX sources for arXiv</summary>

After `mise install`, run `arxiv_latex_cleaner "path/to/paper"` from any working directory. The cleaner keeps the source and **replaces the adjacent `paper_arXiv/` directory on every run**.

</details>
