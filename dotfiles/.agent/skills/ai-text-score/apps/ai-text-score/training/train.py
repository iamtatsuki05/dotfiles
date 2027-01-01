"""Stage 4: train an EditLens-style ordinal-bucket detector and save it in the layout `EditLensDetector.load` reads.

Candidate B, fresh LoRA on a permissive base (head freshly initialised):
    uv run --group train python training/train.py --base Qwen/Qwen3-1.7B --out ~/.cache/ai-text-score/train/model-b
Candidate A, continue the published EditLens merged model (new LoRA, head initialised from its head.safetensors):
    uv run --group train python training/train.py --base iamtatsuki05/Llama-3.2-3B-EditLens-merged --resume-head ...

Defaults follow EditLens Appendix C.3: 1 epoch, AdamW, batch 24 (micro-batch x grad-accum), constant lr 3e-5,
LoRA on all linear projections, LayerNorm+linear head, cross-entropy over buckets. Inference score = expected bucket.
The LoRA is merged into the base before saving, so the app loads the result without peft.

Colab: `pip install peft pyarrow`, then upload this script, prompts.py and the app's __init__.py,
detector.py, device.py and types.py (colab_stage --upload src/ai_text_score/X.py:/content/app_X.py).
When `ai_text_score` is not installed, the script rebuilds the package from the app_*.py copies next to itself.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from prompts import prompt_split
from safetensors.torch import load_file
from transformers import AutoModelForSequenceClassification, AutoTokenizer

try:
    from ai_text_score.detector import MODEL_REPO, MODEL_REVISION, NormedLinear, _normalise, save_layout
except ImportError:  # Colab uploads cannot create directories: rebuild the package from the flat app_*.py copies
    _here = Path(__file__).resolve().parent
    _pkg = _here / "src" / "ai_text_score"
    _pkg.mkdir(parents=True, exist_ok=True)
    for _f in _here.glob("app_*.py"):
        (_pkg / _f.name.removeprefix("app_")).write_text(_f.read_text())
    sys.path.insert(0, str(_here / "src"))
    from ai_text_score.detector import MODEL_REPO, MODEL_REVISION, NormedLinear, _normalise, save_layout

N_BUCKETS = 4
MAX_LEN = 1024
LORA_TARGETS = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")  # Llama and Qwen3
SLICES = ("lang", "domain", "generator", "kind", "prompt_split")
MAX_CLASS_WEIGHT = 5.0
DEFAULT_BASE = "Qwen/Qwen3-1.7B"


@dataclass(frozen=True)
class Example:
    ids: list[int]
    bucket: int
    meta: dict[str, str]


# ---------------------------------------------------------------- data


def read_rows(path: Path, split: str, exclude_generators: Sequence[str] = ()) -> list[dict[str, Any]]:
    """Rows of one split with the derived `prompt_split` slice ("train"/"test" for edits, "none" for the rest).

    `exclude_generators` drops rows from this read only; callers pass it for the train split, so evaluation
    still sees held-out generators."""
    import pyarrow.parquet as pq

    cols = ["text", "bucket", "split", "prompt_id", "lang", "domain", "generator", "kind"]
    rows = [r for r in pq.read_table(path, columns=cols).to_pylist() if r["split"] == split]
    rows = [r for r in rows if r["generator"] not in exclude_generators]
    for r in rows:
        r["prompt_split"] = prompt_split(r["prompt_id"]) if r["kind"] == "edit" else "none"
    return rows


def encode(
    rows: Sequence[dict[str, Any]], tokenizer: Any, max_length: int, n_buckets: int = N_BUCKETS
) -> list[Example]:
    """Tokenise with the app's `_normalise`, right-truncated like `EditLensDetector.score`."""
    out: list[Example] = []
    for r in rows:
        # AI text without these quirks would be separable from human text by formatting alone.
        if "\n\n" in r["text"] or "  " in r["text"]:
            raise ValueError("text is not canonical (blank line or double space); rerun label.py, which canonicalises")
    for i in range(0, len(rows), 256):
        chunk = rows[i : i + 256]
        enc = tokenizer([_normalise(r["text"]) for r in chunk], truncation=True, max_length=max_length)
        for r, ids in zip(chunk, enc["input_ids"], strict=True):
            if not 0 <= int(r["bucket"]) < n_buckets:
                raise ValueError(f"bucket {r['bucket']!r} outside 0..{n_buckets - 1}")
            out.append(Example(list(ids), int(r["bucket"]), {k: str(r[k]) for k in SLICES}))
    return out


