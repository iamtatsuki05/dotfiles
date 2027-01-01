"""Turn a source file into scorable chunks. Line numbers are kept so chunks map back to the source."""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable
from pathlib import Path

import emoji

from ai_text_score.types import Chunk, Document, Lang, SourceKind

# Chunk sizes are in model tokens so they hold for any language. The target sits inside the range the
# bands were calibrated at (~900 Japanese chars ≈ 700-850 tokens, ~1500 English chars ≈ 350-700 tokens);
# the cap keeps a chunk under the model's 1024-token input with room for the BOS token.
TARGET_TOKENS = 650
CAP_TOKENS = 1000
SHORT_TOKENS = 200
MIN_PROSE_TOKENS = 30
TokenCounter = Callable[[str], int]
KANA = re.compile(r"[\u3040-\u30ff]")
HANGUL = re.compile(r"[\uac00-\ud7af]")
HAN = re.compile(r"[\u4e00-\u9fff]")
LETTER = re.compile(r"[^\W\d_]")
EN_STOPWORDS = frozenset(
    [
        "the",
        "of",
        "and",
        "to",
        "in",
        "is",
        "that",
        "for",
        "it",
        "with",
        "as",
        "on",
        "are",
        "be",
        "this",
        "by",
        "an",
        "or",
        "from",
        "which",
    ]
)
# Scripts written without spaces between words: sentences are joined without a separator.
UNSPACED: frozenset[Lang] = frozenset({"ja", "zh"})
SENTENCE_END = re.compile(r"(?<=[。．！？!?])(?=\S)|(?<=[.!?।؟])\s+")
DROP_ENVS = (
    r"figure\*?|table\*?|equation\*?|align\*?|gather\*?|multline\*?|eqnarray\*?|tabular\*?|algorithm\*?"
    r"|algorithmic|thebibliography|lstlisting|verbatim|tikzpicture|minted|wrapfigure"
)
# Removed spans become lines holding only this mark instead of empty lines, so a comment or an
# equation inside a paragraph does not split it into fragments too short to score.
HOLE = "\x00"
BINARY_SUFFIXES = {".docx", ".pptx", ".xlsx", ".pdf", ".html", ".htm", ".epub"}
TEXT_KINDS: dict[str, SourceKind] = {".md": "md", ".markdown": "md", ".tex": "tex"}


class DocumentError(Exception):
    """The input could not be read or converted into text."""


# ---------- loading ----------


def _convert(path: Path) -> Document:
    from markitdown import MarkItDown  # heavy import; only needed for binary documents

    try:
        text = MarkItDown().convert(str(path)).text_content
    except Exception as e:  # markitdown raises several unrelated exception types per format
        raise DocumentError(f"markitdown failed on {path.name}: {e}") from e
    out = Path(tempfile.mkdtemp(prefix="ai-text-score-")) / f"{path.stem}.md"
    out.write_text(text)
    return Document(text=text, kind="md", path=out, converted_from=path)


