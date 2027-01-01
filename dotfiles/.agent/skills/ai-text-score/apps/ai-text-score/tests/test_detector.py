from pathlib import Path
from typing import Any, cast

import pytest
import torch
from peft import LoraConfig, get_peft_model
from tokenizers import Regex, Tokenizer, models, pre_tokenizers
from transformers import LlamaConfig, LlamaForSequenceClassification, PreTrainedTokenizerFast

from ai_text_score import detector as detector_mod
from ai_text_score.detector import EditLensDetector, NormedLinear, save_layout
from ai_text_score.device import Backend
from ai_text_score.types import ModelAccessError

CPU = Backend("cpu", torch.float32)
N = 4


def make_tokenizer() -> Any:
    vocab = {"<pad>": 0, "<unk>": 1} | {chr(c): c - 30 for c in range(32, 127)}
    tk = Tokenizer(models.WordLevel(vocab, unk_token="<unk>"))
    tk.pre_tokenizer = pre_tokenizers.Split(Regex("."), "isolated")
    # transformers ships incomplete type hints; the casts keep the rest of the test strictly typed.
    return cast(Any, PreTrainedTokenizerFast)(tokenizer_object=tk, pad_token="<pad>", unk_token="<unk>")


def make_model(vocab_size: int) -> Any:
    torch.manual_seed(0)
    cfg = cast(Any, LlamaConfig)(
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=4,
        vocab_size=vocab_size,
        num_labels=N,
        pad_token_id=0,
        max_position_embeddings=512,
    )
    model = cast(Any, LlamaForSequenceClassification)(cfg)
    model.score = NormedLinear(32, N, torch.float32)
    return model


@pytest.fixture
def detector() -> EditLensDetector:
    tok = make_tokenizer()
    model = make_model(len(tok))
    return EditLensDetector(model, tok, model.score, "cpu", N)


TEXT = "This is a Test.\nSecond line, with 3.5 numbers! And more words here."


def test_score_in_range(detector: EditLensDetector) -> None:
    result = detector.score(TEXT)
    assert 0 <= result.score <= 100
    assert not result.truncated


def test_prefix_at_final_end_matches_score(detector: EditLensDetector) -> None:
    prefix = detector.prefix_scores(TEXT, [10, len(TEXT)])
    assert len(prefix) == 2
    assert prefix[-1] == pytest.approx(detector.score(TEXT).score, abs=1e-3)
    assert prefix[0] == pytest.approx(detector.score(TEXT[:10]).score, abs=1e-3)


def test_truncated_flag(detector: EditLensDetector) -> None:
    detector.max_length = 20
    assert detector.score(TEXT).truncated
    assert not detector.score("short").truncated


def test_count_tokens_counts_model_tokens(detector: EditLensDetector) -> None:
    assert detector.count_tokens("abc") == 3


def test_merged_layout_round_trips_through_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tok = make_tokenizer()
    model = make_model(len(tok))
    cfg = LoraConfig(r=2, target_modules=["q_proj", "v_proj"], modules_to_save=["score"])
    peft = get_peft_model(model, cfg)
    with torch.no_grad():
        for p in peft.parameters():  # make the adapter non-trivial so the merge matters
            p.add_(0.05)
    merged: Any = peft.merge_and_unload()
    want = EditLensDetector(merged, tok, merged.score, "cpu", N).score(TEXT).score

    save_layout(merged, tok, N, tmp_path / "repo")
    monkeypatch.setattr(detector_mod, "select_backend", lambda: CPU)
    loaded = EditLensDetector.load(tmp_path / "repo")
    assert loaded.score(TEXT).score == pytest.approx(want, abs=1e-4)
    assert loaded.prefix_scores(TEXT, [len(TEXT)])[0] == pytest.approx(want, abs=1e-3)


def test_inaccessible_model_raises_access_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def gated(*_args: object, **_kwargs: object) -> str:
        raise OSError("401 Client Error: access to model is restricted")

    monkeypatch.setattr(detector_mod, "hf_hub_download", gated)
    with pytest.raises(ModelAccessError, match="hf auth login"):
        EditLensDetector.load("someone/gated-model", CPU)


def test_input_exactly_at_the_limit_is_not_truncated(detector: EditLensDetector) -> None:
    detector.max_length = detector.count_tokens(TEXT)
    assert not detector.score(TEXT).truncated
    detector.max_length -= 1
    assert detector.score(TEXT).truncated


def test_normalisation_keeps_character_offsets() -> None:
    text = "İstanbul\nRAG ÉCOLE"
    assert len(detector_mod._normalise(text)) == len(text)
