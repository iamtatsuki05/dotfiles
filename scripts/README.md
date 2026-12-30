# Scripts

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](../docs/README.md) · [日本語](README_JA.md)

This directory contains setup, migration, update, sync, and test helper scripts used by the dotfiles workflow.

## Layout

### Install and maintain

- `*_install.sh`, `install_*.sh` · Install and apply Nix, Homebrew, and Mac App Store apps.
- [`update_dotfiles.sh`](update_dotfiles.sh) · Pull upstream changes, apply settings, then update packages.
- [`update_managed_versions.sh`](update_managed_versions.sh) · Update packages only. Use `--only` to limit the scope.
- [`cleanup_storage.sh`](cleanup_storage.sh) · Preview cleanup by default. Docker and Time Machine require [separate options](../docs/maintenance.md#select-docker-and-time-machine-cleanup-separately).

### Manage agents

- [`setup_agent_files.sh`](setup_agent_files.sh) · Canonical AI agent config, hook, skill, and pet sync script.
- [`setup_hermes_agent.sh`](setup_hermes_agent.sh) · Installs or updates Hermes Agent through its official shell installer, because upstream dropped pip/PyPI and Homebrew distribution.
- [`setup_muse_app.sh`](setup_muse_app.sh) · Installs Meta's Muse for Mac app from its Sparkle appcast after verifying Meta's signature and notarization; skips an existing install.
- [`setup_muse.sh`](setup_muse.sh) · Installs Muse Code through its official shell installer without editing shell rc files; the launcher updates itself afterwards.
- `waza_eval_*.sh` · Compatibility wrappers for Waza / agent eval entrypoints.
- [`agent-run-compact`](agent-run-compact) · Opt-in command wrapper that bounds successful agent output while retaining diagnostic failure logs.
- [`agent_skill_upstreams.py`](agent_skill_upstreams.py) · External skill update and security review manifest tool.
- [`analyze_agent_delegation.py`](analyze_agent_delegation.py) · Aggregates Codex subagent dispatch and observed-overlap metrics without emitting prompt, response, tool-argument, or tool-output content.

### Shared code

- [`agent/`](agent/) · Waza evaluations and the [Pi and Muse settings merge](agent/merge_runtime_configs.py). Run `setup_agent_files.sh` to sync settings.
- [`lib/`](lib/) · Shared shell helpers. Both update scripts use the same [option parser](lib/update_options.sh).
- [`utils/`](utils/) · Smaller utility scripts that are not part of the primary setup path.

## Ownership of Muse hooks

`setup_agent_files.sh --only muse` merges the managed hooks into the existing
`settings.json`. It preserves personal scripts and their matchers, including
when a group also contains a managed hook. A missing script directly under
the Muse `hooks/` directory counts as a retired hook. Keep personal scripts
that may be temporarily unavailable in a separate directory.

## Update Rules

- Keep scripts non-interactive by default where they are used from tests or automation.
- Prefer shared helpers in `lib/` for repeated shell behavior.
- Source `lib/runtime.sh` before using `lib/homebrew.sh`. Both use the same
  executable lookup, which skips empty `PATH` entries and special files.
- Do not hard-code secrets.
- For destructive operations, keep dry-run or explicit confirmation paths.
- Update tests when changing script behavior.

## Compact Agent Output

`agent-run-compact` affects only commands explicitly passed to it. Direct human invocation remains unchanged.

```bash
agent-run-compact -- pytest tests/
agent-run-compact --verbose -- pytest tests/
```

Compact mode prints a bounded success summary, emits a low-frequency heartbeat, and removes the successful temporary log. On failure or interruption it returns the original shell status, prints diagnostic excerpts, and retains the private full log at the reported path. `--verbose` streams the child command directly without capture or wrapper summaries.

Do not wrap commands that may print secrets. Treat a retained failure log as sensitive and delete it after diagnosis.

## Common Checks

```bash
zsh tests/run.sh --syntax-only
python3 scripts/agent_skill_upstreams.py check
```

Read the [test instructions](../tests/README.md) before running the full suite on a disposable host.
