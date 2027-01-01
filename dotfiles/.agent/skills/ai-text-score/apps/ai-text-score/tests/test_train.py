import json
import random
from pathlib import Path
from typing import Any, cast

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import torch
import train as T
from safetensors.torch import load_file
from tokenizers import Regex, Tokenizer, models, pre_tokenizers
from transformers import LlamaConfig, LlamaForSequenceClassification, PreTrainedTokenizerFast

from ai_text_score.detector import EditLensDetector, NormedLinear, _normalise, save_layout
from ai_text_score.device import Backend

CPU = Backend("cpu", torch.float32)


def make_tokenizer() -> Any:
    vocab = {"<pad>": 0, "<unk>": 1} | {chr(c): c - 30 for c in range(32, 127)}
    tk = Tokenizer(models.WordLevel(vocab, unk_token="<unk>"))
    tk.pre_tokenizer = pre_tokenizers.Split(Regex("."), "isolated")
    return cast(Any, PreTrainedTokenizerFast)(tokenizer_object=tk, pad_token="<pad>", unk_token="<unk>")


def tiny_base(dest: Path, with_head: bool) -> Path:
    """A random Llama-shaped checkpoint; with_head makes it look like the published EditLens model (candidate A)."""
    torch.manual_seed(1)
    tok = make_tokenizer()
    cfg = cast(Any, LlamaConfig)(
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=4,
        vocab_size=len(tok),
        num_labels=4,
        pad_token_id=0,
        max_position_embeddings=512,
    )
    model = cast(Any, LlamaForSequenceClassification)(cfg)
    if with_head:
        model.score = NormedLinear(32, 4, torch.float32)
        torch.nn.init.normal_(model.score.linear.weight)
        save_layout(model, tok, 4, dest)
    else:
        model.save_pretrained(dest)
        tok.save_pretrained(dest)
    return dest


def write_parquet(path: Path, n: int = 96) -> None:
    rng = random.Random(0)
    rows: list[dict[str, Any]] = []
    for i in range(n):
        b = i % 4
        text = ("abcd"[b] * rng.randint(8, 40) + "\nQ").upper() if i % 2 else "abcd"[b] * rng.randint(8, 40)
        split = "test" if i % 8 == 7 else "val" if i % 8 == 6 else "train"
        rows.append(
            dict(
                id=str(i), text=text, lang="en" if i % 3 else "ja", domain="news", generator="g" if i % 5 else "h",
                prompt_id="grammar_fix-1", kind="edit", distance=0.1 * b, bucket=b, split=split,
            )
        )  # fmt: skip
    pq.write_table(pa.Table.from_pylist(rows), path)


def args_for(tmp_path: Path, base: Path, *extra: str) -> Any:
    return T.parse_args(
        ["--data", str(tmp_path / "l.parquet"), "--out", str(tmp_path / "out"), "--base", str(base),
         "--device", "cpu", "--save-dtype", "float32", "--batch", "4", "--grad-accum", "2", "--lr", "3e-3",
         "--max-length", "64", "--eval-every", "10", "--log-every", "5", *extra]
    )  # fmt: skip


def test_encode_uses_app_normalisation() -> None:
    tok = make_tokenizer()
    rows = [{"text": "Hello\nWORLD İ", "bucket": 2, **dict.fromkeys(T.SLICES, "x")}]
    ex = T.encode(rows, tok, 64)[0]
    assert ex.ids == tok(_normalise("Hello\nWORLD İ"))["input_ids"]
    assert ex.ids != tok("Hello\nWORLD İ")["input_ids"]
    assert len(T.encode([{**rows[0], "text": "a" * 100}], tok, 16)[0].ids) == 16


def test_encode_rejects_bad_bucket() -> None:
    with pytest.raises(ValueError):
        T.encode([{"text": "a", "bucket": 4, **dict.fromkeys(T.SLICES, "x")}], make_tokenizer(), 8)


def test_length_grouped_batches_cover_every_row_once() -> None:
    rng = random.Random(0)
    lengths = [rng.randint(1, 500) for _ in range(237)]
    batches = T.length_grouped_batches(lengths, 8, random.Random(1), mega=4)
    assert sorted(i for b in batches for i in b) == list(range(237))
    assert all(len(b) <= 8 for b in batches)
    first = max(lengths[i] for i in batches[0])
    assert first == max(lengths)
    # inside a window batches are length-sorted, so padding is far below random batching
    spread = sum(max(lengths[i] for i in b) - min(lengths[i] for i in b) for b in batches) / len(batches)
    assert spread < 250


def test_metrics_and_class_weights() -> None:
    labels = torch.tensor([0, 1, 2, 3])
    perfect = torch.eye(4) * 50
    m = T.metrics_from_logits(perfect, labels)
    assert m["acc"] == 1.0
    assert m["macro_f1"] == 1.0
    assert m["mae"] < 1e-3
    w = T.class_weights([0, 0, 0, 1])
    assert w[1] > w[0]
    assert w[2] == 1.0


