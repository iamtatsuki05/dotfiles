# Training on Hugging Face Jobs

## Choose the workload

- For supervised fine-tuning (SFT), check the model license, access, tokenizer/chat template, dataset revision, split, config and columns. TRL accepts plain `text`, conversational `messages` or prompt/completion pairs. Check a small sample privately. Keep training separate from evaluation.
- For direct preference optimization (DPO), validate paired `chosen` and `rejected` responses and the shared prompt. Use the matching TRL DPO script or trainer, check reference-model memory and review its arguments separately. For group relative policy optimization (GRPO) verify reward functions and generation settings. Do not silently change training method, precision or full fine-tuning to adapters.
- For a local Python file, `hf jobs uv run` sends one script. Declare dependencies in a PEP 723 header or repeat `--with`. Inspect code, dependencies and the entire `[tool.hf-jobs]` header before even previewing. It can request secrets, change the image, mount data or set a namespace.
- For a project with local imports see the project recipe below. For CUDA/system dependencies select a trusted, versioned image. Multi-GPU requires a distributed launcher such as Accelerate and a matching process count.

## Cost and capacity

Use the billing namespace explicitly. Check `hf billing credits info --namespace "$ns"` when needed and compare `hf jobs hardware --json` with the [pricing page](https://huggingface.co/docs/hub/jobs-pricing). Check availability, accelerator memory, host RAM and ephemeral disk for weights, optimizer, data and checkpoints. Budget each attempt using the current hourly rate times timeout seconds divided by 3600. Include proposed smoke tests and full runs separately. Storage and other services may cost extra. A timeout limits runtime, not total spend. If a required hard spending limit cannot be enforced, stop before launch.

## TRL SFT preview

The following Bash example uses a **new, private** output model repo. Set `ns` to the approved billing namespace and `dest` to the intended full model ID. Adapt the public example inputs. Save the private job directory path for recovery. Keep placeholders out of live commands. A preview may use placeholder IDs. No local Torch or TRL installation is required.

```bash
set -euo pipefail
: "${ns:?billing namespace}" "${dest:?output owner/model}"
umask 077
mkdir -p "$HOME/.local/state/hf-jobs"
job=$(mktemp -d "$HOME/.local/state/hf-jobs/run.XXXXXXXX")
name="sft-$(python3 -c 'import secrets; print(secrets.token_hex(8))')"
printf '%s\n' "$ns" "$name" "$dest" > "$job/identity"
curl -fsSL https://raw.githubusercontent.com/huggingface/trl/dd872e1bc0a1adae06d3629913d112ba23f679e2/trl/scripts/sft.py -o "$job/sft.py"
echo "9a32001652c65ca992c0ba66a2128980f2abaaa0aae01e30cc1e237dfe2c36ef  $job/sft.py" | shasum -a 256 -c -
launch=(hf jobs uv run --namespace "$ns" --name "$name"
  --flavor a10g-small --timeout 20m --attempts 1 --detach
  --with trl==1.20.0 --secrets HF_TOKEN)
train=(-- "$job/sft.py"
  --model_name_or_path Qwen/Qwen2-0.5B-Instruct
  --dataset_name trl-lib/Capybara --dataset_train_split train
  --max_steps 10 --per_device_train_batch_size 1 --max_length 512
  --output_dir output --push_to_hub --hub_model_id "$dest"
  --hub_private_repo true --report_to none)
"${launch[@]}" --dry-run "${train[@]}"
```

Keep Jobs flags before `--` and script arguments after it. Review the resolved preview privately. A dry run validates the launch configuration only. It does not prove training arguments, GPU fit, permissions or successful uploads. The example pins the TRL script and package, not the complete environment. Record input SHAs with `hf models info` and `hf datasets info`. For a required fixed dataset revision use a custom script that passes the revision to the loader.

For a long run, estimate duration from measured steps/second plus setup, evaluation and upload time. Make a fresh plan with explicit steps or epochs and budget. Use `--save_steps N --hub_strategy checkpoint` with a private Hub destination, or mount an approved private bucket with `-v hf://buckets/owner/bucket:/checkpoints` and write to a unique subdirectory. Verify remote checkpoints before relying on recovery. The job disk disappears on exit, failure or timeout. Trackio, W&B and other trackers require separate permission and visibility checks.

## Project preview

Set `stage` to a fresh directory outside the repo containing only approved files. Set `ns` and a fresh `name` as in the SFT example. Exclude credentials, caches, private data and Git history. A live local mount uploads to a bucket. Check owner, visibility, retention and costs before dispatch. Copy the read-only mount to writable space. The script must save outputs externally before exit.

```bash
hf jobs run --dry-run --namespace "$ns" --name "$name" --detach --attempts 1 \
  --flavor a10g-small --timeout 30m -v "$stage:/src:ro" \
  ghcr.io/astral-sh/uv:python3.12-bookworm -- \
  sh -ec 'cp -R /src /tmp/work && cd /tmp/work && uv run train.py'
```

See [TRL training with Jobs](https://huggingface.co/docs/trl/jobs_training) and [Hub training recipes](https://huggingface.co/docs/hub/jobs-training). Continue with [job operations](operations.md) only within authorization.
