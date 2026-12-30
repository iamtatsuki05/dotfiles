# Gemini Task in T3 Code and the CLI

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README.md) / [Docs](README.md) · [日本語](gemini-task_JA.md)

[Set up](#set-up-a-profile) · [Start a task](#start-a-task) · [Check results](#check-the-result) · [Profiles and updates](#manage-profiles-and-upgrades)

T3 Code and the standalone CLI share the same Gemini Web profiles. Each profile keeps its own sign-in state, history, and local port.

> [!IMPORTANT]
> The [bridge](https://github.com/iamtatsuki05/gemini-web-acp) is unofficial. It sets the reasoning level in requests from a dedicated browser tab. Google may change the protocol or restrict accounts. Use a test account.
>
> Google receives your prompt and any working paths, tool descriptions, and results that T3 Code or connected apps share.

## Set up a profile

Use an Apple Silicon Mac with Python 3.11 or later and Node.js 24 or later. Open T3 Code once. From the repository root, run the [setup script](../scripts/setup_gemini_web_acp.py).

```sh
python3 scripts/setup_gemini_web_acp.py
```

T3 Code normally runs a dedicated Chrome browser in headless mode. For initial sign-in or reauthentication, open the browser for the profile you need. Use a different Google account for each profile.

| Provider | Port | Sign in |
| --- | ---: | --- |
| Gemini Task | 18769 | `gemini-web-acp launch-browser --show` |
| Gemini Task (tatsuki) | 18771 | `gemini-web-acp-tatsuki launch-browser --show` |

Switching modes restarts Chrome for that profile. Wait for active tasks to finish, then close the dedicated browser or run the same command without `--show` to return to headless mode.

## Start a task

In a new T3 Code thread, select the provider, **Task** mode, and **Supervised** permissions. The model and **Reasoning** selectors default to **Neon** and **High**. If Reasoning is missing after an upgrade, open **Settings → Providers → Refresh provider status**.

For the T3 Code CLI, pass `--provider gemini-web-acp --model Neon --option reasoningEffort=high` to `t3 thread start`.

For a one-off request, use **one** of the following commands. Each sends a new task and uses quota.

```sh
printf '%s\n' 'Return only the sum of 37 and 15' | gemini-web-acp run --json -
gemini-web-acp-tatsuki run --model Neon --effort high --json 'Return only the sum of 37 and 15'
```

`run` does not share your working directory automatically. To use an existing [Mac MCP connection](ai-agents.md#connect-a-mac-working-directory-to-gemini-task), add `--app 'Exact connected app name in Gemini'`. Existing approval settings apply. T3 Code retains its local tool connection. Setup adds no tunnels or MCP servers.

## Check the result

The bridge compares an explicit `--effort low`, `medium`, or `high` with the returned `reportedModel`. Low may appear as the model name alone. Use `--effort web` to keep the web setting.

> [!WARNING]
> A mismatch or missing evidence returns an error. The task may already have used quota or triggered actions. Check the original conversation in Gemini before retrying.

```sh
gemini-web-acp models --mode task
gemini-web-acp quota
gemini-web-acp status
```

## Manage profiles and upgrades

- **Add a profile.** In [config/gemini-web-acp.toml](../config/gemini-web-acp.toml), add a name and an unused port such as `work = 18772` under `[profiles]`. Ports 18769 and 18770 are reserved. Rerun setup, then sign in with `gemini-web-acp-work launch-browser --show`.
- **Limit concurrent tasks.** Under `[parallel]`, values such as `default = 1` and `tatsuki = 2` cap simultaneous tasks across T3 Code and the CLI for each profile. Omitted profiles have no local cap. Keep email addresses and credentials out of this file.
- **Apply changes or upgrade.** Wait for active tasks to finish. For each affected profile, run `stop-browser` followed by `stop-daemon` with that profile's command. Rerun setup. Repeat this procedure if the Node.js path changes.
- **Disconnect a profile.** Remove its configuration entries and the corresponding T3 Code provider.

Setup pins the fork commit and Chrome for Testing version and verifies their SHA-256 hashes. Updates are manual. Profiles share the browser binary but store history and sign-in data separately in `~/.local/share/<command>/runtime-data/`.
