from ai_text_score.explain import explain, sentence_spans
from ai_text_score.types import ModelScore, SentenceSignal


class FakeScorer:
    """Score = 10 per "AI" marker in the text; prefix scores follow the same rule."""

    def __init__(self, truncated: bool = False) -> None:
        self.truncated = truncated
        self.calls: list[str] = []

    def score(self, text: str) -> ModelScore:
        self.calls.append(text)
        return ModelScore(10.0 * text.count("AI"), self.truncated)

    def count_tokens(self, text: str) -> int:
        return len(text)

    def prefix_scores(self, text: str, ends: list[int]) -> list[float]:
        return [10.0 * text[:e].count("AI") for e in ends]


def run(scorer: FakeScorer, text: str, top_k: int = 3) -> list[SentenceSignal]:
    return explain(scorer, text, scorer.score(text), top_k=top_k)


def texts(text: str) -> list[str]:
    return [s.text for s in sentence_spans(text)]


def test_ja_spans_cut_by_offset() -> None:
    text = "最初の文です。次の文！ 最後は句点なし"
    spans = sentence_spans(text)
    assert [s.text for s in spans] == ["最初の文です。", "次の文！", "最後は句点なし"]
    assert all(text[s.start : s.end] == s.text for s in spans)


def test_en_spans_keep_decimals_and_abbreviations() -> None:
    text = "The score was 3.5 points, e.g. a low one. then it rose. Dr. Smith agreed! Done."
    assert texts(text) == [
        "The score was 3.5 points, e.g. a low one.",
        "then it rose.",
        "Dr. Smith agreed!",
        "Done.",
    ]


def test_newline_is_a_boundary() -> None:
    assert texts("no period here\nsecond one.") == ["no period here", "second one."]


def test_single_sentence_is_empty() -> None:
    assert run(FakeScorer(), "Only one sentence AI.") == []


def test_truncated_chunk_is_skipped() -> None:
    assert run(FakeScorer(truncated=True), "AI one. AI two.") == []


def test_occlusion_cuts_without_inserting_spaces() -> None:
    scorer = FakeScorer()
    run(scorer, "あAI。いい。うう。")
    assert scorer.calls[1:] == ["いい。うう。", "あAI。うう。", "あAI。いい。"]


def test_union_of_top_k_positive_only_in_order() -> None:
    text = "plain. AI AI one. plain two. AI three. plain four."
    out = run(FakeScorer(), text, top_k=1)
    assert [s.sentence.text for s in out] == ["AI AI one."]
    sig = out[0]
    assert sig.occlusion_delta == 20.0
    assert sig.prefix_delta == 20.0 and sig.prefix_score == 20.0

    out = run(FakeScorer(), text, top_k=2)
    assert [s.sentence.text for s in out] == ["AI AI one.", "AI three."]


class OffsetScorer(FakeScorer):
    """A model whose empty prefix (BOS only) already scores 48, as the real detector does."""

    def prefix_scores(self, text: str, ends: list[int]) -> list[float]:
        return [48.0 + s for s in super().prefix_scores(text, ends)]


def test_first_sentence_delta_is_measured_from_the_empty_prefix() -> None:
    out = run(OffsetScorer(), "AI AI AI AI one. plain.")
    assert out[0].prefix_score == 88.0
    assert out[0].prefix_delta == 40.0


def test_spans_for_other_scripts() -> None:
    assert texts("这是第一句。这是第二句！") == ["这是第一句。", "这是第二句！"]
    assert texts("첫 번째 문장입니다. 두 번째 문장입니다.") == ["첫 번째 문장입니다.", "두 번째 문장입니다."]
    assert texts("Première phrase ici. Deuxième phrase là.") == ["Première phrase ici.", "Deuxième phrase là."]
