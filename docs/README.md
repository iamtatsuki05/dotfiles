<p align="center"><a href="../README.md"><img src="assets/home.svg" width="72" height="72" alt="dotfiles"></a></p>

<h1 align="center">Documentation</h1>

<p align="center">
  <a href="../README.md">dotfiles</a> &nbsp; / &nbsp; <strong>English</strong> · <a href="README_JA.md" lang="ja">日本語</a>
</p>

## Start here

| Goal | Choose a guide |
| --- | --- |
| Set up a new machine | [macOS or Linux](getting-started.md#choose-a-full-profile) · [Linux without sudo](getting-started.md#linux-without-sudo) |
| Reuse an existing installation | [Apply settings only](getting-started.md#apply-settings-only) · [Shell only](getting-started.md#bash-only-shell-onboarding) |
| Check the result | [Verify the installation](getting-started.md#verify-the-result) · [Troubleshoot a failure](troubleshooting.md) |

Read [Getting started](getting-started.md) for prerequisites and a complete walkthrough. Before an update, check [which files to edit](configuration-ownership.md) and [which operations reduce recovery options](secrets-and-safety.md#know-which-operations-reduce-recovery-options).

## Maintain a machine

- **[Updates and cleanup](maintenance.md)** · Pull changes, select a package update, or preview disk cleanup. [Docker and Time Machine](maintenance.md#select-docker-and-time-machine-cleanup-separately) each require a separate option.
- **[Packages](package-management.md)** · Change Nix packages, manage Homebrew and Mac App Store apps, or migrate a Brewfile.
- **[Secrets and safety](secrets-and-safety.md)** · Store credentials locally, preview changes, and protect backups.

## Work with agents

- [Sync settings and hooks](ai-agents.md#synchronize-and-verify) · [Manage accounts](ai-agents.md#codex-antigravity-pi-deepseek-harness-and-hermes-accounts) · [Claude Code profiles](ai-agents.md#run-claude-code-with-separate-accounts)
- [Gemini Task in T3 Code](gemini-task.md) · [Connect a Mac](ai-agents.md#connect-a-mac-working-directory-to-gemini-task) · [Gemini Notebook](ai-agents.md#use-gemini-notebook-in-this-project)
- [Evaluate skills](ai-agents.md#evaluate-skills-and-prompts) · [Update external skills](ai-agents.md#maintain-external-skills-with-provenance) · [All agent settings](ai-agents.md)

## Repository map

[Why are there hidden files at the root?](configuration-ownership.md#files-at-the-repository-root)

| Directory | What to look for |
| --- | --- |
| [`config/`](../config/README.md) | Editors, terminals, shell settings, and mise tasks |
| [`config/nix/`](../config/nix/README.md) | Package lists, Home Manager, and nix-darwin modules |
| [`home/`](../home/README.md) | Files and templates that chezmoi renders into your home directory |
| [`dotfiles/`](../dotfiles/README.md) | Shared assets such as the tmux configuration |
| [`dotfiles/.agent/`](../dotfiles/.agent/README.md) | Shared instructions, client settings, hooks, and skills |
| [`scripts/`](../scripts/README.md) | Setup, maintenance, migration, and sync commands |
| [`tests/`](../tests/README.md) | Test dependencies, isolation, and optional integrations |

If a command behaves differently from this guide, check its `--help` output, configuration, and tests. Update the relevant documentation in the same change.