def length_grouped_batches(lengths: Sequence[int], batch: int, rng: random.Random, mega: int = 50) -> list[list[int]]:
    """Shuffle, sort by length inside windows of `mega` batches, cut into batches, shuffle the batches.

    Every index appears exactly once. The longest batch of each window comes first inside the window, and the
    global longest window is moved to the front so an out-of-memory error shows up on step 1, not step 900."""
    idx = list(range(len(lengths)))
    rng.shuffle(idx)
    batches: list[list[int]] = []
    for s in range(0, len(idx), batch * mega):
        window = sorted(idx[s : s + batch * mega], key=lambda i: -lengths[i])
        batches += [window[b : b + batch] for b in range(0, len(window), batch)]
    rng.shuffle(batches)
    if batches:
        longest = max(range(len(batches)), key=lambda b: max(lengths[i] for i in batches[b]))
        batches.insert(0, batches.pop(longest))
    return batches


def collate(examples: Sequence[Example], pad_id: int, device: str) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    width = max(len(e.ids) for e in examples)
    ids = torch.full((len(examples), width), pad_id, dtype=torch.long)
    mask = torch.zeros((len(examples), width), dtype=torch.long)
    for i, e in enumerate(examples):
        ids[i, : len(e.ids)] = torch.tensor(e.ids)
        mask[i, : len(e.ids)] = 1
    labels = torch.tensor([e.bucket for e in examples])
    return ids.to(device), mask.to(device), labels.to(device)


def class_weights(buckets: Sequence[int], n: int = N_BUCKETS, max_weight: float = MAX_CLASS_WEIGHT) -> torch.Tensor:
    """Inverse frequency, scaled so a perfectly balanced set gives all ones; an absent bucket gets weight 1.
    Capped at `max_weight` so a rare bucket cannot dominate the loss."""
    counts = Counter(buckets)
    total = sum(counts.values())
    return torch.tensor([min(max_weight, total / (n * counts[b])) if counts[b] else 1.0 for b in range(n)])


# ---------------------------------------------------------------- metrics


def expected_score(logits: torch.Tensor) -> torch.Tensor:
    """The app's score: 100 * E[bucket] / (n-1)."""
    n = logits.shape[-1]
    return 100 * (torch.softmax(logits.float(), -1) * torch.arange(n)).sum(-1) / (n - 1)


def metrics_from_logits(logits: torch.Tensor, labels: torch.Tensor) -> dict[str, float]:
    """Loss, accuracy, macro-F1 over buckets that occur, and MAE (0-100 scale) of expected score vs the bucket's
    score 100*b/(n-1), the value the app would print for a confident prediction."""
    n = logits.shape[-1]
    pred = logits.argmax(-1)
    f1s = []
    for c in range(n):
        tp = int(((pred == c) & (labels == c)).sum())
        fp = int(((pred == c) & (labels != c)).sum())
        fn = int(((pred != c) & (labels == c)).sum())
        if tp + fn:
            f1s.append(2 * tp / (2 * tp + fp + fn))
    return {
        "n": float(len(labels)),
        "loss": float(torch.nn.functional.cross_entropy(logits.float(), labels)),
        "acc": float((pred == labels).float().mean()),
        "macro_f1": sum(f1s) / len(f1s),
        "mae": float((expected_score(logits) - 100 * labels.float() / (n - 1)).abs().mean()),
    }


def sliced_metrics(logits: torch.Tensor, examples: Sequence[Example]) -> dict[str, dict[str, dict[str, float]]]:
    labels = torch.tensor([e.bucket for e in examples])
    out: dict[str, dict[str, dict[str, float]]] = {}
    for key in SLICES:
        groups: dict[str, list[int]] = defaultdict(list)
        for i, e in enumerate(examples):
            groups[e.meta[key]].append(i)
        out[key] = {g: metrics_from_logits(logits[ix], labels[ix]) for g, ix in sorted(groups.items())}
    return out


