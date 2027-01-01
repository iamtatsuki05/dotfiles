"""Latency and score drift per backend against the cpu float32 reference."""

from __future__ import annotations

import argparse
import gc
import time
from pathlib import Path
from statistics import mean
from typing import Any

import torch
from common import CORPUS_FILE, DEFAULT_MODEL, doc_chunks, load_corpus, load_detector, write_outputs

from ai_text_score.extract import TARGET_TOKENS
from ai_text_score.types import Band


def available() -> list[tuple[str, torch.dtype]]:
    combos: list[tuple[str, torch.dtype]] = [("cpu", torch.float32)]
    if torch.backends.mps.is_available():
        combos += [("mps", torch.float16), ("mps", torch.float32)]
    if torch.cuda.is_available():
        combos += [("cuda", torch.bfloat16), ("cuda", torch.float16)]
    return combos


def drift(ref: list[float], got: list[float]) -> dict[str, float]:
    diffs = [abs(a - b) for a, b in zip(ref, got, strict=True)]
    agree = sum(Band.of(a) == Band.of(b) for a, b in zip(ref, got, strict=True))
    return {"max_abs": max(diffs), "mean_abs": mean(diffs), "band_agreement": agree / len(ref)}


def render(rows: list[dict[str, Any]], n: int) -> str:
    out = [f"# Backend comparison ({n} chunks, reference cpu float32)", ""]
    out += ["| backend | sec/chunk | max abs diff | mean abs diff | band agreement |", "|---|---|---|---|---|"]
    out += [
        f"| {r['backend']} | {r['sec_per_chunk']:.2f} | {r['max_abs']:.2f} | {r['mean_abs']:.2f} "
        f"| {r['band_agreement']:.0%} |"
        for r in rows
    ]
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=CORPUS_FILE)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="Hub repo id or local model directory")
    ap.add_argument("-n", type=int, default=12, help="number of chunks")
    a = ap.parse_args()
    ref = load_detector("cpu", torch.float32, a.model)
    pool = [c.text for e in load_corpus(a.corpus) for c in doc_chunks(ref, e.path, TARGET_TOKENS)]
    step = max(1, len(pool) // a.n)
    texts = pool[::step][: a.n]  # evenly spread over all documents
    rows: list[dict[str, Any]] = []
    ref_scores: list[float] = []
    for device, dtype in available():
        det = ref if (device, dtype) == ("cpu", torch.float32) else load_detector(device, dtype, a.model)
        det.score(texts[0])  # warm-up, not timed (kernel compile / allocator)
        scores, t0 = [], time.perf_counter()
        for t in texts:
            scores.append(det.score(t).score)
        sec = (time.perf_counter() - t0) / len(texts)
        if not ref_scores:
            ref_scores = scores
        rows.append(
            {
                "backend": f"{device} {str(dtype).removeprefix('torch.')}",
                "sec_per_chunk": sec,
                **drift(ref_scores, scores),
                "scores": scores,
            }
        )
        if det is not ref:
            del det
            gc.collect()
            if device == "mps":
                torch.mps.empty_cache()
    write_outputs("backends", rows, render(rows, len(texts)))
    print(render(rows, len(texts)))


if __name__ == "__main__":
    main()
