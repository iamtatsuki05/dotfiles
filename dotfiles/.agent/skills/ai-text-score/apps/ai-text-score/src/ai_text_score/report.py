"""Render chunk reports for people (text) and tools (JSON)."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from .types import SLOPTOTAL_FLAG, Band, ChunkReport, Document

EXCERPT = 30
SENTENCE = 60


def _row(r: ChunkReport, with_slop: bool) -> str:
    slop = ""
    if with_slop:
        slop = (
            "        n/a"
            if r.sloptotal is None
            else f"  {r.sloptotal:>8.0f}{'!' if r.sloptotal > SLOPTOTAL_FLAG else ' '}"
        )
    note = " (truncated)" if r.model.truncated else ""
    return (
        f"{r.chunk.index:>2}  {r.chunk.line:>5}  {r.chunk.lang:>4}  {len(r.chunk.text):>5}  "
        f"{r.model.score:>5.0f}  {r.band.value:<4}{slop}  {r.chunk.text[:EXCERPT]!r}{note}"
    )


def _details(r: ChunkReport) -> list[str]:
    out = [f"\n[chunk {r.chunk.index}] line {r.chunk.line}  score {r.model.score:.0f} ({r.band.value})"]
    if r.suspects:
        out.append("  Sentences pushing the score up (occl = drop if removed, prefix = rise when it was read):")
        for s in r.suspects:
            text = s.sentence.text.strip()
            out.append(f"    occl {s.occlusion_delta:+5.1f}  prefix {s.prefix_delta:+5.1f}  {text[:SENTENCE]}")
    elif r.model.truncated:
        out.append("  A sentence exceeds the model limit; its tail was not scored and sentence analysis is skipped")
    for h in r.rule_hits:
        out.append(f"  [{h.source}] {h.category}: {h.excerpt[:SENTENCE]}")
        if h.detail:
            out.append(f"      {h.detail}")
        if h.hint:
            out.append(f"      → {h.hint}")
    return out


def render_text(reports: list[ChunkReport], doc: Document, with_slop: bool) -> str:
    lines: list[str] = []
    if doc.converted_from is not None:
        lines.append(f"converted {doc.converted_from} -> {doc.path} (line numbers refer to the converted file)\n")
    header = (
        f"{'#':>2}  {'line':>5}  lang  {'chars':>5}  score  band" + ("  sloptotal" if with_slop else "") + "  excerpt"
    )
    lines += [header, *(_row(r, with_slop) for r in reports)]
    worst = max(reports, key=lambda r: r.model.score)
    mean = sum(r.model.score for r in reports) / len(reports)
    count = {b: sum(r.band is b for r in reports) for b in Band}
    lines.append(
        f"\nchunks={len(reports)}  mean={mean:.0f}  max={worst.model.score:.0f} "
        f"(chunk {worst.chunk.index}, line {worst.chunk.line})  high={count[Band.HIGH]}  mid={count[Band.MID]}"
    )
    for r in reports:
        if r.band is not Band.LOW and (r.suspects or r.rule_hits or r.model.truncated):
            lines += _details(r)
    low_hits = sum(len(r.rule_hits) for r in reports if r.band is Band.LOW)
    if low_hits:
        lines.append(f"\n({low_hits} rule hits in low chunks are in the --json output)")
    return "\n".join(lines)


def to_json(reports: list[ChunkReport], doc: Document) -> str:
    def one(r: ChunkReport) -> dict[str, Any]:
        return {**asdict(r), "band": r.band.value}

    payload = {
        "source": str(doc.converted_from or doc.path) if (doc.converted_from or doc.path) else None,
        "converted_markdown": str(doc.path) if doc.converted_from else None,
        "chunks": [one(r) for r in reports],
    }
    return json.dumps(payload, ensure_ascii=False, indent=1)
