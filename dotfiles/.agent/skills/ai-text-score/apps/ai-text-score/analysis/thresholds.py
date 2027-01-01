"""False-positive / detection rate per candidate threshold, and the recommended MID / HIGH."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import CORPUS_FILE, DEFAULT_MODEL, ChunkRecord, load_corpus, load_detector, score_corpus, write_outputs

from ai_text_score.device import select_backend
from ai_text_score.extract import TARGET_TOKENS

THRESHOLDS = list(range(0, 101, 5))
MID_MAX_FPR = 0.25
HIGH_MAX_FPR = 0.10


def _rate(scores: list[float], threshold: int) -> float | None:
    return sum(s >= threshold for s in scores) / len(scores) if scores else None


def threshold_table(records: list[ChunkRecord]) -> list[dict[str, Any]]:
    """One row per (lang group, threshold); 'all' pools languages. Rates are None without chunks of that label."""
    rows: list[dict[str, Any]] = []
    for group in ["all", *sorted({r["lang"] for r in records})]:
        sub = [r for r in records if group == "all" or r["lang"] == group]
        human = [r["score"] for r in sub if r["label"] == "human"]
        ai = [r["score"] for r in sub if r["label"] == "ai"]
        for t in THRESHOLDS:
            rows.append(
                {
                    "lang": group,
                    "threshold": t,
                    "human_n": len(human),
                    "fpr": _rate(human, t),
                    "ai_n": len(ai),
                    "detection": _rate(ai, t),
                }
            )
    return rows


def recommend(rows: list[dict[str, Any]], max_fpr: float, lang: str = "all") -> int | None:
    """Lowest threshold whose human false-positive rate is at most max_fpr."""
    for r in rows:
        if r["lang"] == lang and r["fpr"] is not None and r["fpr"] <= max_fpr:
            return int(r["threshold"])
    return None


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{100 * v:.0f}%"


def render(rows: list[dict[str, Any]], mid: int | None, high: int | None) -> str:
    out = [
        "# Threshold analysis",
        "",
        f"Recommended MID (lowest threshold with human FPR <= {MID_MAX_FPR:.0%}): {mid}",
        f"Recommended HIGH (lowest threshold with human FPR <= {HIGH_MAX_FPR:.0%}): {high}",
    ]
    for group in dict.fromkeys(r["lang"] for r in rows):
        sub = [r for r in rows if r["lang"] == group]
        out += [
            "",
            f"## {group} (human n={sub[0]['human_n']}, ai n={sub[0]['ai_n']})",
            "",
            "| threshold | human FPR | ai detection |",
            "|---|---|---|",
        ]
        out += [f"| {r['threshold']} | {_pct(r['fpr'])} | {_pct(r['detection'])} |" for r in sub]
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=CORPUS_FILE)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="Hub repo id or local model directory")
    ap.add_argument("--target-tokens", type=int, default=TARGET_TOKENS)
    a = ap.parse_args()
    b = select_backend()
    detector = load_detector(b.device, b.dtype, a.model)
    records = score_corpus(detector, load_corpus(a.corpus), a.target_tokens, a.model)
    rows = threshold_table(records)
    mid, high = recommend(rows, MID_MAX_FPR), recommend(rows, HIGH_MAX_FPR)
    write_outputs("thresholds", {"mid": mid, "high": high, "rows": rows, "records": records}, render(rows, mid, high))
    print(render(rows, mid, high))


if __name__ == "__main__":
    main()
