# Tests

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](../docs/README.md) · [日本語](README_JA.md)

Run commands from the repository root. Use `zsh tests/run.sh --list` to see the
check groups and `zsh tests/run.sh --syntax-only` to check shell syntax.

**Run the full suite on a disposable host.** Keep personal settings, credentials,
and shared Docker daemons out of reach. System startup files can reset `HOME`
or `PATH` after a test sets them.

## Layout

### Runner and fixtures

- [`run.sh`](run.sh) · Default tests in execution order.
- [`test_dotfiles_test_runner.sh`](test_dotfiles_test_runner.sh) · Test runner self-checks.
- [`lib/`](lib/) · Shared assertions, fixture helpers, and shell-runtime matrix helpers.
- [`test_fixture_isolation.sh`](test_fixture_isolation.sh) · Kernel-enforced filesystem, external-network, and privileged-command denial.
- [`integration/`](integration/) · Separate tests that require additional runtimes. The default suite excludes these.

### Shell and home files

- [`test_runtime.py`](test_runtime.py) · Command lookup and temporary files in Bash and zsh.
- `test_chezmoi_*.sh` · Chezmoi source state and rendered-home checks.
- [`test_multi_shell_config.sh`](test_multi_shell_config.sh) · Source/render checks, macOS feature on/off, and Zsh completion isolation across the shell adapters.
- [`test_setup_shell.sh`](test_setup_shell.sh) · Bootstrap allowlist, csh/tcsh startup preservation and exact-once loading, preflight, dry-run, and verify.

### Setup and maintenance

- [`test_feature_flags.sh`](test_feature_flags.sh) · Bootstrap feature reader validation and stale-value rejection.
- `test_macos_*.sh` · macOS installer/update routing and Nix module on/off evaluation.
- [`test_nix_migration.sh`](test_nix_migration.sh) · Nix / Homebrew migration and package configuration checks.
- [`test_update_dotfiles.sh`](test_update_dotfiles.sh) · Argument validation, failed pulls, and `flake.lock` protection in local Git repositories.
- [`test_cleanup_storage.sh`](test_cleanup_storage.sh) · Docker and Time Machine opt-ins and symlink protection using test commands.
- `test_agent_*.sh` · AI agent config, support matrix, and upstream skill checks.

## Run the full suite

Use Python 3.13, Node.js 22, zsh, Bash 5, and chezmoi to match
[GitHub Actions](../.github/workflows/dotfiles-test.yml). On macOS the suite
also uses Bash 3.2 at `/bin/bash`. Install Python dependencies in a virtual
environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r tests/requirements.txt
zsh tests/run.sh
```

On macOS, the installer, update, and storage cleanup tests use `sandbox-exec`
to restrict writes outside their temporary directories, network access, and
host management commands. These tests stop if isolation fails. Other tests
run without those restrictions. Linux skips macOS-specific tests. If Nix is
available, the suite checks syntax and evaluates modules without switching
generations.

`--skip-chezmoi` runs a subset that omits the home rendering and shell
bootstrap stages. The runner's own tests still need chezmoi. A failure in
an installed optional shell counts as `FAIL`. The suite counts csh and tcsh
as one implementation when both names refer to the same executable.

Run individual checks for the affected scripts on the same disposable host.

```sh
zsh tests/test_cleanup_storage.sh
zsh tests/test_update_dotfiles.sh
zsh tests/test_agent_sync.sh
zsh tests/test_chezmoi_rendered_home.sh
bash tests/test_setup_shell.sh
zsh tests/test_nix_migration.sh
```

## Run tests with additional runtimes

The [DeepSeek Harness test](integration/test_deepseek_runtime.mjs) requires
`npm:@deepseek-ai/dsh@0.2.0-rc.2` installed through mise.
The [Gemini reconnect test](integration/test_gemini_task_reconnect.py) uses
uv to provide FastMCP 4.2.7, a temporary Unix domain socket, and a test
server. On the first run, uv may download dependencies.

```sh
node --test tests/integration/test_deepseek_runtime.mjs
uv run --script tests/integration/test_gemini_task_reconnect.py
```

## Add a test

1. Cover the changed behavior in a `tests/test_*` file ending in `.sh`, `.py`, or `.mjs`.
2. Register the command in [run.sh](run.sh). The `test_claude_account.sh`
   script already runs `test_claude_account_processes.py`, so register it only once.
3. Add a stand-in to `create_runner_fixture` in the
   [runner self-test](test_dotfiles_test_runner.sh). Run
   `zsh tests/test_dotfiles_test_runner.sh` to check registration.
4. For tests that require tools outside the default environment, use
   `integration/` and document their prerequisites and commands on this page.
