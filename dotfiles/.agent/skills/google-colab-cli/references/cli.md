# Native CLI and account changes

Use the installed version's help for command-specific flags. Examples below use explicit OAuth2. Replace the session name with the one you own and pass --config before the command for isolated state.

```bash
colab --auth=oauth2 new -s work --gpu T4
colab --auth=oauth2 status -s work
colab --auth=oauth2 upload -s work ./data.csv /content/data.csv
colab --auth=oauth2 install -s work -r requirements.txt
colab --auth=oauth2 exec -s work --timeout 3600 -f train.py
colab --auth=oauth2 download -s work /content/out.txt ./out.txt
colab --auth=oauth2 stop -s work
colab --auth=oauth2 sessions
```

For a short, self-contained script, colab --auth=oauth2 run --gpu T4 --timeout 3600 train.py creates and releases its own session. Collect any required VM-local files before termination. exec takes a Python file or stdin. A client timeout or lost connection does not prove the process stopped. Check the existing run before retrying. The new command without a GPU or TPU flag requests CPU. Check colab new --help for the supported TPU and GPU options. Do not upgrade the CLI as part of ordinary job operation.

## Switching identities

The --config flag isolates session mappings only. It does not switch the account. Check whoami and sessions before making changes. If the account is wrong, preserve existing jobs and their recovery paths. For an explicitly requested switch, collect results and stop only the jobs authorized for cleanup. Once no running work depends on this login, use colab --auth=oauth2 logout, then colab --auth=oauth2 whoami and verify the new account, sessions and usage. Logout can clear local credentials while a VM remains active. Do not delete token files or revoke shared credentials.

Use --auth=adc only in an explicitly selected, already configured ADC workflow. Do not mount Drive, create a Cloud project or purchase compute to work around an allocation error. Treat sign-in, permissions and Drive prompts as separate decisions.
