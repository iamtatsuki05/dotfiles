import json
from collections.abc import Iterator
from typing import Any

import pytest
from build_human import (
    REGISTRY,
    UNSPACED,
    Source,
    _common_pile,
    arxiv_eligible,
    clean_email,
    collect,
    cut_passages,
    date_ok,
    decode_literal,
    detokenize,
    dump_date,
    dump_ok,
    is_accepted,
    iso_date,
    passage_ok,
    scaled_target,
    strip_wiki40b,
    unquote_json,
)
from schema import HUMAN_CUTOFF, REVISION_CUTOFF, split_of

SENT = "The committee reviewed the proposal carefully and then decided to postpone the final vote until spring. "
JA = "委員会は提案を慎重に検討した結果、最終的な採決を春まで延期することを決めました。"


def en_paragraph(sentences: int = 5) -> str:
    return (SENT * sentences).strip()


def versions(*created: str) -> list[dict[str, str]]:
    return [{"version": f"v{i}", "created": c} for i, c in enumerate(created, 1)]


def test_date_filters() -> None:
    assert iso_date("2003-8-18") == "2003-08-18"
    assert iso_date("2010-02-10T10:45:00+0900") == "2010-02-10"
    assert iso_date(None) is None
    assert date_ok("2022-06-30") and not date_ok("2022-07-01") and not date_ok(None)
    assert dump_ok("CC-MAIN-2022-21") and not dump_ok("CC-MAIN-2022-27") and dump_ok("CC-MAIN-2013-20")
    assert dump_date("CC-MAIN-2022-21") <= HUMAN_CUTOFF


@pytest.mark.parametrize(
    ("journal_ref", "doi", "comments", "expected"),
    [
        (None, None, None, False),
        ("None", "", "12 pages, 3 figures", False),
        ("Phys.Rev.D76:013009", None, None, True),
        (None, "10.1103/PhysRevD.76.013009", None, True),
        (None, None, "Accepted at ICML 2021", True),
        (None, None, "to appear in JMLR", True),
        (None, None, "Proceedings of the 2020 workshop", True),
        (None, None, "submitted to a journal", False),
    ],
)
def test_acceptance(journal_ref: Any, doi: Any, comments: Any, expected: bool) -> None:
    assert is_accepted(journal_ref, doi, comments) is expected


def test_arxiv_requires_early_first_version_no_late_revision_and_acceptance() -> None:
    ok = {"doi": "10.1/x", "versions": versions("Mon, 2 Apr 2007 19:18:42 GMT", "Tue, 24 Jul 2007 20:10:27 GMT")}
    assert arxiv_eligible(ok)
    assert not arxiv_eligible({**ok, "doi": None})
    late_first = {"doi": "10.1/x", "versions": versions("Fri, 01 Jul 2022 00:00:00 GMT")}
    assert not arxiv_eligible(late_first)
    revised = {"doi": "10.1/x", "versions": versions("Mon, 2 Apr 2007 19:18:42 GMT", "Thu, 22 Oct 2026 08:13:23 GMT")}
    assert not arxiv_eligible(revised)
    boundary = {"doi": "10.1/x", "versions": versions("Mon, 2 Apr 2007 00:00:00 GMT", "Wed, 30 Nov 2022 12:00:00 GMT")}
    assert arxiv_eligible(boundary)
    assert REVISION_CUTOFF == "2022-11-30"
    stringified = {"doi": "10.1/x", "versions": str(versions("Mon, 2 Apr 2007 19:18:42 GMT"))}
    assert arxiv_eligible(stringified)


def test_wiki40b_markers_titles_and_headings_are_stripped() -> None:
    raw = "\n_START_ARTICLE_\nSeventeen\n_START_SECTION_\n概要\n_START_PARAGRAPH_\n第一段。_NEWLINE_第二段。\n"
    out = strip_wiki40b(raw)
    assert out == "第一段。\n\n第二段。"
    assert "_START_" not in out and "_NEWLINE_" not in out and "Seventeen" not in out and "概要" not in out


