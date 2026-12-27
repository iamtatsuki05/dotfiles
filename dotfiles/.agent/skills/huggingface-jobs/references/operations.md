# Launch, monitor and recover

## Before dispatch

1. Check the [training plan](training.md), live cost estimate, namespace and any required resource group. Confirm the approved code, inputs, accelerator, duration, secret scope and persistent destination. A short test, a full run and a restart are separately billable. Respect explicit authorization already given.
2. Review the exact source and dependencies. Forward credentials only to trusted code when necessary. `--secrets HF_TOKEN` forwards the selected credential by name. Use least privilege with the required Jobs, input read and output write permissions. Avoid literal tokens, `--env` for secrets and unreviewed remote scripts.
3. For private model output verify `hf models info "$dest" --expand private,sha --json` and record the prior revision. If a new repo is authorized, create it with `hf repos create "$dest" --type model --private` and recheck. An existing public repo stays public. Stop on ambiguous access or visibility. Check that writing a new revision is intended. For buckets use `hf buckets info`.

## Submit once

For the [SFT preview](training.md), keep the same Bash variables and the private job directory. Recheck the account, source and preview after any changes. The following block **starts paid compute** and enables model upload. Run only after authorization. Keep the path for recovery.

```bash
mkdir "$job/attempted" || exit 1
"${launch[@]}" --quiet "${train[@]}" > "$job/id" || exit 1
id=$(cat "$job/id")
[[ "$id" =~ ^[[:alnum:]_-]+$ ]] || exit 1
ref="$ns/$id"
printf '%s\n' "$ref" > "$job/ref"
hf jobs inspect "$ref" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["status"]["stage"])'
```

For custom scripts or images use the same reviewed command with only `--dry-run` removed and `--quiet` added before the script or image. Reserve the attempt before sending. Store namespace, label, ID, input revisions and destination outside the repository. A label is not an idempotency key. After a lost response or malformed ID, keep the marker, recover the namespace and name from `$job/identity` and check `hf jobs ps --namespace "$ns" --all --name "$name" --json`. Match creation time, source, settings and owner. If unclear, report uncertainty once and do not resubmit.

## Monitor and collect

- Resume with `ref=$(cat "$job/ref")`. Use one local worker with `hf jobs wait "$ref" --timeout 25m --quiet`, adjusting the wait to the remaining wall-clock allowance. It includes queueing. The launch timeout applies to the remote run. A nonzero wait may mean failure or a local timeout. Inspect the same ID either way.
- Use `hf jobs inspect "$ref" --json` for state, `hf jobs stats "$ref"` for utilization and `hf jobs logs "$ref" --tail 30` for diagnostics. Redact private values. Check actual accelerator use and training progress before claiming success. Report only blockers, agreed budget thresholds or completion.
- To stop an authorized, verified running job use `hf jobs cancel "$ref"` and confirm terminal status. Interrupting the client only stops local monitoring. Never use `rerun` as a status check.
- Verify the output repo is private and the revision changed with `hf models info "$dest" --expand private,sha,siblings --json`. Match it to this job and check expected weights or adapters, tokenizer, metrics and checkpoint files. Download requested files with `hf download "$dest" --revision "$sha" --local-dir "$out"` and explicit filenames, or inspect the mounted bucket with `hf buckets ls` and retrieve files via `hf buckets cp`. Use a fresh directory, check sizes and hashes, and report verified paths, revision, job ID, elapsed time and cost basis.
- For recovery, verify the last complete checkpoint, matching model, training configuration and optimizer state. Pass a mounted checkpoint path to a trainer that supports `--resume_from_checkpoint`. Avoid overwriting the only good checkpoint. Get authorization for any additional compute. Retain the recovery record until results are verified. Clean up only the job files you created when they are no longer needed.
