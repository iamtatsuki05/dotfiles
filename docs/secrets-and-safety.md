# Secrets and safety

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](README.md) · [日本語](secrets-and-safety_JA.md)

[Secrets](#local-shell-secrets) · [Agent files](#agent-sync-derives-local-environment-files) · [Preview](#preview-changes-before-applying-them) · [Recovery](#know-which-operations-reduce-recovery-options) · [Authentication](#treat-authentication-changes-as-exclusive-operations)

Store real credentials only in local, ignored files or the operating system's
credential store. Repository templates describe expected variable names but
must never contain usable secret values.

## Local shell secrets

The managed local file is `~/.config/shell/secrets.env`. On first setup,
chezmoi creates it from `config/shell/secrets.env.example` when it does not
already exist. Fill in only the values needed on that machine, then restart the
shell. The Bash-only `scripts/setup_shell.sh` intentionally leaves this file
alone.

Typical variable names include:

```sh
export SLACK_WEBHOOK_URL=""
export OPENAI_API_KEY=""
export ANTHROPIC_API_KEY=""
export GEMINI_API_KEY=""
export GITHUB_TOKEN=""
export OPENCODE_API_KEY=""
export DEVIN_API_KEY=""
```

Do not put a real webhook URL, token, password, private key, or exported
credential in `config/`, `home/`, documentation, test fixtures, or session
logs. Before sharing a diff, inspect both tracked and untracked files.

## Agent sync derives local environment files

`dotfiles/.agent/sync.sh` reads the local secrets file and updates these local
agent environment files with mode 600:

- `~/.gemini/antigravity-cli/.env`: `DEVIN_API_KEY`
- `~/.hermes/.env`: `DEVIN_API_KEY`, `OPENCODE_API_KEY`, and
  `OPENCODE_GO_API_KEY` derived from the OpenCode value
- `~/.openclaw/.env`: `DEVIN_API_KEY` and `OPENCODE_API_KEY`

The sync writes local ignored files; it does not send these values to an
external service. The files are still credential copies, so exclude them from
backups, diagnostics, and support bundles that may be shared.

## Shell startup ownership

The shell ownership guide is the single reference for startup roles, fixed
managed paths, custom `XDG_CONFIG_HOME`, and Fish/csh/tcsh adapter boundaries:
[Configuration ownership](configuration-ownership.md#shell-roles-and-startup-boundaries).
The Bash-only `scripts/setup_shell.sh` allowlist deliberately excludes
`secrets.env`; keep secret loading in the managed Bash/Zsh path and never copy
secret values into shell adapters or generated files.

## Preview changes before applying them

Use non-mutating modes whenever they are available:

```sh
bash scripts/setup_shell.sh --dry-run

zsh scripts/chezmoi_apply.sh --dry-run
zsh scripts/chezmoi_apply.sh --verify
zsh scripts/nix_install.sh --cli-only --dry-run
zsh scripts/migrate_brew_to_nix.sh
zsh scripts/remove_homebrew.sh --dry-run
mise run package-cleanup
```

Read the resolved targets and selected profile before running the corresponding
apply operation.

## Know which operations reduce recovery options

- Removing Homebrew deletes a package manager and may remove packages that are
  not yet represented in Nix. The script refuses removal while declared
  fallback entries remain, but local untracked use still needs review.
- Package cleanup can delete old Nix generations, reducing rollback history.
- Adding `--prune-docker` to `mise run cleanup -- --apply` deletes stopped
  containers across the connected daemon. Adding `--thin-local-snapshots` can
  remove all local Time Machine restore points. [Preview the cleanup first](maintenance.md#select-docker-and-time-machine-cleanup-separately).
- Applying chezmoi can overwrite drift in managed home files. Preview the diff
  and move any intended local change back to the canonical source first.
- A Nix switch changes the active system or Home Manager generation. Build with
  `--dry-run` before switching after meaningful configuration changes.

The first nix-darwin apply preserves an existing `/etc/pam.d/sudo_local` at
`/etc/pam.d/sudo_local.before-nix-darwin`. Keep that backup until sudo Touch ID
behavior has been verified.

## Treat authentication changes as exclusive operations

Claude Code credentials are isolated by each profile's `CLAUDE_CONFIG_DIR`.
Before `claude-account auth-login PROFILE`, exit only that profile's sessions.
Running plain `claude auth login` against the same directory bypasses the lock;
use the wrapper for credential changes. Transcripts are shared, so check data
handling before resuming under another organization. See [AI agent configuration](ai-agents.md).
