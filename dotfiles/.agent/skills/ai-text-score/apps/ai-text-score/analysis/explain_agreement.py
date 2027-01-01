"""On high chunks: explain cost, and how well prefix_delta and occlusion_delta agree."""

from __future__ import annotations

import argparse
import time
from math import sqrt
from pathlib import Path
from statistics import mean
from typing import Any

from common import CORPUS_FILE, DEFAULT_MODEL, doc_chunks, load_corpus, load_detector, score_corpus, write_outputs

from ai_text_score.device import select_backend
from ai_text_score.explain import sentence_spans
from ai_text_score.types import HIGH_THRESHOLD


def pearson(x: list[float], y: list[float]) -> float | None:
    if len(x) < 3:
        return None
    mx, my = mean(x), mean(y)
    sx = sqrt(sum((a - mx) ** 2 for a in x))
    sy = sqrt(sum((b - my) ** 2 for b in y))
    if sx == 0 or sy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True)) / (sx * sy)


def top_k(deltas: list[float], k: int) -> set[int]:
    """Indices of the k largest positive deltas (same rule as explain.py)."""
    return set(sorted((i for i, d in enumerate(deltas) if d > 0), key=lambda i: -deltas[i])[:k])


def overlap(a: list[float], b: list[float], k: int) -> float:
    """Shared top-k sentences as a share of k."""
    return len(top_k(a, k) & top_k(b, k)) / k


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=CORPUS_FILE)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="Hub repo id or local model directory")
    ap.add_argument("--max-chunks", type=int, default=6)
    a = ap.parse_args()
    b = select_backend()
    det = load_detector(b.device, b.dtype, a.model)
    corpus = load_corpus(a.corpus)
    records = score_corpus(det, corpus, 650, a.model)
    high = sorted(
        (r for r in records if r["score"] >= HIGH_THRESHOLD and not r["truncated"]), key=lambda r: -r["score"]
    )
    by_name = {e.name: e for e in corpus}
    rows: list[dict[str, Any]] = []
    for hc in high[: a.max_chunks]:
        text = next(c.text for c in doc_chunks(det, by_name[hc["name"]].path, 650) if c.index == hc["chunk"])
        sents = sentence_spans(text)
        t0 = time.perf_counter()
        empty, *prefix = det.prefix_scores(text, [0, *(s.end for s in sents)])
        t1 = time.perf_counter()
        occ, prev = [], 0
        for s in sents:
            occ.append(hc["score"] - det.score(text[:prev] + text[s.end :]).score)
            prev = s.end
        t2 = time.perf_counter()
        pd = [p - q for p, q in zip(prefix, [empty, *prefix], strict=False)]
        rows.append(
            {
                "doc": hc["name"],
                "chunk": hc["chunk"],
                "line": hc["line"],
                "score": hc["score"],
                "sentences": len(sents),
                "sec_prefix": t1 - t0,
                "sec_occlusion": t2 - t1,
                "pearson": pearson(pd, occ),
                **{f"overlap_k{k}": overlap(pd, occ, k) for k in (1, 2, 3)},
            }
        )
    corr = [r["pearson"] for r in rows if r["pearson"] is not None]
    summary = {
        "chunks": len(rows),
        "mean_pearson": mean(corr) if corr else None,
        **{f"mean_overlap_k{k}": mean(r[f"overlap_k{k}"] for r in rows) if rows else None for k in (1, 2, 3)},
    }
    md = [
        "# Explain agreement (high chunks)",
        "",
        "| doc | chunk | line | score | sents | s prefix | s occlusion | pearson | k1 | k2 | k3 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        pr = "-" if r["pearson"] is None else format(r["pearson"], ".2f")
        cells = [r["doc"], r["chunk"], r["line"], f"{r['score']:.1f}", r["sentences"]]
        cells += [f"{r['sec_prefix']:.1f}", f"{r['sec_occlusion']:.1f}", pr]
        cells += [f"{r[f'overlap_k{k}']:.2f}" for k in (1, 2, 3)]
        md.append("| " + " | ".join(str(c) for c in cells) + " |")
    md += ["", f"Summary: {summary}"]
    write_outputs("explain_agreement", {"summary": summary, "rows": rows}, "\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
