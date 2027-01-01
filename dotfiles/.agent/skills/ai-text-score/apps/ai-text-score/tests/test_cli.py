import json
from pathlib import Path

import pytest

from ai_text_score import cli, rules
from ai_text_score.types import Chunk, ModelAccessError, ModelScore, RuleHit

AI_MARK = "期待されます"


class FakeScorer:
    """Scores a text by how many times it contains AI_MARK, so attribution has a known answer."""

    def score(self, text: str) -> ModelScore:
        return ModelScore(score=min(100.0, 10.0 + 45.0 * text.count(AI_MARK)), truncated=False)

    def count_tokens(self, text: str) -> int:
        return len(text)

    def prefix_scores(self, text: str, ends: list[int]) -> list[float]:
        return [self.score(text[:e]).score for e in ends]


DRAFT = (
    "# 報告\n\n"
    "検索部分の評価では社内 FAQ 1,200 件を使い、BM25 の Recall@10 は 0.61 でした。"
    "埋め込み検索に替えると 0.78 になり、固有名詞を含む質問では BM25 が勝つことが多くありました。\n\n"
    "生成部分の評価は今後の課題です。この知見は大いに役立つことが期待されます。"
    "今後の開発にも大いに貢献することが期待されます。評価データの更新も検討しています。\n"
)


def run(tmp_path: Path, capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str]:
    src = tmp_path / "draft.md"
    src.write_text(DRAFT)
    code = cli.main([str(src), "--per-paragraph", "--no-rules", *args], load_scorer=FakeScorer)
    return code, capsys.readouterr().out


def test_high_paragraph_lists_the_sentences_that_raise_the_score(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run(tmp_path, capsys)
    assert code == 0
    assert "high=1" in out
    suspects = out.split("Sentences pushing the score up")[1]
    assert "大いに役立つことが期待されます" in suspects
    assert "評価データの更新" not in suspects


def test_json_report_carries_scores_bands_and_suspects(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out_json = tmp_path / "r.json"
    run(tmp_path, capsys, "--json", str(out_json))
    data = json.loads(out_json.read_text())
    bands = [c["band"] for c in data["chunks"]]
    assert bands == ["low", "high"]
    assert data["chunks"][1]["suspects"]


def test_no_explain_skips_attribution(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _, out = run(tmp_path, capsys, "--no-explain")
    assert "Sentences pushing the score up" not in out


def test_model_access_error_exits_2_with_its_message(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def denied() -> FakeScorer:
        raise ModelAccessError("accept the terms at https://huggingface.co/pangram/editlens_Llama-3.2-3B")

    src = tmp_path / "draft.md"
    src.write_text(DRAFT)
    assert cli.main([str(src), "--no-rules"], load_scorer=denied) == 2
    assert "accept the terms" in capsys.readouterr().err


def test_text_without_prose_exits_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "empty.md"
    src.write_text("# title\n\nshort.\n")
    assert cli.main([str(src), "--no-rules"], load_scorer=FakeScorer) == 1


def test_english_draft_is_scored_and_explained(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "draft.md"
    src.write_text(
        "We measured recall on 1,200 support questions and BM25 reached 0.61 before we switched retrievers.\n\n"
        f"These findings are {AI_MARK} for the field. The results are also {AI_MARK} for future work. "
        "We plan to refresh the evaluation set next quarter.\n"
    )
    assert cli.main([str(src), "--per-paragraph", "--no-rules"], load_scorer=FakeScorer) == 0
    out = capsys.readouterr().out
    assert " en " in out
    suspects = out.split("Sentences pushing the score up")[1]
    assert "These findings are" in suspects
    assert "refresh the evaluation set" not in suspects


def test_failing_rule_tool_warns_and_still_scores(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(chunks: object) -> dict[int, list[object]]:
        raise rules.RuleToolError("lint crashed")

    monkeypatch.setattr(rules, "japanese_hits", broken)
    src = tmp_path / "draft.md"
    src.write_text(DRAFT)
    assert cli.main([str(src), "--per-paragraph"], load_scorer=FakeScorer) == 0
    captured = capsys.readouterr()
    assert "ja rule hints skipped: lint crashed" in captured.err
    assert "high=1" in captured.out


def test_english_paragraph_inside_japanese_chunk_gets_english_rule_hints(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def english(chunks: list[Chunk]) -> dict[int, list[RuleHit]]:
        seen.extend(c.text for c in chunks)
        return {}

    monkeypatch.setattr(rules, "english_hits", english)
    monkeypatch.setattr(rules, "japanese_hits", lambda chunks: {})
    src = tmp_path / "mixed.md"
    quote = "This English quotation is long enough to count as prose and sits inside the Japanese report text."
    src.write_text(DRAFT + "\n" + quote + "\n")
    assert cli.main([str(src)], load_scorer=FakeScorer) == 0
    assert seen == [quote]


def test_non_utf8_stdin_exits_1(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    class BadStdin:
        def read(self) -> str:
            raise UnicodeDecodeError("utf-8", b"\x82", 0, 1, "invalid start byte")

    monkeypatch.setattr("sys.stdin", BadStdin())
    assert cli.main(["-", "--no-rules"], load_scorer=FakeScorer) == 1
    assert "stdin is not UTF-8" in capsys.readouterr().err