# ---------------------------------------------------------------- model


@dataclass(frozen=True)
class Precision:
    device: str
    load_dtype: torch.dtype
    autocast: torch.dtype | None
    scaler: bool


def pick_precision(device: str | None = None) -> Precision:
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    if device != "cuda":
        return Precision(device, torch.float32, None, False)
    # is_bf16_supported() is True on a T4 through slow emulation; native bf16 starts at compute capability 8.
    if torch.cuda.get_device_capability()[0] >= 8:
        return Precision(device, torch.bfloat16, torch.bfloat16, False)
    return Precision(device, torch.float16, torch.float16, True)  # T4: fp16 autocast + grad scaling


def _resume_head(base: str, head: NormedLinear) -> None:
    from huggingface_hub import hf_hub_download

    local = Path(base)
    if local.is_dir():
        path, meta = local / "head.safetensors", local / "meta.json"
    else:
        rev = MODEL_REVISION if base == MODEL_REPO else None
        path = Path(hf_hub_download(base, "head.safetensors", revision=rev))
        meta = Path(hf_hub_download(base, "meta.json", revision=rev))
    n = int(json.loads(meta.read_text())["n_buckets"])
    if n != head.linear.out_features:
        raise ValueError(f"{base} head has {n} buckets, training uses {head.linear.out_features}")
    head.load_state_dict(load_file(str(path)))  # casts into the head's fp32 parameters


def build_model(
    base: str, resume_head: bool, prec: Precision, lora_r: int, lora_alpha: int, lora_dropout: float, n: int = N_BUCKETS
) -> tuple[Any, Any]:
    """Return (peft model, tokenizer). A and B differ only in `resume_head`: the head starts from the base's
    published head.safetensors (A) or is freshly initialised (B). The base's own weights are loaded either way."""
    from peft import LoraConfig, get_peft_model

    rev = MODEL_REVISION if base == MODEL_REPO else None
    tok = AutoTokenizer.from_pretrained(base, revision=rev)
    tok.pad_token = tok.pad_token or tok.eos_token
    model = AutoModelForSequenceClassification.from_pretrained(base, num_labels=n, dtype=prec.load_dtype, revision=rev)
    model.config.pad_token_id = tok.pad_token_id
    # The head stays fp32 for stable updates; autocast handles the dtype boundary.
    head = NormedLinear(model.config.hidden_size, n, torch.float32)
    if resume_head:
        _resume_head(base, head)
    model.score = head
    for p in model.parameters():
        p.requires_grad_(False)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    # No task_type: peft would then wrap `score` in a copy; explicit targets keep the head a plain NormedLinear.
    cfg = LoraConfig(r=lora_r, lora_alpha=lora_alpha, lora_dropout=lora_dropout, target_modules=list(LORA_TARGETS))
    peft_model = get_peft_model(model, cfg)
    for p in head.parameters():
        p.requires_grad_(True)
    return peft_model.to(prec.device), tok


def merge_and_save(peft_model: Any, tokenizer: Any, dest: Path, save_dtype: torch.dtype, n: int = N_BUCKETS) -> None:
    merged = peft_model.merge_and_unload()
    merged.gradient_checkpointing_disable()
    dest.mkdir(parents=True, exist_ok=True)
    save_layout(merged.to(save_dtype), tokenizer, n, dest)


@torch.inference_mode()
def predict(model: Any, examples: Sequence[Example], pad_id: int, prec: Precision, batch: int) -> torch.Tensor:
    """Logits in the order of `examples`; batches are length-sorted to cut padding."""
    model.eval()
    order = sorted(range(len(examples)), key=lambda i: -len(examples[i].ids))
    out = torch.zeros(len(examples), model.config.num_labels)
    for s in range(0, len(order), batch):
        ix = order[s : s + batch]
        ids, mask, _ = collate([examples[i] for i in ix], pad_id, prec.device)
        with _autocast(prec):
            logits = model(input_ids=ids, attention_mask=mask).logits
        out[ix] = logits.float().cpu()
    return out


def _autocast(prec: Precision) -> Any:
    return torch.autocast(prec.device, dtype=prec.autocast) if prec.autocast else nullcontext()


