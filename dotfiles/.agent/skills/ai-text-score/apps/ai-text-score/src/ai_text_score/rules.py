"""Rule-based hints from the sibling writing-lint skills (natural-japanese, stop-slop)."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from functools import cache
from pathlib import Path

from ai_text_score.types import Chunk, RuleHit

# <skills>/ai-text-score/apps/ai-text-score/src/ai_text_score/rules.py -> <skills>
_DEFAULT_SKILLS_DIR = Path(__file__).resolve().parents[5]
LINT_RELATIVE = "natural-japanese/scripts/lint.py"
PHRASES_RELATIVE = "stop-slop/references/phrases.md"

_HEADING = re.compile(r"^##\s+(.+)$")
_BULLET = re.compile(r"^-\s+(.+)$")
_QUOTED = re.compile(r'"([^"]+)"')
_WILDCARD = r"\w+(?:\s+\w+){0,3}?"  # [X] stands for a few words

Entry = tuple[str, str, re.Pattern[str]]  # (category, hint, pattern)


class RuleToolError(RuntimeError):
    pass


def find_skill_file(relative: str, skills_dir: Path = _DEFAULT_SKILLS_DIR) -> Path | None:
    path = skills_dir / relative
    return path if path.is_file() else None


def japanese_hits(chunks: list[Chunk], lint_path: Path | None = None) -> dict[int, list[RuleHit]]:
    lint = lint_path or find_skill_file(LINT_RELATIVE)
    ja = [c for c in chunks if c.lang == "ja"]
    if lint is None or not lint.is_file() or not ja:
        return {}

    lines: list[str] = []
    owner: dict[int, int] = {}  # 1-based file line -> chunk index
    for chunk in ja:
        for paragraph in chunk.text.split("\n"):
            lines.append(paragraph)
            owner[len(lines)] = chunk.index
        lines.append("")  # lint.py treats blank lines as paragraph breaks

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "draft.md"
        src.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            proc = subprocess.run(["uv", "run", str(lint), "--json", str(src)], capture_output=True, text=True)
        except FileNotFoundError as e:
            raise RuleToolError(f"cannot run natural-japanese lint: {e}") from e
    if proc.returncode != 0:
        raise RuleToolError(f"natural-japanese lint failed (exit {proc.returncode}): {proc.stderr.strip()}")
    try:
        findings = json.loads(proc.stdout)["findings"]
    except (ValueError, KeyError) as e:
        raise RuleToolError(f"natural-japanese lint printed unexpected output: {e}") from e

    hits: dict[int, list[RuleHit]] = {}
    try:
        for f in findings:
            index = owner.get(f["line"])
            if index is not None:
                hits.setdefault(index, []).append(
                    RuleHit("natural-japanese", f["category"], f["excerpt"], f["detail"], f.get("hint") or "")
                )
    except (KeyError, TypeError) as e:
        raise RuleToolError(f"natural-japanese lint finding has an unexpected shape: {e}") from e
    return hits


def _phrase_regex(phrase: str) -> re.Pattern[str]:
    phrase = re.sub(r"\s*\(.*?\)", "", phrase).strip().rstrip(".:,")
    body = _WILDCARD.join(re.escape(p) for p in phrase.split("[X]")).replace("'", "['’]")
    if phrase[:1].isalnum():
        body = r"\b" + body
    if phrase[-1:].isalnum():
        body += r"\b"
    return re.compile(body, re.IGNORECASE)


def parse_phrases(path: Path) -> list[Entry]:
    """The hint is the section's first prose line, or the table's "Use instead" cell."""
    entries: list[Entry] = []
    category = ""
    instruction = ""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise RuleToolError(f"cannot read {path}: {e}") from e
    for raw in text.splitlines():
        line = raw.strip()
        if m := _HEADING.match(line):
            category, instruction = m.group(1), ""
        elif not line or not category:
            continue
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 2 and cells[0] and not set(cells[0]) <= {"-"} and cells[0] != "Avoid":
                entries.append((category, f"Use instead: {cells[1]}", _phrase_regex(cells[0])))
        elif m := _BULLET.match(line):
            for quoted in _QUOTED.findall(m.group(1)):
                for phrase in quoted.split(" / "):
                    phrase = phrase.replace("...", "").strip()
                    if phrase:
                        entries.append((category, instruction, _phrase_regex(phrase)))
        elif not instruction:
            instruction = line
    return entries


@cache
def _real_phrases() -> list[Entry]:
    path = find_skill_file(PHRASES_RELATIVE)
    return parse_phrases(path) if path else []


def english_hits(chunks: list[Chunk], phrases_path: Path | None = None) -> dict[int, list[RuleHit]]:
    entries = parse_phrases(phrases_path) if phrases_path else _real_phrases()
    hits: dict[int, list[RuleHit]] = {}
    for chunk in chunks:
        if chunk.lang != "en":
            continue
        for category, hint, pattern in entries:
            for m in pattern.finditer(chunk.text):
                hits.setdefault(chunk.index, []).append(
                    RuleHit("stop-slop", category, m.group(0), f"AI-sounding phrase: {m.group(0)!r}", hint)
                )
    return hits
