"""Which sentences push a chunk's score up: prefix deltas (one pass) and leave-one-out occlusion."""

from __future__ import annotations

import re

from ai_text_score.types import ModelScore, Scorer, Sentence, SentenceSignal

# Full-width terminators end a sentence anywhere; ASCII ones only before whitespace, so 3.5 and URLs survive.
_END = re.compile(r"[。．！？]+|[.!?।؟]+[\"')\]]*(?=\s|$)")
_ABBREV = {"dr", "mr", "mrs", "ms", "prof", "fig", "eq", "al", "cf", "vs"}
_INITIALS = re.compile(r"(?:[a-z]\.)*[a-z]")  # e.g. "e", "e.g", "u.s"


def _is_abbreviation(line: str, end: re.Match[str]) -> bool:
    if end.group() != ".":
        return False
    word = re.search(r"[\w.]+$", line[: end.start()])
    if word is None:
        return False
    w = word.group().lower()
    return w in _ABBREV or _INITIALS.fullmatch(w) is not None


def _split_line(line: str, base: int) -> list[Sentence]:
    # The model sees lowercased text, so no rule may require an uppercase letter after the period.
    cuts = [m.end() for m in _END.finditer(line) if not _is_abbreviation(line, m)]
    out: list[Sentence] = []
    start = 0
    for end in [*cuts, len(line)]:
        piece = line[start:end]
        if piece.strip():
            lead = len(piece) - len(piece.lstrip())
            out.append(Sentence(base + start + lead, base + end, piece.strip()))
        start = end
    return out


def sentence_spans(text: str) -> list[Sentence]:
    """Spans are character offsets into `text`; a newline (paragraph break) always ends a sentence."""
    out: list[Sentence] = []
    pos = 0
    for line in text.split("\n"):
        out += _split_line(line, pos)
        pos += len(line) + 1
    return out


def _top(deltas: list[float], k: int) -> set[int]:
    ranked = sorted((i for i, d in enumerate(deltas) if d > 0), key=lambda i: -deltas[i])
    return set(ranked[:k])


def explain(scorer: Scorer, text: str, full: ModelScore, top_k: int = 3) -> list[SentenceSignal]:
    """`full` is scorer.score(text), already computed by the caller."""
    sentences = sentence_spans(text)
    if len(sentences) < 2 or full.truncated:  # a cut-off tail makes occlusion and prefix scores meaningless
        return []
    # End 0 is the empty prefix (BOS only), the baseline the first sentence's delta is measured from.
    empty, *prefix = scorer.prefix_scores(text, [0, *(s.end for s in sentences)])
    prefix_delta = [p - q for p, q in zip(prefix, [empty, *prefix], strict=False)]
    occlusion = []
    prev_end = 0
    for s in sentences:
        # Cut by offset from the original text; re-joining sentences with spaces moves Japanese scores ~20 points.
        occlusion.append(full.score - scorer.score(text[:prev_end] + text[s.end :]).score)
        prev_end = s.end
    picked = sorted(_top(occlusion, top_k) | _top(prefix_delta, top_k))
    return [SentenceSignal(sentences[i], prefix[i], prefix_delta[i], occlusion[i]) for i in picked]
