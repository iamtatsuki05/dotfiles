"""Row shapes shared by every training stage. Stages exchange Parquet files with exactly these columns.

Data never lives in the repo: local copies go under DATA_DIR, the shared copy is the private HF dataset.
Kept free of project imports so Colab stages can upload this file next to their script.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

DATA_DIR = Path.home() / ".cache" / "ai-text-score" / "train"
HF_DATASET = "iamtatsuki05/ai-text-score-train"

# ChatGPT was released on 2022-11-30; human text must predate it with margin, and must not have been revised after.
HUMAN_CUTOFF = "2022-06-30"
REVISION_CUTOFF = "2022-11-30"

Lang = Literal["en", "ja", "zh", "ko"]
Domain = Literal["academic", "news", "encyclopedia", "qa", "web", "creative", "government", "email"]
Split = Literal["train", "val", "test"]
Kind = Literal["edit", "mirror"]


@dataclass(frozen=True)
class HumanRow:
    """One human passage. `doc_id` groups passages cut from the same document so splits never leak."""

    id: str
    doc_id: str
    lang: Lang
    domain: Domain
    source: str  # HF dataset id
    created: str  # ISO date of first publication
    license: str
    text: str
    split: Split


@dataclass(frozen=True)
class GeneratedRow:
    """An AI-edited version (`edit`) or a synthetic mirror (`mirror`, fully generated) of a human passage."""

    id: str
    source_id: str  # HumanRow.id
    kind: Kind
    prompt_id: str
    generator: str  # HF model id
    lang: Lang
    domain: Domain
    text: str
    split: Split


@dataclass(frozen=True)
class LabeledRow:
    """Training example. Human passages have distance 0 and bucket 0; mirrors are pinned to the top bucket."""

    id: str
    text: str
    lang: Lang
    domain: Domain
    generator: str  # "human" for human passages
    prompt_id: str  # GeneratedRow.prompt_id; "" for human passages, "mirror" for mirrors
    kind: Literal["human", "edit", "mirror"]
    distance: float  # 1 - cosine similarity to the human source
    bucket: int
    split: Split


def split_of(doc_id: str, val: float = 0.04, test: float = 0.08) -> Split:
    """Deterministic split by document, so reruns and every derived row agree."""
    x = int(hashlib.sha1(doc_id.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "test" if x < test else "val" if x < test + val else "train"


_FENCE_LINE = re.compile(r"^\s*(```|~~~)")
_RULE_LINE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
_BULLET = re.compile(r"^\s*(?:[-*+•]|\d{1,2}[.)])\s+")
_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)")
# ASCII word characters only: \w also matches kana/kanji, which would leave *emphasis* inside CJK text.
_ITALIC = re.compile(
    r"(?<![*A-Za-z0-9])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*A-Za-z0-9])"
    r"|(?<![_A-Za-z0-9])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![_A-Za-z0-9])"
)
_SPACES = re.compile(r"[ \t]+")


def canonical_text(text: str) -> str:
    """Apply `_canonical_once` until nothing changes, so human (built, then labeled) and AI text end identical."""
    while (out := _canonical_once(text)) != text:
        text = out
    return text


def _canonical_once(text: str) -> str:
    """One shared form for human and AI text, so formatting cannot separate the classes.

    Drops markdown decoration (code fences, rules, heading and bullet markers, bold and italics markers), then
    splits into paragraphs on any newline, strips each, collapses runs of spaces and tabs, and joins with a single
    newline. Human passages are already built that way; models add blank lines and trailing spaces."""
    lines: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _FENCE_LINE.match(line) or _RULE_LINE.match(line):
            continue
        line = _BULLET.sub("", _HEADING.sub("", line))
        line = _ITALIC.sub(lambda m: m.group(1) or m.group(2), _BOLD.sub(lambda m: m.group(1) or m.group(2), line))
        line = _SPACES.sub(" ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)
