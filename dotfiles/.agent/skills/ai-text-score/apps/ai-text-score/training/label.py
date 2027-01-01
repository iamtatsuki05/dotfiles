"""Stage 3: embed AI texts and their human sources, turn cosine distance into EditLens ordinal buckets.

Run locally:  uv run --group train python training/label.py --thresholds <analysis/thresholds.json>
Run on Colab: upload this file and schema.py next to each other, `pip install transformers torch pyarrow`, then
              `python label.py --human human.parquet --generated generated.parquet --thresholds t.json --data-dir .`
Precision: bf16 on CUDA with native bf16 (compute capability >= 8), fp32 on other CUDA GPUs (T4), fp16 only on MPS,
fp32 on CPU. Every embedding and distance must be finite, or the run stops.
Bucketing follows EditLens Appendix C: s = clip((d - tau_low) / (tau_high - tau_low), 0, 1),
bucket = min(N-1, floor(s*N)).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, fields, replace
from pathlib import Path
from typing import Any, TypeVar

import numpy as np
import numpy.typing as npt
from schema import DATA_DIR, GeneratedRow, HumanRow, LabeledRow, canonical_text

EMBED_MODEL = "Qwen/Qwen3-Embedding-0.6B"
N_BUCKETS = 4
MAX_LENGTH = 2048  # passages are cut to <= ~600 words, so this never truncates a passage

Vectors = npt.NDArray[np.float32]
_T = TypeVar("_T")
Embedder = Callable[[Sequence[str]], Vectors]
Thresholds = dict[str, tuple[float, float]]  # lang -> (tau_low, tau_high)


def bucket_of(d: float, tau_low: float, tau_high: float, n: int = N_BUCKETS) -> int:
    if tau_high <= tau_low:
        raise ValueError(f"tau_high ({tau_high}) must exceed tau_low ({tau_low})")
    s = min(1.0, max(0.0, (d - tau_low) / (tau_high - tau_low)))
    return min(n - 1, math.floor(s * n))


def load_thresholds(path: Path) -> Thresholds:
    raw = json.loads(path.read_text())
    return {lang: (float(v["tau_low"]), float(v["tau_high"])) for lang, v in raw.items()}


# --- embedding -------------------------------------------------------------------------------------------------


def _default_device() -> tuple[str, Any]:
    import torch

    if torch.cuda.is_available():
        # is_bf16_supported() is True on a T4 through slow emulation; native bf16 starts at compute capability 8.
        return "cuda", torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float32
    if torch.backends.mps.is_available():
        return "mps", torch.float16
    return "cpu", torch.float32


def embedding_cache(data_dir: Path) -> Path:
    """Per-dtype cache file: vectors from different precisions must not mix."""
    return data_dir / "embeddings" / f"qwen3-0.6b-{str(_default_device()[1]).removeprefix('torch.')}.npz"


def make_qwen_embedder(batch_size: int = 16) -> Embedder:
    """Qwen3-Embedding per its model card: left padding, last-token pooling, L2 normalisation."""
    import torch
    from transformers import AutoModel, AutoTokenizer

    device, dtype = _default_device()
    tok = AutoTokenizer.from_pretrained(EMBED_MODEL, padding_side="left")
    model = AutoModel.from_pretrained(EMBED_MODEL, dtype=dtype).to(device).eval()

    def embed(texts: Sequence[str]) -> Vectors:
        out: list[Vectors] = []
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # similar lengths pad less
        with torch.inference_mode():
            for s in range(0, len(order), batch_size):
                idx = order[s : s + batch_size]
                enc = tok(
                    [texts[i] for i in idx], padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt"
                )
                enc = {k: v.to(device) for k, v in enc.items()}
                last = model(**enc).last_hidden_state[:, -1]  # left padding puts the final real token last
                vec = torch.nn.functional.normalize(last.float(), p=2, dim=1)
                out.append(vec.cpu().numpy())
        sorted_vecs = np.concatenate(out) if out else np.zeros((0, 0), dtype=np.float32)
        result = np.empty_like(sorted_vecs)
        result[order] = sorted_vecs
        return result

    return embed


def text_key(text: str) -> str:
    return hashlib.sha1(f"{EMBED_MODEL}\0{MAX_LENGTH}\0{text}".encode()).hexdigest()


class CachedEmbedder:
    """Wraps an embedder with an on-disk cache keyed by text hash (one .npz; rewritten after each flush)."""

    def __init__(self, embed: Embedder, cache_file: Path, flush_every: int = 2048) -> None:
        self._embed = embed
        self._file = cache_file
        self._flush_every = flush_every
        self._vecs: dict[str, Vectors] = {}
        if cache_file.exists():
            with np.load(cache_file) as z:
                self._vecs = dict(zip(z["keys"].tolist(), z["vecs"], strict=True))

    def _save(self) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._file.with_suffix(".tmp.npz")
        np.savez(tmp, keys=np.array(list(self._vecs)), vecs=np.stack(list(self._vecs.values())))
        tmp.replace(self._file)

    def __call__(self, texts: Sequence[str]) -> Vectors:
        keys = [text_key(t) for t in texts]
        first: dict[str, int] = {}
        for i, k in enumerate(keys):
            if k not in self._vecs:
                first.setdefault(k, i)
        todo = list(first.values())
        t0 = time.time()
        for s in range(0, len(todo), self._flush_every):
            part = todo[s : s + self._flush_every]
            vecs = self._embed([texts[i] for i in part])
            if not np.isfinite(vecs).all():  # checked before caching, or one bad batch poisons every later run
                raise ValueError("non-finite embeddings (NaN/inf); check the dtype and the inputs before labeling")
            for i, v in zip(part, vecs, strict=True):
                self._vecs[keys[i]] = v
            self._save()
            print(
                f"embedded {s + len(part)}/{len(todo)} ({(s + len(part)) / (time.time() - t0):.1f}/s)", file=sys.stderr
            )
        return np.stack([self._vecs[k] for k in keys]) if keys else np.zeros((0, 0), dtype=np.float32)


# --- labeling --------------------------------------------------------------------------------------------------


def distances(humans: Sequence[HumanRow], generated: Sequence[GeneratedRow], embed: Embedder) -> list[float]:
    """1 - cosine similarity of each generated text to its human source (vectors are unit length)."""
    by_id = {h.id: h for h in humans}
    missing = {g.source_id for g in generated} - by_id.keys()
    if missing:
        raise KeyError(f"{len(missing)} generated rows reference unknown human ids, e.g. {sorted(missing)[:3]}")
    a = embed([g.text for g in generated])
    b = embed([by_id[g.source_id].text for g in generated])
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("non-finite embeddings (NaN/inf); check the dtype and the inputs before labeling")
    d = 1.0 - (a * b).sum(axis=1)
    if not np.isfinite(d).all():
        raise ValueError("non-finite distances")
    return [float(x) for x in d]


def canonicalise(
    humans: Sequence[HumanRow], generated: Sequence[GeneratedRow]
) -> tuple[list[HumanRow], list[GeneratedRow]]:
    """Old outputs may carry formatting the current generate.py strips, so every row is canonicalised first."""
    return (
        [replace(h, text=canonical_text(h.text)) for h in humans],
        [replace(g, text=canonical_text(g.text)) for g in generated],
    )


def label_rows(
    humans: Sequence[HumanRow], generated: Sequence[GeneratedRow], embed: Embedder, thresholds: Thresholds
) -> list[LabeledRow]:
    humans, generated = canonicalise(humans, generated)
    rows = [LabeledRow(h.id, h.text, h.lang, h.domain, "human", "", "human", 0.0, 0, h.split) for h in humans]
    for g, d in zip(generated, distances(humans, generated, embed), strict=True):
        if g.lang not in thresholds:
            raise KeyError(f"no thresholds for lang {g.lang!r}")
        lo, hi = thresholds[g.lang]
        b = N_BUCKETS - 1 if g.kind == "mirror" else bucket_of(d, lo, hi)
        rows.append(LabeledRow(g.id, g.text, g.lang, g.domain, g.generator, g.prompt_id, g.kind, d, b, g.split))
    return rows


def bucket_stats(rows: Sequence[LabeledRow]) -> dict[str, dict[str, dict[str, list[int]]]]:
    """lang -> generator -> kind -> histogram over buckets."""
    out: dict[str, dict[str, dict[str, list[int]]]] = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        hist = out[r.lang][r.generator].setdefault(r.kind, [0] * N_BUCKETS)
        hist[r.bucket] += 1
    return {k: {g: dict(v) for g, v in gv.items()} for k, gv in out.items()}


# --- IO --------------------------------------------------------------------------------------------------------


def read_rows(path: Path, cls: type[_T]) -> list[_T]:
    import pyarrow.parquet as pq

    names = [f.name for f in fields(cls)]  # type: ignore[arg-type]
    return [cls(**r) for r in pq.read_table(path, columns=names).to_pylist()]


def write_rows(path: Path, rows: Sequence[LabeledRow]) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist([asdict(r) for r in rows]), path)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-dir", type=Path, default=DATA_DIR)
    p.add_argument("--human", type=Path, help="default: <data-dir>/human.parquet")
    p.add_argument("--generated", type=Path, help="default: <data-dir>/generated.parquet")
    p.add_argument("--thresholds", type=Path, required=True, help='JSON {"en": {"tau_low": .., "tau_high": ..}, ..}')
    p.add_argument("--out", type=Path, help="default: <data-dir>/labeled.parquet")
    p.add_argument("--batch-size", type=int, default=16)
    a = p.parse_args()
    d: Path = a.data_dir
    humans = read_rows(a.human or d / "human.parquet", HumanRow)
    generated = read_rows(a.generated or d / "generated.parquet", GeneratedRow)
    embed = CachedEmbedder(make_qwen_embedder(a.batch_size), embedding_cache(d))
    rows = label_rows(humans, generated, embed, load_thresholds(a.thresholds))
    out: Path = a.out or d / "labeled.parquet"
    write_rows(out, rows)
    stats = bucket_stats(rows)
    out.with_name(out.stem + ".stats.json").write_text(json.dumps(stats, indent=1, ensure_ascii=False))
    print(f"wrote {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