# ---------------------------------------------------------------- training


def train(args: argparse.Namespace) -> dict[str, Any]:
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    prec = pick_precision(args.device)
    rng = random.Random(args.seed)

    model, tok = build_model(
        args.base, args.resume_head, prec, args.lora_r, args.lora_alpha or 2 * args.lora_r, args.lora_dropout
    )
    pad_id = int(tok.pad_token_id)
    train_ex = encode(read_rows(args.data, "train", args.exclude_generators), tok, args.max_length)
    val_all = encode(read_rows(args.data, "val"), tok, args.max_length)
    val_ex = rng.sample(val_all, min(args.eval_rows, len(val_all)))
    if not train_ex:
        raise ValueError(f"no train rows in {args.data}")
    counts = [sum(e.bucket == b for e in train_ex) for b in range(N_BUCKETS)]
    print(f"train rows {len(train_ex)}, bucket counts {counts}; val rows {len(val_all)} (eval on {len(val_ex)})")
    weights = (
        class_weights([e.bucket for e in train_ex], N_BUCKETS, args.max_class_weight).to(prec.device)
        if args.class_weights
        else None
    )

    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=args.lr, weight_decay=args.weight_decay)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / args.warmup) if args.warmup else 1.0)
    scaler = torch.amp.GradScaler("cuda", enabled=prec.scaler)

    steps_per_epoch = math.ceil(len(train_ex) / (args.batch * args.grad_accum))
    total = steps_per_epoch * args.epochs
    if args.max_steps:
        total = min(total, args.max_steps)
    history: list[dict[str, Any]] = []
    tokens = 0
    train_seconds = 0.0
    step = 0
    window_loss: list[float] = []
    if prec.device == "cuda":
        torch.cuda.reset_peak_memory_stats()

    def run_eval() -> None:
        m = metrics_from_logits(
            predict(model, val_ex, pad_id, prec, args.batch), torch.tensor([e.bucket for e in val_ex])
        )
        history.append({"step": step, "train_loss": sum(window_loss) / max(1, len(window_loss)), **m})
        window_loss.clear()
        print(f"step {step}/{total} val {json.dumps(m)}", flush=True)

    model.train()
    for _ in range(args.epochs):
        micro = length_grouped_batches([len(e.ids) for e in train_ex], args.batch, rng)
        for g in range(0, len(micro), args.grad_accum):
            if step >= total:
                break
            group = micro[g : g + args.grad_accum]
            n_rows = sum(len(b) for b in group)
            t0 = time.perf_counter()
            for b in group:
                ids, mask, labels = collate([train_ex[i] for i in b], pad_id, prec.device)
                with _autocast(prec):
                    logits = model(input_ids=ids, attention_mask=mask).logits
                loss = torch.nn.functional.cross_entropy(logits.float(), labels, weight=weights, reduction="sum")
                # Sum then divide by the group's row count so every row weighs the same however batches split.
                scaler.scale(loss / n_rows).backward()  # type: ignore[no-untyped-call]
                window_loss.append(float(loss.detach()) / len(b))
                tokens += int(mask.sum())
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, args.max_grad_norm)
            scaler.step(opt)
            scaler.update()
            sched.step()
            opt.zero_grad(set_to_none=True)
            if prec.device == "cuda":
                torch.cuda.synchronize()
            train_seconds += time.perf_counter() - t0
            step += 1
            if step % args.log_every == 0:
                recent = window_loss[-args.log_every * args.grad_accum :]
                print(f"step {step}/{total} loss {sum(recent) / len(recent):.4f}", flush=True)
            if args.eval_every and step % args.eval_every == 0 and step < total:
                run_eval()
                model.train()
        if step >= total:
            break
    run_eval()

    peak_gb = torch.cuda.max_memory_allocated() / 2**30 if prec.device == "cuda" else None
    merge_and_save(model, tok, args.out, getattr(torch, args.save_dtype))
    result: dict[str, Any] = {
        "args": {k: str(v) for k, v in vars(args).items()},
        "bucket_counts_train": counts,
        "steps": step,
        "tokens": tokens,
        "train_seconds": train_seconds,
        "tokens_per_second": tokens / train_seconds if train_seconds else None,
        "peak_memory_gb": peak_gb,
        "precision": str(prec.autocast or prec.load_dtype),
        "history": history,
    }
    return result


