# Maintenance

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](README.md) · [日本語](maintenance_JA.md)

[Update](#update-an-existing-clone) · [Tasks](#choose-the-smallest-update-task) · [Git hooks](#understand-pull-hooks) · [Tests](#run-checks-before-sharing-a-change) · [Cleanup](#reclaim-package-manager-space-carefully)

Update the repository first, then apply only the configuration layers that
changed. Pull hooks keep lightweight managed files synchronized, but they do
not replace an explicit Nix or mise update.

## Update an existing clone

To bring this host up to date with tools that another host added to mise,
Homebrew, or Nix, run one command:

```sh
mise run update                       # CLI only
mise run update -- --with-gui-apps    # also GUI apps and Homebrew casks
```

`mise run update` validates the arguments and checks the current branch's
upstream before running `git pull --ff-only`. Then `scripts/apply_updates.sh`
applies chezmoi files, agent settings, and Git hooks. The original arguments
go to `scripts/update_managed_versions.sh`. The `--only` option limits the
final package update. The pull and configuration steps still run.

Updates that regenerate `flake.lock` stop if it has staged changes, is missing,
or is a symlink or another non-regular file. The script saves unstaged edits
to a temporary file, prints its path, and restores the version from HEAD.
If the pull fails, it restores your edits unless the file changed during the
pull. If a later step fails, compare the printed backup with the current file.
The `--only mise` and `--only hermes` scopes leave local edits in place.
Git stops the pull if local changes conflict.

To review each layer step by step instead:

```sh
cd ~/src/dotfiles
git pull --ff-only

# Preview and apply chezmoi-managed home files.
zsh scripts/chezmoi_apply.sh --dry-run
zsh scripts/chezmoi_apply.sh --mark-default

# Build-check and apply the CLI Nix profile.
zsh scripts/nix_install.sh --cli-only --dry-run
zsh scripts/nix_install.sh --cli-only
```

For a desktop host that should also update GUI applications:

```sh
zsh scripts/nix_install.sh --with-gui-apps
```

Run the Nix step whenever `flake.nix`, `flake.lock`, or `config/nix/` changes.
Run the agent sync after changes under `dotfiles/.agent/`.

## Choose the smallest update task

```sh
# Update only flake.lock.
mise run lock-update

# Update only the nixpkgs input.
mise run lock-update-nixpkgs

# Update and apply Nix-managed tools.
mise run nix-update

# Refresh nixpkgs, then apply the Nix package set.
mise run nixpkgs-update

# Update mise-managed tools within configured release lines.
mise run mise-update

# Update Nix, mise-managed tools, and Hermes Agent.
mise run package-update
```

When `features.macos` is `true` (the default), `mise run package-update` uses the
CLI Nix profile by default on macOS when Homebrew GUI fallback entries exist.
Add `-- --with-gui-apps` to apply both the Nix GUI package set and Homebrew-managed
GUI fallback apps. Use
`mise run hermes-update` when Hermes Agent is the only target.

With `features.macos` set to `false` on macOS, `--with-gui-apps` does not enable
GUI packages or managed Homebrew updates. CLI packages and mise remain enabled.
See [Disable optional macOS features](configuration-ownership.md#disable-optional-macos-features).

### Repair an Antigravity CLI installation

If Homebrew reports `already a Command Wrapper` for `bin/agy`, run this from
the repository root on macOS:

```sh
bash scripts/repair_antigravity_cli.sh
```

The script checks the signature of the old executable, saves it at the path it
prints, and installs the Homebrew cask. If installation fails while `bin/agy`
is empty, it restores the original executable. After the repair, rerun
`mise run package-update -- --with-gui-apps`.

## Understand pull hooks

`main.sh` installs three repository-local Git hooks:

- `post-merge` runs after a merge or ordinary `git pull`.
- `post-rewrite` runs after operations such as `git pull --rebase`.
- `post-checkout` runs after a branch checkout.

They call `scripts/apply_updates.sh`, which applies chezmoi files, synchronizes
AI agent files, and refreshes the hooks. They do not switch nix-darwin or Home
Manager, uninstall Homebrew, or install mise tools.

Agent synchronization also no longer installs missing Hermes MCP dependencies.
If needed, run `zsh dotfiles/.agent/sync.sh --install-deps` explicitly; this may download packages.


Reinstall them manually with:

```sh
zsh scripts/setup_git_hooks.sh
```

## Scheduled repository pulls

The `full` profile declares `dotfiles-auto-update` as a nix-darwin launchd
agent on macOS when `features.macos` is `true`, and as a Home Manager systemd
user timer on Linux regardless of that flag. It runs
`git pull --ff-only` in `${HOME}/src/dotfiles` every day at 06:00 and writes
logs to `/tmp/dotfiles-git-pull.log`.

With the macOS feature enabled, activation also removes the legacy managed
cron block when it is still present. Setting the feature to `false` removes the
managed launchd agent on the next Nix switch; it does not clean up legacy cron.

This scheduled pull has the same boundary as the Git hooks: it does not make a
new Nix generation merely because the flake changed.

## Run checks before sharing a change

From the repository root, run `zsh tests/run.sh --syntax-only` to check Bash
and zsh syntax. Use `zsh tests/run.sh --list` to see the check groups.

Review the [dependencies and isolation requirements](../tests/README.md)
before running `zsh tests/run.sh` or `mise run dotfiles-test` on a disposable
host. GitHub Actions installs chezmoi on both macOS and Ubuntu and renders
the configuration into a temporary home.

## Reclaim package-manager space carefully

Cleanup is a dry-run unless `--apply` is supplied:

```sh
mise run package-cleanup
mise run package-cleanup -- --apply
mise run package-cleanup -- --include-mise
mise run package-cleanup -- --include-mise --apply
```

The task can delete old Nix generations and caches. Removing generations
reduces rollback history. `--include-mise` also prunes unused mise tool versions
and stale mise caches. Review the printed targets before applying cleanup.

### Select Docker and Time Machine cleanup separately

`mise run cleanup` is an alias for `storage-cleanup`. With `--apply` alone,
the task leaves Docker and Time Machine untouched. To include both steps as
in earlier versions, specify both options.

| Additional option | Effect with `--apply` |
|---|---|
| `--prune-docker` | Runs `docker system prune --all --force` across the connected daemon. It removes stopped containers, unused images and networks, and build cache. Volumes remain, but changes stored only in the containers are lost. |
| `--thin-local-snapshots` | Runs `tmutil thinlocalsnapshots / 999999999999 4` on macOS. This can remove every local restore point. |

Preview the commands before you delete anything. These examples make no deletions.

```sh
mise run cleanup
mise run cleanup -- --prune-docker
mise run cleanup -- --thin-local-snapshots
```

Add `--apply` to the command you reviewed to perform the cleanup. On a shared
Docker daemon, the deletion affects other users too. Before removing local
snapshots, check that you can recover the data you need from an external backup.

Both options include the default cleanup. It runs `package-cleanup --include-mise`,
clears npm, bun, Go, Hugging Face, and Chrome caches, and removes gcloud logs.
Hugging Face keeps its tokens and downloads models again on demand. For
directories the script clears directly, it skips any path with a symlink below
the home directory.

The default Nix retention period is 14 days for `cleanup` and 30 days for
`package-cleanup`. Add `--with-sudo` to remove old generations across all
profiles, including system profiles. Set the period with `--older-than 30d`.
The period applies only to Nix. It does not protect Docker data or local snapshots.
