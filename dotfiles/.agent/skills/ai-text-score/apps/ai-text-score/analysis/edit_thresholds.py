"""Derive per-language EditLens thresholds for Qwen3-Embedding from synthetic mirrors and edits.

Train split only (val/test never shape the buckets). tau_low: q0.9 of the light-edit categories (grammar/typo), so
those fall into bucket 0. tau_high: q0.95 of all edits by default (--tau-high-q), so edits spread over the buckets.
The older mirror-vs-heavy separation cut and its balanced accuracy are reported for reference only. Needs at least
100 train edits per language unless --allow-small. Prints the resulting edit bucket histogram per language.
Writes ~/.cache/ai-text-score/train/analysis/thresholds.json (+ .md); training/label.py reads the JSON.

  uv run --group train python analysis/edit_thresholds.py [--heavy-categories paraphrase,simplify]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "training"))
import label
from prompts import PROMPTS
from schema import DATA_DIR, GeneratedRow, HumanRow

OUT_DIR = DATA_DIR / "analysis"
QUANTILES = (0.05, 0.25, 0.5, 0.75, 0.95)
MIN_EDITS = 100


def best_split(low: Sequence[float], high: Sequence[float]) -> tuple[float, float]:
    """Threshold t maximising balanced accuracy of `d >= t` -> high class. Returns (t, accuracy)."""
    lo, hi = np.asarray(low), np.asarray(high)
    cands = np.unique(np.concatenate([lo, hi]))
    best_t, best_acc = float(cands[0]), -1.0
    for t in cands:
        acc = ((lo < t).mean() + (hi >= t).mean()) / 2
        if acc > best_acc:
            best_t, best_acc = float(t), float(acc)
    ordered = np.sort(cands)
    i = int(np.searchsorted(ordered, best_t))
    if i > 0:  # midpoint to the next value below, so the cut is not glued to one sample
        best_t = float((ordered[i - 1] + best_t) / 2)
    return best_t, best_acc


def derive(
    all_edits: Sequence[float],
    light: Sequence[float],
    mirror: Sequence[float] = (),
    heavy: Sequence[float] = (),
    light_q: float = 0.9,
    tau_high_q: float = 0.95,
) -> dict[str, Any]:
    """tau_low = q(light edits, light_q); tau_high = q(all edits, tau_high_q).

    The old rule (best mirror-vs-heavy cut) sat in the gap between edits and mirrors, which left almost every edit
    in bucket 0. It is still reported as `mirror_sep_*`, for reference only."""
    tau_low = float(np.quantile(light, light_q))
    tau_high = float(np.quantile(all_edits, tau_high_q))
    if tau_low >= tau_high:
        raise ValueError(f"tau_low {tau_low:.4f} >= tau_high {tau_high:.4f}: light edits are not lighter; inspect data")
    ref_t, ref_acc = best_split(heavy, mirror) if len(heavy) and len(mirror) else (None, None)
    return {"tau_low": tau_low, "tau_high": tau_high, "mirror_sep_threshold": ref_t, "mirror_sep_acc": ref_acc}


def _q(xs: Sequence[float]) -> list[float]:
    return [round(float(v), 4) for v in np.quantile(xs, QUANTILES)] if len(xs) else []


def analyse(
    humans: Sequence[HumanRow],
    generated: Sequence[GeneratedRow],
    embed: label.Embedder,
    heavy: set[str],
    light: set[str],
    tau_high_q: float = 0.95,
    min_edits: int = MIN_EDITS,
) -> dict[str, dict[str, object]]:
    """Thresholds per language from TRAIN-split rows only, so val/test never shape the buckets they are scored on."""
    humans, generated = label.canonicalise(humans, generated)
    generated = [g for g in generated if g.split == "train"]
    ds = label.distances(humans, generated, embed)
    groups: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for g, d in zip(generated, ds, strict=True):
        if g.kind == "mirror":
            groups[g.lang]["mirror"].append(d)
            continue
        groups[g.lang]["edit"].append(d)
        if g.prompt_id in heavy:
            groups[g.lang]["heavy"].append(d)
        elif g.prompt_id in light:
            groups[g.lang]["light"].append(d)
    out: dict[str, dict[str, object]] = {}
    for lang, gr in sorted(groups.items()):
        if not gr["light"]:
            raise ValueError(f"{lang}: no light-edit rows; generate more before deriving thresholds")
        if len(gr["edit"]) < min_edits:
            raise ValueError(
                f"{lang}: {len(gr['edit'])} train edits (< {min_edits}); thresholds would be noise. "
                "Generate more, or pass --allow-small for a smoke run"
            )
        t = derive(gr["edit"], gr["light"], gr["mirror"], gr["heavy"], tau_high_q=tau_high_q)
        lo, hi = t["tau_low"], t["tau_high"]
        hist = [0] * label.N_BUCKETS
        for d in gr["edit"]:
            hist[label.bucket_of(d, lo, hi)] += 1
        out[lang] = {
            **t,
            "tau_high_q": tau_high_q,
            "edit_buckets": hist,
            "n": {k: len(v) for k, v in gr.items()},
            "quantiles": {k: _q(v) for k, v in gr.items()},
        }
    return out


def _fmt(v: object, spec: str = ".4f") -> str:
    return "-" if v is None else format(v, spec)


def to_markdown(res: dict[str, dict[str, object]]) -> str:
    lines = [
        f"Train split only. Distance quantiles at {', '.join(f'q{int(q * 100)}' for q in QUANTILES)}.",
        "",
        "| lang | n (edit/mirror/heavy/light) | edit | mirror | tau_low | tau_high | edit buckets 0-3 "
        "| mirror-vs-heavy cut (ref.) | acc |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for lang, r in res.items():
        n, q = r["n"], r["quantiles"]
        assert isinstance(n, dict) and isinstance(q, dict)
        lines.append(
            f"| {lang} | {n.get('edit', 0)}/{n.get('mirror', 0)}/{n.get('heavy', 0)}/{n.get('light', 0)} "
            f"| {q.get('edit')} | {q.get('mirror')} | {r['tau_low']:.4f} | {r['tau_high']:.4f} "
            f"| {r['edit_buckets']} | {_fmt(r['mirror_sep_threshold'])} | {_fmt(r['mirror_sep_acc'], '.3f')} |"
        )
    return "\n".join(lines) + "\n"


def prompt_ids(categories: str) -> set[str]:
    wanted = set(categories.split(","))
    unknown = wanted - {p.category for p in PROMPTS}
    if unknown:
        raise SystemExit(f"unknown prompt categories: {sorted(unknown)}")
    return {p.prompt_id for p in PROMPTS if p.category in wanted}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--human", type=Path, default=DATA_DIR / "human.parquet")
    p.add_argument("--generated", type=Path, default=DATA_DIR / "generated.parquet")
    p.add_argument(
        "--heavy-categories",
        default="paraphrase,clarity_restructure,simplify",
        help="comma-separated prompt categories (training/prompts.py) that edit the most",
    )
    p.add_argument("--light-categories", default="grammar_fix", help="comma-separated categories that edit the least")
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--tau-high-q", type=float, default=0.95, help="quantile of all train edits used as tau_high")
    p.add_argument("--allow-small", action="store_true", help="skip the 100-edits-per-language minimum (smoke runs)")
    p.add_argument("--out-dir", type=Path, default=OUT_DIR)
    a = p.parse_args()
    humans = label.read_rows(a.human, HumanRow)
    generated = label.read_rows(a.generated, GeneratedRow)
    embed = label.CachedEmbedder(label.make_qwen_embedder(a.batch_size), label.embedding_cache(DATA_DIR))
    res = analyse(
        humans,
        generated,
        embed,
        prompt_ids(a.heavy_categories),
        prompt_ids(a.light_categories),
        a.tau_high_q,
        0 if a.allow_small else MIN_EDITS,
    )
    md = to_markdown(res)
    out_dir: Path = a.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    thresholds = {k: {"tau_low": v["tau_low"], "tau_high": v["tau_high"]} for k, v in res.items()}
    (out_dir / "thresholds.json").write_text(json.dumps(thresholds, indent=1))
    (out_dir / "edit_thresholds.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    (out_dir / "edit_thresholds.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