def test_train_b_saves_layout_the_app_loads(tmp_path: Path) -> None:
    write_parquet(tmp_path / "l.parquet")
    base = tiny_base(tmp_path / "base", with_head=False)
    args = args_for(tmp_path, base, "--epochs", "6", "--class-weights")
    result = T.train(args)
    hist = result["history"]
    assert hist[-1]["loss"] < hist[0]["loss"]
    assert result["steps"] > 0
    assert sum(result["bucket_counts_train"]) == 72
    out = tmp_path / "out"
    assert json.loads((out / "meta.json").read_text()) == {"n_buckets": 4}
    assert (out / "head.safetensors").exists()
    assert not any("lora" in k for k in load_file(str(out / "model.safetensors")))
    det = EditLensDetector.load(out, CPU)
    assert 0 <= det.score("aaaa bbbb").score <= 100
    test = T.final_test(out, args, T.pick_precision("cpu"))
    assert set(test["slices"]) == set(T.SLICES)
    assert set(test["slices"]["lang"]) == {"en", "ja"}


def test_train_learns_the_task(tmp_path: Path) -> None:
    write_parquet(tmp_path / "l.parquet", n=160)
    args = args_for(tmp_path, tiny_base(tmp_path / "base", with_head=False), "--epochs", "10", "--eval-every", "0")
    result = T.train(args)
    first = result["history"][0]["train_loss"]
    assert first > 0
    final = T.final_test(tmp_path / "out", args, T.pick_precision("cpu"))["overall"]
    assert final["loss"] < 1.2  # ln 4 = 1.386 for an untrained head


def test_candidate_a_starts_from_published_head(tmp_path: Path) -> None:
    write_parquet(tmp_path / "l.parquet")
    base = tiny_base(tmp_path / "base", with_head=True)
    published = load_file(str(base / "head.safetensors"))
    prec = T.pick_precision("cpu")
    model, _ = T.build_model(str(base), True, prec, 4, 8, 0.0)
    assert torch.equal(model.base_model.model.score.linear.weight, published["linear.weight"])
    fresh, _ = T.build_model(str(base), False, prec, 4, 8, 0.0)
    assert not torch.equal(fresh.base_model.model.score.linear.weight, published["linear.weight"])
    trainable = {n for n, p in model.named_parameters() if p.requires_grad}
    assert trainable and all("lora_" in n or ".score." in n for n in trainable)
    # the whole A path end to end
    args = args_for(tmp_path, base, "--resume-head", "--max-steps", "3", "--eval-every", "0")
    T.train(args)
    assert 0 <= EditLensDetector.load(tmp_path / "out", CPU).score("abc").score <= 100


@pytest.mark.parametrize("text", ["a\n\nb", "a  b", "a\n\n\nb"])
def test_encode_refuses_non_canonical_text(text: str) -> None:
    with pytest.raises(ValueError, match="not canonical"):
        T.encode([{"text": text, "bucket": 0, **dict.fromkeys(T.SLICES, "x")}], make_tokenizer(), 32)


def test_class_weights_are_capped() -> None:
    w = T.class_weights([0] * 1000 + [1], max_weight=5.0)
    assert w[1] == 5.0 and w[0] < 1.0
    assert T.class_weights([0] * 1000 + [1], max_weight=1000.0)[1] > 5.0


def test_read_rows_excludes_generators_and_derives_prompt_split(tmp_path: Path) -> None:
    from prompts import PROMPTS, prompt_split

    held_out = next(x.prompt_id for x in PROMPTS if prompt_split(x.prompt_id) == "test")
    rows = [
        dict(id="a", text="x", lang="en", domain="news", generator="human", prompt_id="", kind="human",
             distance=0.0, bucket=0, split="train"),
        dict(id="b", text="x", lang="en", domain="news", generator="phi", prompt_id=held_out, kind="edit",
             distance=0.2, bucket=1, split="train"),
        dict(id="c", text="x", lang="en", domain="news", generator="qwen", prompt_id="grammar_fix-1", kind="edit",
             distance=0.2, bucket=1, split="train"),
    ]  # fmt: skip
    f = tmp_path / "l.parquet"
    pq.write_table(pa.Table.from_pylist(rows), f)
    got = {r["generator"]: r for r in T.read_rows(f, "train", ["phi"])}
    assert set(got) == {"human", "qwen"}  # excluded generators never reach training
    assert got["human"]["prompt_split"] == "none"
    assert {r["generator"] for r in T.read_rows(f, "train")} == {"human", "phi", "qwen"}  # eval still sees them
    assert next(r for r in T.read_rows(f, "train") if r["generator"] == "phi")["prompt_split"] == "test"
