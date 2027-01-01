"""Score the same documents at several TARGET_TOKENS and compare against the 650 baseline."""

from __future__ import annotations

import argparse
from pathlib import Path
from statistics import mean
from typing import Any

from common import CORPUS_FILE, DEFAULT_MODEL, ChunkRecord, load_corpus, load_detector, score_corpus, write_outputs

from ai_text_score.device import select_backend
from ai_text_score.types import Band

SIZES = [300, 450, 650, 900]
BASELINE = 650


def band_changes(records: list[ChunkRecord], baseline: list[ChunkRecord]) -> int:
    """Chunks whose band differs from the baseline chunk covering their start line (same document)."""
    changed = 0
    for r in records:
        covering = [b for b in baseline if b["name"] == r["name"] and b["line"] <= r["line"]]
        if covering and Band.of(r["score"]) != Band.of(covering[-1]["score"]):
            changed += 1
    return changed


def summarize(by_size: dict[int, list[ChunkRecord]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for size, recs in by_size.items():
        for name in dict.fromkeys(r["name"] for r in recs):
            doc = [r for r in recs if r["name"] == name]
            base = [r for r in by_size[BASELINE] if r["name"] == name]
            tokens = sum(r["tokens"] for r in doc)
            rows.append(
                {
                    "doc": name,
                    "target": size,
                    "chunks": len(doc),
                    "mean_score": mean(r["score"] for r in doc),
                    "max_score": max(r["score"] for r in doc),
                    "band_changed_vs_650": band_changes(doc, base),
                    "truncated": sum(r["truncated"] for r in doc),
                    "sec_per_1k_tokens": 1000 * sum(r["seconds"] for r in doc) / tokens,
                }
            )
    return rows


def render(rows: list[dict[str, Any]]) -> str:
    out = ["# Chunk size analysis", ""]
    out += [
        "| doc | target | chunks | mean | max | band changes vs 650 | truncated | s/1k tok |",
        "|---|---|---|---|---|---|---|---|",
    ]
    out += [
        f"| {r['doc']} | {r['target']} | {r['chunks']} | {r['mean_score']:.1f} | {r['max_score']:.1f} | "
        f"{r['band_changed_vs_650']} | {r['truncated']} | {r['sec_per_1k_tokens']:.2f} |"
        for r in rows
    ]
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=CORPUS_FILE)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="Hub repo id or local model directory")
    ap.add_argument("--names", nargs="+", required=True, help="corpus document names to use")
    a = ap.parse_args()
    corpus = [e for e in load_corpus(a.corpus) if e.name in a.names]
    if len(corpus) != len(a.names):
        raise SystemExit(f"unknown names in {a.names}")
    b = select_backend()
    detector = load_detector(b.device, b.dtype, a.model)
    # use_cache=False: timings must come from fresh forward passes.
    by_size = {s: score_corpus(detector, corpus, s, a.model, use_cache=False) for s in SIZES}
    rows = summarize(by_size)
    write_outputs("chunk_size", rows, render(rows))
    print(render(rows))


if __name__ == "__main__":
    main()
