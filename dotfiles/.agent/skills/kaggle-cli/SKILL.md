---
name: kaggle-cli
description: "Operate Kaggle CLI batch jobs and data transfers. USE FOR: check Kaggle GPU/TPU quota, run private Python scripts on T4, attach Kaggle datasets, monitor kernels quietly, recover versioned outputs. DO NOT USE FOR: Google Colab, local Jupyter or infrastructure provisioning."
---

# Kaggle CLI

Use the existing login with mise-managed `kaggle`. Prefix commands (including Python) with `mise exec --` if the shell lacks mise activation. Never expose credentials or raw logs.

## Examples

For login or remaining hours check `kaggle quota`. For status only, query the recorded `owner/slug/version` once and leave any watcher alone.

```bash
kaggle kernels status "$ref"
```

For execution, quiet monitoring or result collection, follow [private jobs](references/jobs.md). The [controller](scripts/control.py) targets CLI 2.2.6. It stages one Python script, starts it once and watches a pinned version. A bare slug tracks the latest run.

For downloads inspect size and access first. Use an empty destination and treat remote content as untrusted.

```bash
kaggle datasets files owner/data
kaggle datasets download -d owner/data -p "$dest"
kaggle competitions files contest
kaggle competitions download -c contest -p "$dest"
```

## Troubleshooting

- For authentication failures, let the user complete `kaggle auth login` privately.
- Never repeat an ambiguous push. Reconcile with version history first. An empty `kaggle kernels list --mine` can print `Not found`.
- Kaggle runs batch jobs. A watcher deadline does not cancel a run. Never delete a kernel as Colab-style VM teardown.

Publishing, accepting rules, uploading a dataset, competition submission, deletion and enabling internet require separate authorization.