def test_wiki40b_bytes_literals_are_decoded() -> None:
    raw = "_START_ARTICLE_\nT\n_START_PARAGRAPH_\n日本語"
    as_bytes = raw.encode()
    assert strip_wiki40b(as_bytes) == "日本語"
    assert strip_wiki40b(repr(as_bytes)) == "日本語"
    assert decode_literal("b'Q677915'") == "Q677915"
    assert decode_literal("plain") == "plain"


def test_text_cleanup_helpers() -> None:
    assert unquote_json(json.dumps("line one\nline two")) == "line one\nline two"
    assert unquote_json('"quoted" text') == '"quoted" text'
    assert detokenize("`` I do n't know , '' he said .") == '"I don\'t know," he said.'
    assert clean_email("Please send it.\n> quoted\n-----Original Message-----\nFrom: x") == "Please send it."


def test_english_passage_limits() -> None:
    text = "\n\n".join(en_paragraph() for _ in range(40))
    passages = cut_passages(text, "en", "txt", "doc-1")
    assert 1 <= len(passages) <= 3
    for p in passages:
        assert 120 <= len(p.split()) <= 600
        assert all(line == en_paragraph() for line in p.split("\n"))  # whole paragraphs only


def test_japanese_passage_limits_are_characters() -> None:
    text = "\n\n".join(JA * 4 for _ in range(30))
    passages = cut_passages(text, "ja", "txt", "doc-ja")
    assert 1 <= len(passages) <= 3
    assert all(250 <= len(p) <= 1200 for p in passages)
    assert cut_passages(JA, "ja", "txt", "short") == []


def test_short_documents_yield_nothing_and_selection_is_deterministic() -> None:
    assert cut_passages(en_paragraph(2), "en", "txt", "d") == []
    text = "\n\n".join(f"Paragraph {i}. {en_paragraph(10)}" for i in range(60))
    assert cut_passages(text, "en", "txt", "same") == cut_passages(text, "en", "txt", "same")


def test_non_prose_paragraphs_never_enter_a_passage() -> None:
    refs = "Smith, J. et al. (2019). A study. Proc. ICML 12, pp. 1-9. Lee, K. et al. (2020). Another. Vol. 3."
    url = "https://example.com/a/very/long/path/to/something https://example.org/more/paths/here/please"
    code = "for (i = 0; i < n; i++) { total += a[i]; } if (x == y) { return z; } while (q) { q--; }"
    boiler = "Copyright © 2020 Example Inc. All rights reserved. Read our privacy policy and cookie settings."
    para = en_paragraph(12)
    text = "\n\n".join([para, refs, url, code, boiler, para])
    passages = cut_passages(text, "en", "txt", "mixed", size=(10, 600))
    assert passages
    joined = "\n".join(passages)
    for bad in ("et al.", "https://", "for (i", "All rights reserved"):
        assert bad not in joined


def test_wrong_language_passages_are_dropped() -> None:
    assert cut_passages("\n\n".join([en_paragraph(10)] * 5), "ja", "txt", "d") == []
    assert cut_passages("\n\n".join([JA * 6] * 5), "en", "txt", "d") == []


def test_registry_entries_are_complete_and_unique() -> None:
    assert len({s.name for s in REGISTRY}) == len(REGISTRY)
    for s in REGISTRY:
        assert s.lang and s.domain and s.license.strip() and s.hf_id and s.target > 0, s.name
    assert {s.lang for s in REGISTRY} == {"en", "ja", "zh", "ko"}
    assert {"ja", "zh"} == UNSPACED
    assert [s.forced_split for s in REGISTRY if s.name == "enron"] == ["test"]


