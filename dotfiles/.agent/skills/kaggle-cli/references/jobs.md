# Private Kaggle script

Check `kaggle --version`, `kaggle quota` and existing runs. Match the account privately. Confirm the authorized runtime limit, accelerator, code and inputs. Resolve missing details from the project first. Inspect the script for secrets and external imports. Only the staged script is sent as code. Local siblings and command-line arguments do not travel with it. Use a self-contained copy, attach existing sources and verify their actual paths under `/kaggle/input`. Write expected outputs to `/kaggle/working`.

Set `SKILL_DIR` to this skill's absolute directory. Keep the private job directory outside the repository and retain its path for recovery. The [controller](../scripts/control.py) creates a fresh random slug and local metadata with internet disabled. Preparation does not upload anything.

```bash
ctl="$SKILL_DIR/scripts/control.py"
job="$(mktemp -d)/job"
python3 "$ctl" prepare "$job" ./train.py --accelerator NvidiaTeslaT4 --dataset owner/data
```

Use `cpu`, `NvidiaTeslaT4` (T4 pair) or `TpuV5E8` as requested. Omit unused sources, repeat `--dataset owner/data` or `--competition contest` for multiple inputs. Check `stage/main.py` and `stage/kernel-metadata.json` inside the job directory before dispatch. For a specific GPU requirement, verify the actual device and memory in the script before expensive work. Do not silently substitute devices. For other native options or an explicitly requested existing kernel update, inspect `kaggle kernels push --help` and the [metadata schema](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels_metadata.md). Even `--no-run` saves a remote version.

Only start an authorized run. Stop on any failed command. The run timeout limits execution in seconds. A wall-clock deadline also includes queuing, detection delay and collection. Reserve time for retrieval and bound the watcher by the remaining time. Completion by a fixed time is not guaranteed.

```bash
python3 "$ctl" start "$job" --timeout 3600
ref=$(cat "$job/ref")
python3 "$ctl" watch "$ref" --deadline 4200
```

- Start reserves `attempted` before pushing. Never clear it or create a replacement to retry a lost response. Check the staged ID against Kaggle's version history, timestamps and source. If the version is uncertain, stop and report that once. If inputs were rejected, a version may already be running. The helper suppresses raw CLI errors to protect credentials. Diagnose with read-only quota, version status and source access checks.
- Use one local watcher per requested run. It checks the pinned version every five minutes and emits one terminal result. A deadline or CLI error stops only the watcher. Resume with the same reference. For batches, report blocking errors and the final summary. Avoid polling chat and streaming logs.
- On failure inspect `kaggle kernels logs "$ref"` privately and summarize only the relevant error. For a requested cancellation, verify ownership and the exact running version in Kaggle's UI. Check status afterwards. `kernels delete` deletes the kernel.

## Collect and verify

After `COMPLETE`, list files with `kaggle kernels files "$ref"` and follow pagination. Download to an empty private directory. Use an anchored regex for the requested relative path.

```bash
out=$(mktemp -d)
kaggle kernels output "$ref" -p "$out" --file-pattern '^result\.json$' --quiet
test -s "$out/result.json" && python3 -m json.tool "$out/result.json" >/dev/null
```

The CLI can also write a log despite the filter. Deliver only requested files, verify their contents against the task and record hashes when needed. A successful command can match zero files. Missing artifacts require investigation, not another push. Report the version, result, verified local paths and any unresolved state. Keep private state until recovery is complete.
