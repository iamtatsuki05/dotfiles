---
name: google-colab-cli
description: "Use for Google Colab CLI and Colab Web GPU/TPU allocation, account selection, 503 diagnosis, verified Web-to-CLI handoff, job execution, file transfers, quiet monitoring and safe runtime release. Excludes local Jupyter and managing GCP infrastructure."
---

# Google Colab

## Choose the operation

- For a status question, read the service once. Check the job's latest output or exit marker separately. Leave the running session and any existing monitor alone.
- For an authorized CLI GPU job, use the controller below. For a Web allocation or CLI/Web comparison, read [Web handoff](references/web.md) first.
- GPU availability can change over time. A later CLI request may succeed after an HTTP 503, even with the same account and GPU type. If retries are authorized, use the [bounded allocation wait](references/operations.md) for 502/503/504 responses. It waits 30 minutes between attempts and rechecks that both session lists are empty and the CU balance meets the configured minimum. Stop retrying if an assignment appears or its status is unclear.
- For an existing session, use its original account, state directory and name. For CPU, TPU, or an explicitly requested native CLI workflow, see [native CLI and accounts](references/cli.md).

## Before using compute

Use the installed CLI (mise manages google-colab-cli). Pass the intended authentication method on every call. For personal Colab use OAuth2.

```bash
colab version
colab --auth=oauth2 whoami
colab --auth=oauth2 sessions
colab --auth=oauth2 usage
```

Match the account privately. Check existing assignments, remaining compute units (CU), hourly burn, expected duration, input files and who will collect results and release the VM. Respect existing authorization. A comparison or particular GPU request does not authorize a purchase, an account switch, a different GPU, mounting Drive or GCP billing. Ask only for missing decisions that change scope. Never paste credentials, account details or signed URLs into a report.

## One job on a dedicated GPU

Use the absolute skill directory as SKILL_DIR. The bundled [controller](scripts/colab-control) runs [control.py](scripts/control.py) in the CLI's Python environment. It uses the OAuth2 library shipped with google-colab-cli 0.8.1. Check compatibility before using other releases. The state directory contains credentials. Keep it private and outside repositories.

```bash
ctl="$SKILL_DIR/scripts/colab-control"
job=$(mktemp -d)
"$ctl" "$job" init
# CLI allocation only. For Web follow references/web.md instead.
"$ctl" "$job" new --gpu A100 --min-mib 39000
"$ctl" "$job" put ./train.py /content/train.py
"$ctl" "$job" start /content/train.py --epochs 3
```

Choose the authorized GPU and the workload's minimum VRAM in MiB. Stop on any failed command. The controller checks server assignment, GPU name and memory via nvidia-smi. A verified GPU does not mean training has started. The start command launches one Python process in /content and reserves its job tag before dispatch. Never repeat an ambiguous launch. Check the PID, run.log and exit marker in /content/colab-job-<tag>.

## Quiet by default

Use **one local worker**. Prefer its exit status or the scheduler's completion event. If the user needs a completion signal for a detached controller job, run this once as a background task with a sufficient lifetime.

```bash
"$ctl" "$job" watch --deadline 14400
```

The watcher checks a small job marker every 15 minutes by default and emits one compact terminal event. It never runs training, sends keep-alives, stops a VM or calls a model. Set the deadline in seconds to fit the job and budget. A deadline stops the watcher only. Use a shorter interval near a costly job's expected end. Do not start parallel agent timers, stream logs into chat, or notify on routine retries, successful polls or every job in a batch. For batches, keep per-job results locally and wake the agent only on a blocking failure, an agreed budget threshold or final completion. Report a single snapshot when asked.

## Collect and release

```bash
name=$(cat "$job/name")
colab --auth=oauth2 --config "$job/sessions.json" download -s "$name" "/content/colab-job-$name/run.log" ./run.log
colab --auth=oauth2 --config "$job/sessions.json" download -s "$name" /content/result.json ./result.json
# After verifying expected artifacts, their hashes and any required tracking sync
"$ctl" "$job" release
```

Use the actual output paths. A failed run also needs log collection and cleanup. Check the server listing after release. Stop only the owned runtime. If state is ambiguous or a required artifact is missing, preserve the mapping, raise one actionable alert and avoid reallocating. Remove private state only after release and recovery are confirmed. For an authorized 30-minute allocation retry loop with a CU floor, see [transfers, queues and failure handling](references/operations.md).
