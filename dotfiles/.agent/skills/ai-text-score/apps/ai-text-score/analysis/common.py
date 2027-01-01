"""Shared pieces for the analysis scripts: corpus spec, detector construction, cached chunk scoring."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypedDict, cast

import torch

from ai_text_score import extract
from ai_text_score.detector import MODEL_REPO, EditLensDetector
from ai_text_score.device import Backend
from ai_text_score.types import Chunk

# Corpus lists, scores and logs describe the user's private documents, so they live outside the repo.
DATA_DIR = Path.home() / ".cache" / "ai-text-score" / "analysis"
RESULTS_DIR = DATA_DIR / "results"
CORPUS_FILE = DATA_DIR / "corpus.json"
DEFAULT_MODEL: str | Path = MODEL_REPO
LABELS = ("human", "ai", "unknown")
Label = Literal["human", "ai", "unknown"]


@dataclass(frozen=True)
class CorpusEntry:
    path: Path
    label: Label
    name: str


class ChunkRecord(TypedDict):
    name: str
    label: str
    lang: str
    chunk: int
    line: int
    tokens: int
    score: float
    truncated: bool
    seconds: float


def load_corpus(spec: Path) -> list[CorpusEntry]:
    raw = json.loads(spec.read_text())
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{spec}: expected a non-empty JSON list")
    entries: list[CorpusEntry] = []
    names: set[str] = set()
    for i, item in enumerate(raw):
        if not isinstance(item, dict) or set(item) != {"path", "label", "name"}:
            raise ValueError(f"{spec}[{i}]: need exactly the keys path, label, name")
        if item["label"] not in LABELS:
            raise ValueError(f"{spec}[{i}]: label must be one of {LABELS}, got {item['label']!r}")
        if not isinstance(item["path"], str) or not isinstance(item["name"], str) or not item["name"]:
            raise ValueError(f"{spec}[{i}]: path and name must be non-empty strings")
        if item["name"] in names:
            raise ValueError(f"{spec}[{i}]: duplicate name {item['name']!r}")
        names.add(item["name"])
        entries.append(CorpusEntry(Path(item["path"]).expanduser(), item["label"], item["name"]))
    return entries


def cache_key(path: Path, target_tokens: int, model_dir: str | Path) -> str:
    # The chunking code is part of the key: changing it changes which chunks get scored.
    code = hashlib.sha1(Path(extract.__file__).read_bytes()).hexdigest()
    raw = f"{path.resolve()}|{path.stat().st_mtime_ns}|{target_tokens}|{model_dir}|{code}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def load_detector(device: str, dtype: torch.dtype, model: str | Path = DEFAULT_MODEL) -> EditLensDetector:
    return EditLensDetector.load(model, Backend(device, dtype))


def doc_chunks(detector: EditLensDetector, path: Path, target_tokens: int) -> list[Chunk]:
    doc = extract.load_document(path, None)
    return extract.make_chunks(extract.paragraphs(doc), detector.count_tokens, target=target_tokens)


def score_chunks(detector: EditLensDetector, entry: CorpusEntry, target_tokens: int) -> list[ChunkRecord]:
    out: list[ChunkRecord] = []
    for c in doc_chunks(detector, entry.path, target_tokens):
        t0 = time.perf_counter()
        s = detector.score(c.text)
        out.append(
            ChunkRecord(
                name=entry.name,
                label=entry.label,
                lang=c.lang,
                chunk=c.index,
                line=c.line,
                tokens=detector.count_tokens(c.text),
                score=s.score,
                truncated=s.truncated,
                seconds=time.perf_counter() - t0,
            )
        )
    return out


def score_corpus(
    detector: EditLensDetector,
    corpus: list[CorpusEntry],
    target_tokens: int,
    model_dir: str | Path = DEFAULT_MODEL,
    use_cache: bool = True,
) -> list[ChunkRecord]:
    """Per-chunk records for every document. JSONL cache per document, keyed by (mtime, target, model dir)."""
    cache_dir = RESULTS_DIR / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    records: list[ChunkRecord] = []
    for entry in corpus:
        cache = cache_dir / f"{entry.name}-{cache_key(entry.path, target_tokens, model_dir)}.jsonl"
        if use_cache and cache.exists():
            rows: list[Any] = [json.loads(line) for line in cache.read_text().splitlines()]
            for r in rows:
                r["label"] = entry.label  # the label may have changed since the cache was written
            recs = cast("list[ChunkRecord]", rows)
        else:
            recs = score_chunks(detector, entry, target_tokens)
            if use_cache:
                cache.write_text("".join(json.dumps(r) + "\n" for r in recs))
        records += recs
    return records


def write_outputs(stem: str, data: Any, markdown: str) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"{stem}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    (RESULTS_DIR / f"{stem}.md").write_text(markdown)
