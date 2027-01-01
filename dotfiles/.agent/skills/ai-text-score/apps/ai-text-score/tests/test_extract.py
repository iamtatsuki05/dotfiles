import re
from pathlib import Path

import pytest

from ai_text_score.extract import CAP_TOKENS, DocumentError, lang_of, load_document, make_chunks, paragraphs
from ai_text_score.types import Document, SourceKind


def count(text: str) -> int:
    """Stand-in tokenizer: one token per CJK character, otherwise one per word."""
    return len(re.findall(r"[\u3040-\u9fff\uac00-\ud7af]", text)) + len(re.findall(r"[A-Za-z0-9]+", text))


EN = "This is a plain sentence about nothing in particular that we repeat once more for length here. "


def en(n: int) -> str:
    return (EN * n).strip()


def doc(text: str, kind: SourceKind = "txt") -> Document:
    return Document(text=text, kind=kind, path=None)


def test_tex_comment_and_equation_keep_one_paragraph() -> None:
    src = f"{en(1)}\n% a full-line comment\n\\[ x = y \\]\n{en(1)}\n"
    paras = paragraphs(doc(src, "tex"))
    assert len(paras) == 1
    assert len(make_chunks(paras, count)) == 1


def test_tex_inline_handling() -> None:
    src = (
        "Rates of 50\\% are common~here, see \\cite{a,b} and \\ref{fig:x}"
        " with $x_1$ and $\\alpha + \\beta + gamma$ ok.\n"
    )
    ((_, text),) = paragraphs(doc(src, "tex"))
    assert "50% are common here" in text
    assert "[3]" in text
    assert "\\cite" not in text
    assert "x1" in text
    assert text.endswith("ok.")


def test_tex_preamble_and_bibliography_dropped() -> None:
    src = f"\\documentclass{{article}}\n\\begin{{document}}\n{en(2)}\n\\bibliography{{refs}}\nignored words\n"
    paras = paragraphs(doc(src, "tex"))
    assert len(paras) == 1
    assert paras[0][0] == 3
    assert "ignored" not in paras[0][1]


def test_markdown_front_matter_code_and_snake_case() -> None:
    src = f"---\ntitle: x\n---\n\n```py\ncode here\n```\n\nUse my_snake_case_name and *emph* here. {en(2)}\n"
    paras = paragraphs(doc(src, "md"))
    assert len(paras) == 1
    assert paras[0][0] == 9
    assert "my_snake_case_name" in paras[0][1]
    assert "code here" not in paras[0][1]
    assert "*" not in paras[0][1]


def test_markdown_nested_bullets_kept() -> None:
    src = "- top item\n  - nested item\n    - deeper item\n"
    ((_, text),) = paragraphs(doc(src, "md"))
    assert text == "top item nested item deeper item"


def test_line_numbers_map_to_source() -> None:
    src = "\n\nfirst paragraph\n\n\nsecond paragraph\nstill second\n"
    assert paragraphs(doc(src)) == [(3, "first paragraph"), (6, "second paragraph still second")]


def test_crlf_normalised_and_emoji_demojized() -> None:
    src = "line one\r\nline two 😀\r\n"
    ((_, text),) = paragraphs(doc(src))
    assert text == "line one line two :grinning_face:"


def test_per_paragraph_one_chunk_each() -> None:
    src = f"{en(2)}\n\n{en(2)}\n\n{en(2)}\n"
    paras = paragraphs(doc(src))
    assert len(make_chunks(paras, count, per_paragraph=True)) == 3
    assert len(make_chunks(paras, count)) == 1


def test_short_paragraphs_dropped() -> None:
    assert make_chunks(paragraphs(doc("too short")), count) == []


def test_long_japanese_paragraph_split_under_cap() -> None:
    sentence = "これは検出器に渡すための長い日本語の文であり、十分な長さを持っています。"
    chunks = make_chunks(paragraphs(doc(sentence * 120)), count)
    assert len(chunks) > 1
    assert all(c.lang == "ja" and count(c.text) <= CAP_TOKENS for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_chunk_text_invariant() -> None:
    src = "\n\n".join([en(3), "日本語の段落です。" * 20, en(40), en(2)])
    chunks = make_chunks(paragraphs(doc(src)), count)
    assert chunks
    for c in chunks:
        assert "  " not in c.text
        assert not re.search(r"[\r\t\f\v]", c.text)
        assert all(part.strip() == part and part for part in c.text.split("\n"))


def test_load_document_kinds(tmp_path: Path) -> None:
    for name, kind in [("a.md", "md"), ("a.markdown", "md"), ("a.tex", "tex"), ("a.txt", "txt"), ("a.xyz", "txt")]:
        p = tmp_path / name
        p.write_text("hello")
        d = load_document(p, None)
        assert (d.kind, d.path, d.converted_from) == (kind, p, None)
    assert load_document(tmp_path / "a.md", "tex").kind == "tex"
    assert load_document(None, None, "hi").kind == "txt"
    assert load_document(None, "md", "hi").kind == "md"


def test_conversion_failure_raises_document_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Failing:
        def convert(self, source: str) -> None:
            raise ValueError("boom")

    # markitdown falls back to plain text on most corrupt input, so simulate a converter that fails.
    monkeypatch.setattr("markitdown.MarkItDown", Failing)
    bad = tmp_path / "bad.docx"
    bad.write_bytes(b"not a zip")
    with pytest.raises(DocumentError, match="boom"):
        load_document(bad, None)


def test_docx_converted_to_markdown(tmp_path: Path) -> None:
    import docx

    path = tmp_path / "memo.docx"
    d = docx.Document()
    d.add_paragraph("Hello converted world.")
    d.save(str(path))
    loaded = load_document(path, None)
    assert loaded.kind == "md"
    assert loaded.converted_from == path
    assert loaded.path is not None
    assert loaded.path.name == "memo.md"
    assert "Hello converted world." in loaded.text


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("これは日本語の文章です。漢字とかなが混ざっています。", "ja"),
        ("这是一个中文句子，没有假名。我们测试语言识别。", "zh"),
        ("이것은 한국어 문장입니다. 언어 감지를 테스트합니다.", "ko"),
        ("This is an English sentence and it is used for the test of the detector.", "en"),
        ("Ceci est une phrase française pour tester la détection de la langue.", "other"),
    ],
)
def test_lang_of_labels_scripts(text: str, lang: str) -> None:
    assert lang_of(text) == lang


def test_language_changes_do_not_fragment_chunks() -> None:
    ja = "これは日本語の段落で、モデルが採点できる長さになるように文を続けて書いています。" * 2
    en = "This English quotation sits inside the Japanese text and is long enough to be kept as prose here. " * 2
    paras = [(1, ja), (3, en), (5, ja), (7, en), (9, ja)]
    chunks = make_chunks(paras, count)
    assert len(chunks) == 1
    assert chunks[0].lang == "ja"
    assert [c.lang for c in make_chunks(paras, count, per_paragraph=True)] == ["ja", "en", "ja", "en", "ja"]


def test_non_utf8_text_fails_instead_of_scoring_garbage(tmp_path: Path) -> None:
    path = tmp_path / "sjis.txt"
    path.write_bytes("これはシフトJISで保存した文章です。".encode("shift_jis"))
    with pytest.raises(DocumentError, match="not UTF-8"):
        load_document(path, None)
