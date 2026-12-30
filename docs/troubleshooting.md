# Troubleshooting

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](README.md) · [日本語](troubleshooting_JA.md)

Start with the failing command's complete error and `--help`. This page mixes
read-only diagnosis with recovery commands that change packages, files, or
credentials. Each changing step is labeled; review it before execution.

| Area | Symptom |
| --- | --- |
| Setup | [After installing Nix](#mainsh-installed-nix-but-cannot-continue) · [Linux without sudo](#a-linux-host-has-no-sudo-or-cannot-mount-nix) · [Linux GUI](#nix_installsh---with-gui-apps-fails-on-linux) |
| Updates | [Homebrew](#nix-reports-that-homebrew-is-required) · [Git pull](#a-git-pull-did-not-apply-new-packages) · [Mac App Store](#mac-app-store-apps-were-skipped-or-failed-individually) |
| Settings and tests | [Chezmoi drift](#chezmoi-verification-reports-drift) · [Agent sync](#agent-sync-passed-but-the-client-still-uses-old-behavior) · [Claude profiles](#claude-profile-switching-is-blocked) · [Skipped check](#the-full-test-suite-skips-one-check) |

## `main.sh` installed Nix but cannot continue

The first installation may not update the current shell's `PATH`. Restart the
terminal, or source the Nix daemon profile named in the error, then rerun
`zsh main.sh`. The script can use the flake-provided `darwin-rebuild` or
`home-manager` once Nix itself is available.

## A Linux host has no sudo or cannot mount `/nix`

Use the nix-portable path instead of the normal installer:

```sh
zsh scripts/nix_portable_install.sh
export PATH="$HOME/.local/bin:$PATH"
nixp --version
dotfiles-nix-shell
```

Its default `proot` runtime is intended for hosts where mount namespaces are
restricted. Do not silently substitute Homebrew as the Linux package path.

## `nix_install.sh --with-gui-apps` fails on Linux

Linux GUI application setup requires `DISPLAY` or `WAYLAND_DISPLAY`. Use
`--cli-only` on a headless host:

```sh
zsh scripts/nix_install.sh --cli-only --dry-run
zsh scripts/nix_install.sh --cli-only
```

## Nix reports that Homebrew is required

Inspect `config/nix/homebrew-fallback.nix`. Formula fallback entries can affect
the CLI profile; casks and VS Code extensions affect GUI application runs.
Install Homebrew for the selected profile only if those entries are intended:

On macOS, first confirm that `features.macos` is `true` (the default). If it is
`false`, skip this Homebrew recovery path because the optional fallback is
intentionally disabled. See [Disable optional macOS features](configuration-ownership.md#disable-optional-macos-features).

The first command previews the installer. The second command installs
Homebrew and changes the machine.

```sh
zsh scripts/install_homebrew.sh --profile full --dry-run
zsh scripts/install_homebrew.sh --profile full
```

If the entries should no longer exist, migrate or remove them from the
canonical package configuration rather than bypassing the check.

## Chezmoi verification reports drift

View the proposed change before applying it:

```sh
zsh scripts/chezmoi_apply.sh --dry-run
```

If the deployed file contains an intended local change, move that change into
`home/` or its source under `config/` first. Then run the source-state test and
apply:

```sh
zsh tests/test_chezmoi_source_state.sh
zsh scripts/chezmoi_apply.sh --mark-default
zsh scripts/chezmoi_apply.sh --verify
```

## A Git pull did not apply new packages

This is expected. Pull hooks apply chezmoi files, sync agent files, and refresh
hooks. They do not run a Nix switch or install mise tools. After a flake or Nix
configuration change, run:

```sh
zsh scripts/nix_install.sh --cli-only --dry-run
zsh scripts/nix_install.sh --cli-only
```

## Mac App Store apps were skipped or failed individually

On macOS when `features.macos` is `false`, a skipped Mac App Store step is expected.
Signing in or rerunning the installer is not needed to resolve that skip.
See [Disable optional macOS features](configuration-ownership.md#disable-optional-macos-features).

When `features.macos` is `true`, confirm that the Mac App Store is signed in and
that the listed app is available to the current account. The installer
intentionally treats each app as best-effort, so one failure does not fail the
complete setup. Re-run the focused script after correcting the account state:

The following command installs applications and changes the machine.

```sh
zsh scripts/install_mas_apps.sh --profile full
```

## Agent sync passed but the client still uses old behavior

First verify the canonical and deployed files:

`sync.sh` updates managed symlinks, settings, and local agent environment files.
It changes the local agent configuration before the read-only test runs.

```sh
zsh dotfiles/.agent/sync.sh
zsh tests/test_agent_sync.sh
```

Then restart or reload the affected client if required. A successful file sync
does not prove that an existing process reloaded prompts, hooks, MCP settings,
or skills.

## Claude profile switching is blocked

`profile login lock is busy` means a session using that profile is running.
Exit that session normally before renewing its login. Other profiles can keep running.

```sh
claude-account auth-login <profile>
```

If the login does not match the registered identity, select the same account and
organization used on first registration. To correct a mistaken first registration,
use `claude-account auth-login <profile> --replace`, confirm the profile name, then
choose the intended account and organization. Upgrading from the shared-login
wrapper requires one login per profile.
A Fable credit prompt does not necessarily mean login failed: also check the plan
and Fable-specific allowance.

## The full test suite skips one check

If chezmoi is unavailable, the local runner may skip only the rendered-home
integration check. Install chezmoi or run the test in CI before treating the
cross-platform apply path as fully verified. Other failures are not expected
skips and should be investigated from their first error.