def final_test(out: Path, args: argparse.Namespace, prec: Precision) -> dict[str, Any]:
    """Reload the saved directory exactly as the app does and score the test split, overall and per slice."""
    from ai_text_score.detector import EditLensDetector
    from ai_text_score.device import Backend

    det = EditLensDetector.load(out, Backend(prec.device, torch.float16 if prec.device == "cuda" else torch.float32))
    rows = read_rows(args.data, "test")
    if args.test_rows:
        rows = rows[: args.test_rows]
    if not rows:
        return {}
    ex = encode(rows, det._tok, args.max_length)
    logits = predict(_Wrapped(det), ex, int(det._tok.pad_token_id), prec, args.batch)
    labels = torch.tensor([e.bucket for e in ex])
    return {"overall": metrics_from_logits(logits, labels), "slices": sliced_metrics(logits, ex)}


class _Wrapped:
    """Lets `predict` drive a loaded detector: the detector's model with its NormedLinear head already attached."""

    def __init__(self, det: Any) -> None:
        self._m = det._model
        self.config = det._model.config

    def eval(self) -> None:
        self._m.eval()

    def __call__(self, **kw: Any) -> Any:
        return self._m(**kw)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True, help="labeled.parquet (LabeledRow columns)")
    ap.add_argument("--out", type=Path, required=True, help="model directory (save_layout format)")
    ap.add_argument("--metrics", type=Path, help="metrics JSON, default <out>/train_metrics.json")
    ap.add_argument("--base", default=DEFAULT_BASE, help="Qwen/Qwen3-{0.6B,1.7B,4B} or the EditLens merged repo/dir")
    ap.add_argument(
        "--resume-head", action="store_true", help="candidate A: init the head from the base's head.safetensors"
    )
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--max-steps", type=int, default=0, help="stop after this many optimizer steps (0 = whole epochs)")
    ap.add_argument("--batch", type=int, default=8, help="micro-batch rows per forward pass")
    ap.add_argument("--grad-accum", type=int, default=3, help="micro-batches per optimizer step; batch x accum = 24")
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--warmup", type=int, default=0, help="linear warmup steps, then constant")
    ap.add_argument("--weight-decay", type=float, default=0.0)
    ap.add_argument("--max-grad-norm", type=float, default=1.0)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--lora-alpha", type=int, default=0, help="default 2 x r")
    ap.add_argument("--lora-dropout", type=float, default=0.0)
    ap.add_argument("--max-length", type=int, default=MAX_LEN)
    ap.add_argument("--class-weights", action="store_true", help="inverse-frequency weights in the CE loss")
    ap.add_argument("--max-class-weight", type=float, default=MAX_CLASS_WEIGHT, help="cap on a --class-weights entry")
    ap.add_argument(
        "--exclude-generators",
        nargs="+",
        default=[],
        metavar="MODEL",
        help="generator ids left out of the train rows; val and test still contain them (held-out generators)",
    )
    ap.add_argument("--eval-every", type=int, default=100, help="optimizer steps between val evals (0 = final only)")
    ap.add_argument("--eval-rows", type=int, default=512, help="val rows used for the periodic evals")
    ap.add_argument("--test-rows", type=int, default=0, help="cap on test rows (0 = all)")
    ap.add_argument("--log-every", type=int, default=10)
    ap.add_argument("--save-dtype", choices=["float16", "float32", "bfloat16"], default="float16")
    ap.add_argument("--device", help="cuda or cpu; default cuda when available")
    ap.add_argument("--seed", type=int, default=0)
    return ap.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    args.out = args.out.expanduser()
    args.data = args.data.expanduser()
    result = train(args)
    result["test"] = final_test(args.out, args, pick_precision(args.device))
    path = (args.metrics or args.out / "train_metrics.json").expanduser()
    path.write_text(json.dumps(result, indent=1))
    print(f"saved {args.out}; metrics {path}")
    print(json.dumps({k: result[k] for k in ("steps", "tokens_per_second", "peak_memory_gb", "precision")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
