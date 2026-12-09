# Maintenance

[日本語](maintenance_JA.md) · [Documentation index](README.md)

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

It pulls with `git pull --ff-only`, applies chezmoi files, agent files, and Git
hooks with `scripts/apply_updates.sh`, and then runs the same update as
`mise run package-update`, which also installs missing tools. Arguments go to
`scripts/update_managed_versions.sh` unchanged. Because the update regenerates
`flake.lock`, a locally modified `flake.lock` is backed up to a temporary
directory and restored to HEAD before the pull (not with `--only mise` or
`--only hermes`). Git stops the pull if other local changes conflict.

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

```sh
# Full local suite.
zsh tests/run.sh

# Equivalent mise task.
mise run dotfiles-test

# Focused checks for common ownership boundaries.
zsh tests/test_chezmoi_source_state.sh
zsh tests/test_chezmoi_rendered_home.sh
zsh tests/test_nix_migration.sh
zsh tests/test_agent_sync.sh
```

The test runner checks shell syntax, helper scripts, generated chezmoi source
drift, and rendering into a temporary home. The rendered-home integration
check is skipped when chezmoi is unavailable locally. GitHub Actions installs
chezmoi and runs the suite on macOS and Ubuntu.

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

When the disk is nearly full, `storage-cleanup` (alias `cleanup`) runs the same
package cleanup with `--include-mise` but keeps only 14 days of Nix generations
(30 days in `package-cleanup`). It also clears caches that tools download again
on demand: npm, bun, Go modules, the Hugging Face hub/xet/datasets caches
(tokens are kept), gcloud logs, and the Chrome cache. Symlinked cache
directories are skipped. On macOS it then thins Time Machine local snapshots,
because they keep deleted data on disk until they expire; this removes local
restore points but not backups on the Time Machine disk.

```sh
mise run cleanup                          # dry-run; shows cache directory sizes
mise run cleanup -- --apply
mise run cleanup -- --apply --with-sudo   # also old Nix system generations
```

`docker system prune --all --force` removes every unused image, stopped
container, network, and build cache on the daemon, including those of other
users on a shared Linux host. Volumes are kept. Clearing the Hugging Face cache
means models download again on next use. `--with-sudo` runs
`sudo nix-collect-garbage --delete-older-than 14d`, which removes rollback
targets of every profile older than 14 days (`--older-than` changes both
limits). Device backups, agent conversation logs, and documents are never
touched.