def load_document(path: Path | None, fmt: SourceKind | None, stdin_text: str | None = None) -> Document:
    if path is None:
        if stdin_text is None:
            raise DocumentError("no input: pass a file path or text on stdin")
        return Document(text=stdin_text, kind=fmt or "txt", path=None)
    suffix = path.suffix.lower()
    if suffix in BINARY_SUFFIXES:
        return _convert(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise DocumentError(
            f"{path} is not UTF-8 text; re-save it as UTF-8 first ({e.reason} at byte {e.start})"
        ) from e
    except OSError as e:
        raise DocumentError(f"cannot read {path}: {e}") from e
    return Document(text=text, kind=fmt or TEXT_KINDS.get(suffix, "txt"), path=path)


# ---------- text extraction ----------


def _hole(m: re.Match[str]) -> str:
    return (HOLE + "\n") * m.group(0).count("\n") + HOLE


def clean_tex_body(src: str) -> str:
    src = re.sub(r"^[ \t]*%.*$", HOLE, src, flags=re.M)
    src = re.sub(r"(?<!\\)%.*", "", src)
    m = re.search(r"\\begin\{document\}", src)
    if m:
        src = "\n" * src[: m.end()].count("\n") + src[m.end() :]
    src = re.sub(
        r"\\(?:appendix|bibliography\{|begin\{thebibliography\}).*",
        lambda m: "\n" * m.group(0).count("\n"),
        src,
        flags=re.S,
    )
    src = re.sub(rf"\\begin\{{({DROP_ENVS})\}}.*?\\end\{{\1\}}", _hole, src, flags=re.S)
    return re.sub(r"\$\$.*?\$\$|\\\[.*?\\\]", _hole, src, flags=re.S)


def inline_tex(p: str) -> str:
    # Replace citations/refs with placeholders instead of deleting them: deleted refs leave
    # broken sentences, which skews detector scores.
    p = p.replace("\\%", "%").replace("\\$", "＄").replace("~", " ")
    p = re.sub(r"\\\((.*?)\\\)", "x", p, flags=re.S)
    p = re.sub(r"\$([^$]{1,12})\$", lambda m: re.sub(r"[\\{}^_]", "", m.group(1)), p)
    p = re.sub(r"\$[^$]*\$", "x", p)
    p = re.sub(r"\\(?:citet|citeauthor)\*?(\[[^\]]*\])?\{[^{}]*\}", "Smith et al. [3]", p)
    p = re.sub(r"\\cite[a-z]*\*?(\[[^\]]*\])*\{[^{}]*\}", "[3]", p)
    p = re.sub(r"\\(?:ref|autoref|cref|Cref)\{[^{}]*\}", "2", p)
    p = re.sub(r"\\eqref\{[^{}]*\}", "(2)", p)
    p = re.sub(r"\\(?:label|footnote|url|href|includegraphics|vspace|hspace)\*?(\[[^\]]*\])?\{[^{}]*\}", "", p)
    p = re.sub(r"\\(?:sub)*section\*?\{[^{}]*\}|\\paragraph\*?\{[^{}]*\}|\\(?:begin|end)\{[^{}]*\}", "", p)
    for _ in range(3):
        p = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?\{([^{}]*)\}", r"\2", p)
    return re.sub(r"\\[a-zA-Z]+\*?|\\\\|[{}]", "", p)


def clean_md_body(src: str) -> str:
    src = re.sub(r"\A---\n.*?\n---\n", lambda m: "\n" * m.group(0).count("\n"), src, flags=re.S)
    src = re.sub(r"^(```|~~~).*?^\1[ \t]*$", _hole, src, flags=re.S | re.M)
    src = re.sub(r"^\$\$.*?^\$\$[ \t]*$", _hole, src, flags=re.S | re.M)
    return re.sub(r"<!--.*?-->", _hole, src, flags=re.S)


def inline_md(p: str) -> str:
    lines = [line for line in p.splitlines() if not re.match(r"\s*(#|\||<)", line)]
    p = "\n".join(re.sub(r"^\s*(?:[-*+]|\d+\.)\s+|^\s*>\s?", "", line) for line in lines)
    p = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", p)
    p = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", p)
    p = re.sub(r"\$(?=\S)[^$\n]+?(?<=\S)\$(?!\d)", "x", p)
    return re.sub(r"\*\*|__|(?<!\w)[*_]|[*_](?!\w)|`", "", p)


def paragraphs(doc: Document) -> list[tuple[int, str]]:
    """(start line, normalised text) per paragraph. Emoji are demojized here so later offsets stay valid."""
    src = doc.text.replace("\r\n", "\n")
    body = clean_tex_body(src) if doc.kind == "tex" else clean_md_body(src) if doc.kind == "md" else src
    inline: Callable[[str], str] = inline_tex if doc.kind == "tex" else inline_md if doc.kind == "md" else (lambda p: p)
    out: list[tuple[int, str]] = []
    line = 1
    for block in re.split(r"(\n[ \t]*\n)", body):
        if block.strip() and not re.fullmatch(r"\n[ \t]*\n", block):
            start = line + block[: len(block) - len(block.lstrip())].count("\n")
            text = re.sub(r"\s+", " ", emoji.demojize(inline(block.replace(HOLE, " ")))).strip()
            if text:
                out.append((start, text))
        line += block.count("\n")
    return out


# ---------- chunking ----------


def lang_of(text: str) -> Lang:
    """Best-effort label from the script; English is told apart from other Latin text by stopwords."""
    letters = max(1, len(LETTER.findall(text)))
    if len(KANA.findall(text)) > 0.05 * letters:
        return "ja"
    if len(HANGUL.findall(text)) > 0.2 * letters:
        return "ko"
    if len(HAN.findall(text)) > 0.2 * letters:
        return "zh"
    words = re.findall(r"[a-z]+", text.lower())
    if words and sum(w in EN_STOPWORDS for w in words) >= 0.08 * len(words):
        return "en"
    return "other"


def _join(lang: Lang, a: str, b: str) -> str:
    return a + b if lang in UNSPACED or not a else f"{a} {b}"


def _split_long(text: str, lang: Lang, count: TokenCounter, target: int) -> list[str]:
    """Split a paragraph over the cap at sentence ends so no part is truncated by the model."""
    if count(text) <= CAP_TOKENS:
        return [text]
    parts: list[str] = []
    cur = ""
    for sent in SENTENCE_END.split(text):
        if cur and count(_join(lang, cur, sent)) > target:
            parts.append(cur)
            cur = ""
        cur = _join(lang, cur, sent)
    return [*parts, cur] if cur else parts


def make_chunks(
    paras: list[tuple[int, str]], count: TokenCounter, per_paragraph: bool = False, target: int = TARGET_TOKENS
) -> list[Chunk]:
    """Merge prose paragraphs into ~target-token chunks (or keep one per paragraph).

    Language changes do not end a chunk: a quoted English sentence inside Japanese prose would otherwise leave
    chunks far below the size the bands were calibrated at. Each chunk is labelled by its dominant language."""
    out: list[tuple[int, str]] = []
    cur: tuple[int, str] | None = None
    for start, text in paras:
        if count(text) < MIN_PROSE_TOKENS:
            continue
        for piece in _split_long(text, lang_of(text), count, target):
            if cur and (per_paragraph or count(cur[1] + "\n" + piece) > CAP_TOKENS):
                out.append(cur)
                cur = None
            cur = (start, piece) if cur is None else (cur[0], cur[1] + "\n" + piece)
            if count(cur[1]) >= target:
                out.append(cur)
                cur = None
    if cur:
        prev = out[-1] if out else None
        if not per_paragraph and prev and count(cur[1]) < SHORT_TOKENS and count(prev[1] + "\n" + cur[1]) <= CAP_TOKENS:
            out[-1] = (prev[0], prev[1] + "\n" + cur[1])
        else:
            out.append(cur)
    return [Chunk(index=i, line=line, lang=lang_of(text), text=text) for i, (line, text) in enumerate(out)]
