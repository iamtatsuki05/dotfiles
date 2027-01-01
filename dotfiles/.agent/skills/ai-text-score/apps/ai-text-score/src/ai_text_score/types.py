"""Data shapes shared by every module. Offsets are character offsets into `Chunk.text`."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Literal, Protocol

Lang = Literal["ja", "zh", "ko", "en", "other"]
SourceKind = Literal["md", "tex", "txt"]
RuleSource = Literal["natural-japanese", "stop-slop"]

MID_THRESHOLD = 35.0
HIGH_THRESHOLD = 50.0
SLOPTOTAL_FLAG = 45.0


class ModelAccessError(Exception):
    """The detector weights could not be loaded; the message tells the user how to fix access."""


class Band(StrEnum):
    LOW = "low"
    MID = "mid"
    HIGH = "high"

    @classmethod
    def of(cls, score: float) -> Band:
        if score >= HIGH_THRESHOLD:
            return cls.HIGH
        return cls.MID if score >= MID_THRESHOLD else cls.LOW


@dataclass(frozen=True)
class Document:
    """Prose-bearing source text. `converted_from` is set when a binary document was converted to Markdown,
    and `path` then points at the converted Markdown so reported line numbers can be looked up."""

    text: str
    kind: SourceKind
    path: Path | None
    converted_from: Path | None = None


@dataclass(frozen=True)
class Chunk:
    """Whitespace-normalised prose: paragraphs joined by a single "\n", no other newlines or space runs."""

    index: int
    line: int
    lang: Lang
    text: str


@dataclass(frozen=True)
class Sentence:
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class ModelScore:
    score: float  # 0-100, higher = more AI-like
    truncated: bool  # input exceeded the model's token limit; the tail was not scored


@dataclass(frozen=True)
class SentenceSignal:
    sentence: Sentence
    prefix_score: float  # score of the chunk cut right after this sentence
    prefix_delta: float  # change in prefix score this sentence caused
    occlusion_delta: float  # full score minus score with this sentence removed (> 0: pushes towards AI)


@dataclass(frozen=True)
class RuleHit:
    source: RuleSource
    category: str
    excerpt: str
    detail: str
    hint: str


@dataclass
class ChunkReport:
    chunk: Chunk
    model: ModelScore
    suspects: list[SentenceSignal] = field(default_factory=list)
    rule_hits: list[RuleHit] = field(default_factory=list)
    sloptotal: float | None = None

    @property
    def band(self) -> Band:
        return Band.of(self.model.score)


class Scorer(Protocol):
    """What explain.py needs from a detector. Text is a chunk text; the scorer does its own normalisation,
    which must keep character offsets unchanged."""

    def score(self, text: str) -> ModelScore: ...

    def count_tokens(self, text: str) -> int: ...

    def prefix_scores(self, text: str, ends: list[int]) -> list[float]:
        """Score of text[:end] for each end offset, from a single forward pass."""
        ...
