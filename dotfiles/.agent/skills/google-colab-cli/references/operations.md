# Transfers, queues and exceptions

**Inputs.** Compare the local run manifest with the canonical training arguments, code revision, model or embedding table, data hashes and tracking ID. The controller's put command transfers one file in 32 MiB pieces, retries failed piece writes at most twice, and verifies the joined file before publishing it without replacing an existing target. Use a unique destination on a new VM. Check free storage before a large transfer. If verification times out, inspect the existing destination and its hash before repeating work. For a multi-file bundle, verify the unpacked manifest as well. Never move unrelated data or credentials.

**Scheduling.** Check live candidates just before launch, under the same lock used by the original scheduler. Prepare the GPU and data first. Exclude already submitted, claimed, completed and hardware-pinned jobs. Record ownership before starting, and release the claim only after a verified handoff or confirmed process exit. Preserve the original batch, sequence length, learning rate, seed, data order and evaluation settings. On a smaller card use gradient accumulation only when explicitly allowed and validated against a reference. Do not silently mix incompatible runs. Restore the right code and inputs between experiments on the same VM.

**Failure handling.** Capture the timestamp, elapsed seconds, requested hardware, HTTP status, configured retry count and whether an assignment exists. Keep raw CLI output private. Check sessions after each uncertain allocation. Never infer availability from eligibility or balance alone.

| Signal | Next action |
|---|---|
| 400 or rejected device | Check spelling and entitlement. A different accelerator requires authorization. |
| 401 or 403 | Verify identity and scopes. Do not retry a login failure as resource pressure. |
| 412 or session limit | Reconcile assignments. Keep existing jobs running. |
| 502, 503, 504 or timeout | Cause unknown. Check Web prompts and sessions, then retry only when no new assignment exists. |
| Missing kernel or stale local session | Confirm the original server assignment, worker state and recoverable outputs before a restart. |

**Optional allocation wait.** Only when the user wants repeated allocation attempts, run one local worker. For example, after init, use the following if the duration and CU reserve fit the approved budget.

```bash
"$ctl" "$job" new --gpu A100 --min-mib 79000 --attempts 3 --min-cu 40
```

The default is one attempt. With explicit retries the controller waits 30 minutes between 502/503/504 replies only when both local and server listings show no assignment. It checks again and checks the CU floor before each new request. Creating "$job/cancel" prevents the next attempt. The CU floor is a start condition, not a spending cap. Failures go to the private allocation.jsonl file. An ambiguous outcome retains allocation.pending. Reconcile it in Web before using a fresh directory. Never use polling to keep a runtime artificially alive.

**Recovery.** The controller stores one local start marker and launches a detached script once. A missing remote exit marker can mean an incomplete start, a stopped VM or a job still running. Inspect the owned session before taking further action. If a result transfer fails, preserve the only copy until recovered, retain ownership and report the ongoing CU rate. Verify remote tracking records separately if the job used offline logging. For a confirmed orphan with no recoverable work, release only that identified VM in Manage sessions and verify it disappeared. A tab closing or a logout is insufficient.
