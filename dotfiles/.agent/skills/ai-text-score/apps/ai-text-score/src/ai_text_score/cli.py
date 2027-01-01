"""ai-text-score: score a draft per chunk, explain high chunks, attach rule hints."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

from . import extract, rules
from .explain import explain
from .report import render_text, to_json
from .sloptotal import SloptotalError, sloptotal_score
from .types import Band, Chunk, ChunkReport, ModelAccessError, RuleHit, Scorer, SourceKind

USAGE = """examples:
  ai-text-score draft.md
  ai-text-score report.docx --json report.score.json
  ai-text-score draft.md --per-paragraph
  cat paper.tex | ai-text-score - --format tex
  ai-text-score draft.md --sloptotal http://localhost:8000

Scores are 0-100 (higher = more AI-like). Bands: <35 low, 35-50 mid, >=50 high.
High chunks list the sentences that push the score up and any rule-based hints."""


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="ai-text-score", epilog=USAGE, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "path", help="draft (.md/.tex/.txt, or .docx/.pdf/.pptx/.xlsx/.html/.epub via markitdown), - for stdin"
    )
    ap.add_argument("--format", choices=["md", "tex", "txt"], help="override the format guessed from the extension")
    ap.add_argument("--per-paragraph", action="store_true", help="score each paragraph instead of ~650-token chunks")
    ap.add_argument("--no-explain", action="store_true", help="skip per-sentence attribution of high chunks")
    ap.add_argument("--no-rules", action="store_true", help="skip natural-japanese / stop-slop rule hints")
    ap.add_argument("--sloptotal", metavar="URL", help="also score with a running sloptotal server")
    ap.add_argument("--json", metavar="OUT", type=Path, help="write the full report as JSON")
    return ap


def _rule_hits(chunks: list[Chunk]) -> dict[int, list[RuleHit]]:
    """Rule hints are optional extras: a missing or failing tool is reported and the scores still come out."""
    hits: dict[int, list[RuleHit]] = {}
    tools: list[tuple[str, str, Callable[[list[Chunk]], dict[int, list[RuleHit]]]]] = [
        ("ja", rules.LINT_RELATIVE, rules.japanese_hits),
        ("en", rules.PHRASES_RELATIVE, rules.english_hits),
    ]
    # Route each paragraph by its own language: a chunk labelled "ja" can still hold English paragraphs.
    paragraphs = [
        Chunk(c.index, c.line, extract.lang_of(p), p) for c in chunks for p in c.text.split("\n") if p.strip()
    ]
    for lang, relative, run in tools:
        selected = [p for p in paragraphs if p.lang == lang]
        if not selected:
            continue
        if rules.find_skill_file(relative) is None:
            print(f"note: {relative.split('/')[0]} skill not found; {lang} rule hints skipped", file=sys.stderr)
            continue
        try:
            hits.update(run(selected))
        except rules.RuleToolError as e:
            print(f"warning: {lang} rule hints skipped: {e}", file=sys.stderr)
    return hits


def _load_default() -> Scorer:
    from .detector import EditLensDetector  # torch is slow to import; keep --help fast

    return EditLensDetector.load()


def main(argv: Sequence[str] | None = None, load_scorer: Callable[[], Scorer] = _load_default) -> int:
    a = _parser().parse_args(argv)
    try:
        if a.path == "-":
            try:
                stdin_text = sys.stdin.read()
            except UnicodeDecodeError as e:
                raise extract.DocumentError(f"stdin is not UTF-8 text ({e.reason} at byte {e.start})") from e
            doc = extract.load_document(None, cast(SourceKind | None, a.format), stdin_text=stdin_text)
        else:
            doc = extract.load_document(Path(a.path), cast(SourceKind | None, a.format))
    except extract.DocumentError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    try:
        scorer = load_scorer()
    except ModelAccessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    chunks = extract.make_chunks(extract.paragraphs(doc), scorer.count_tokens, a.per_paragraph)
    if not chunks:
        print(f"error: no paragraph has the {extract.MIN_PROSE_TOKENS} tokens needed to score", file=sys.stderr)
        return 1

    hits = {} if a.no_rules else _rule_hits(chunks)

    reports: list[ChunkReport] = []
    for c in chunks:
        r = ChunkReport(chunk=c, model=scorer.score(c.text), rule_hits=hits.get(c.index, []))
        if not a.no_explain and r.band is Band.HIGH and not r.model.truncated:
            r.suspects = explain(scorer, c.text, r.model)
        if a.sloptotal:
            try:
                r.sloptotal = sloptotal_score(a.sloptotal, c.text)
            except SloptotalError as e:
                print(f"warning: sloptotal failed on chunk {c.index}: {e}", file=sys.stderr)
        reports.append(r)

    print(render_text(reports, doc, with_slop=bool(a.sloptotal)))
    if a.json:
        a.json.write_text(to_json(reports, doc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
