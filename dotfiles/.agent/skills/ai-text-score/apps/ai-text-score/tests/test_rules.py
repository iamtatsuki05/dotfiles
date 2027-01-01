from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from ai_text_score.rules import (
    LINT_RELATIVE,
    PHRASES_RELATIVE,
    RuleToolError,
    english_hits,
    find_skill_file,
    japanese_hits,
    parse_phrases,
)
from ai_text_score.types import Chunk

FIXTURE = """# Phrases to Remove

## Openers

Remove these. State the content directly.

- "Here's what [X]"
- "Let that sink in." / "Full stop."

## Jargon

| Avoid | Use instead |
|-------|-------------|
| Navigate (challenges) | Handle, address |
"""
INSTRUCTION = "Remove these. State the content directly."

needs_lint = pytest.mark.skipif(
    shutil.which("uv") is None or find_skill_file(LINT_RELATIVE) is None, reason="uv or lint.py missing"
)
needs_phrases = pytest.mark.skipif(find_skill_file(PHRASES_RELATIVE) is None, reason="stop-slop phrases.md missing")


def en(index: int, text: str) -> Chunk:
    return Chunk(index=index, line=1, lang="en", text=text)


def ja(index: int, text: str) -> Chunk:
    return Chunk(index=index, line=1, lang="ja", text=text)


@pytest.fixture
def phrases(tmp_path: Path) -> Path:
    p = tmp_path / "phrases.md"
    p.write_text(FIXTURE)
    return p


def test_find_skill_file(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.md").write_text("x")
    assert find_skill_file("a/x.md", tmp_path) == tmp_path / "a" / "x.md"
    assert find_skill_file("a/missing.md", tmp_path) is None


def test_parse_phrases(phrases: Path) -> None:
    assert [(c, h) for c, h, _ in parse_phrases(phrases)] == [
        ("Openers", INSTRUCTION),
        ("Openers", INSTRUCTION),
        ("Openers", INSTRUCTION),
        ("Jargon", "Use instead: Handle, address"),
    ]


def test_english_hits(phrases: Path) -> None:
    chunks = [
        en(0, "Here's what most people miss about it. We must navigate challenges. Full stop."),
        en(1, "Plain sentence with nothing odd."),
        ja(2, "Here's what"),
    ]
    hits = english_hits(chunks, phrases)
    assert set(hits) == {0}
    assert {h.excerpt.lower() for h in hits[0]} == {"here's what most", "navigate", "full stop"}
    assert all(h.source == "stop-slop" for h in hits[0])


def test_english_word_boundary(phrases: Path) -> None:
    assert english_hits([en(0, "She went to navigated waters.")], phrases) == {}


@needs_phrases
def test_english_hits_real_file() -> None:
    hits = english_hits([en(0, "At the end of the day, we shipped it. Let me be clear: it works.")])
    assert {h.excerpt.lower() for h in hits[0]} >= {"at the end of the day", "let me be clear"}


@needs_lint
def test_japanese_hits_real_lint() -> None:
    chunks = [
        ja(3, "この点は極めて重要です。\n次の節で詳しく述べます。"),
        ja(5, "昨日は雨が降ったので、傘を持って駅まで歩いた。"),
        ja(6, "包括的な対応が求められる。"),
    ]
    hits = japanese_hits(chunks)
    forbidden = {i: [h for h in hs if h.category == "forbidden_phrase"] for i, hs in hits.items()}
    assert any("極めて重要" in h.detail for h in forbidden[3])
    assert any("包括的" in h.detail for h in forbidden[6])
    assert not forbidden.get(5)
    assert all(h.source == "natural-japanese" for hs in hits.values() for h in hs)


def test_japanese_lint_failure_raises(tmp_path: Path) -> None:
    bad = tmp_path / "lint.py"
    bad.write_text("import sys\nsys.exit('boom')\n")
    with pytest.raises(RuleToolError, match="boom"):
        japanese_hits([ja(0, "極めて重要です。")], bad)


def test_japanese_missing_lint_returns_empty(tmp_path: Path) -> None:
    assert japanese_hits([ja(0, "x")], tmp_path / "nope.py") == {}