def test_scaled_targets_floor_at_one() -> None:
    src = next(s for s in REGISTRY if s.name == "enron")
    assert scaled_target(src, 1.0) == src.target
    assert scaled_target(src, 0.0001) == 1


def test_split_is_deterministic_and_covers_all_splits() -> None:
    ids = [f"doc-{i}" for i in range(2000)]
    assert [split_of(i) for i in ids] == [split_of(i) for i in ids]
    assert {split_of(i) for i in ids} == {"train", "val", "test"}


def fake_source(**overrides: Any) -> Source:
    def extract(row: Any, aux: Any) -> Any:
        from build_human import Doc

        return Doc(row["id"], "2020-01-01", row["text"]) if row["text"] else None

    base: dict[str, Any] = {
        "name": "fake",
        "hf_id": "fake/ds",
        "lang": "en",
        "domain": "news",
        "license": "test",
        "target": 4,
        "extract": extract,
    }
    return Source(**{**base, **overrides})


def test_collect_stops_at_target_and_keeps_documents_together() -> None:
    rows = [{"id": f"d{i}", "text": "\n\n".join(en_paragraph() for _ in range(30))} for i in range(50)]
    consumed: list[str] = []

    def stream(config: str) -> Iterator[dict[str, str]]:
        for r in rows:
            consumed.append(r["id"])
            yield r

    res = collect(fake_source(), 4, stream)
    assert res.error is None
    assert 4 <= len(res.rows) <= 4 + 2
    assert len(consumed) <= 4  # streaming stopped early instead of reading every document
    assert all(r.split == split_of(r.doc_id) for r in res.rows)
    assert len({r.id for r in res.rows}) == len(res.rows)


def test_collect_reports_a_failing_stream_and_keeps_partial_rows() -> None:
    def stream(config: str) -> Iterator[dict[str, str]]:
        yield {"id": "ok", "text": "\n\n".join(en_paragraph() for _ in range(30))}
        raise OSError("network down")

    res = collect(fake_source(target=50), 50, stream)
    assert res.error is not None and "network down" in res.error
    assert res.rows


def test_forced_split_overrides_hash() -> None:
    rows = [{"id": f"m{i}", "text": "\n\n".join(en_paragraph() for _ in range(30))} for i in range(5)]
    res = collect(fake_source(forced_split="test"), 5, lambda config: iter(rows))
    assert res.rows and {r.split for r in res.rows} == {"test"}


def test_markdown_escapes_and_scrambled_chinese() -> None:
    escaped = en_paragraph(12).replace("committee", "Student\\'s committee")
    (passage,) = cut_passages(escaped, "en", "md", "esc", size=(10, 900))
    assert "Student's committee" in passage and "\\" not in passage
    scrambled = "据lu透社调查，经济学家ping均预期非nong就业将zeng加，而shi业率将维持不变。" * 12
    assert cut_passages(scrambled, "zh", "txt", "spam") == []
    assert (
        clean_email("Thanks for the update.\n**** Important Notice to Recipients ****\nlegal")
        == "Thanks for the update."
    )


def test_bilingual_korean_page_is_not_korean() -> None:
    english = "The artist turns faces into boards and lines, and every viewer finds a different memory there. " * 6
    korean = "그의 작품은 조각도 아니고 회화도 아닌 그 경계상에 존재하는 그 무엇이다. " * 3
    assert not passage_ok(english + korean, "ko")
    assert passage_ok(korean * 4, "ko")


def test_stackexchange_ids_are_unique_across_sites() -> None:
    extract = _common_pile("se", "2020-12-31")

    def row(site: str) -> dict[str, Any]:
        url = f"https://{site}/questions/205"
        return {"id": "205", "created": "2015-01-01", "text": SENT * 3, "metadata": {"url": url}}

    a = extract(row("poker.meta.stackexchange.com"), None)
    b = extract(row("puzzling.meta.stackexchange.com"), None)
    assert a is not None and b is not None and a.doc_id != b.doc_id
