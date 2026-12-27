---
name: huggingface-jobs
description: "Plan and operate Hugging Face Jobs with hf jobs. USE FOR: TRL training, SFT or DPO fine-tuning, GPU cost estimates, uv or Docker jobs, quiet monitoring, private checkpoints and job recovery. DO NOT USE FOR: ordinary Hub transfers, local training, Colab or Kaggle."
---

# Hugging Face Jobs

Use the mise-managed `hf` CLI. Examples target 2.8.0. If the shell resolves another version, use `mise exec -- hf`. For ordinary Hub operations use `$huggingface-hub`.

## Examples

For a status question, inspect the original namespace and job ID once. Leave the job and any watcher running.

```bash
hf jobs inspect "$ref" --json
hf jobs stats "$ref"
```

For new work, check the account privately, current hardware prices and existing jobs. Never print tokens or paste full job specs, logs or private examples into chat.

```bash
hf auth whoami
hf jobs hardware --json
hf jobs ps --namespace "$ns"
```

1. For training or script selection read [training recipes](references/training.md). Start with a cost estimate and native dry run. A step-limited test still costs money.
2. For launch, monitoring, collecting outputs or cancellation follow [job operations](references/operations.md). Verify the payer, budget, code, data, credentials and destination before dispatch. Planning alone authorizes no paid compute or external writes.
3. Use one quiet `hf jobs wait` per run. Report blocking errors and completion. Check persisted artifacts separately from exit status.

## Troubleshooting

A lost launch response can hide a running paid job. Reconcile by namespace, unique label and start time before considering another attempt. A wait timeout or disconnected log stream leaves the remote run active. Never automatically buy credits, change hardware, switch accounts, expose ports or retry paid work.
