import hashlib
from collections.abc import Sequence
from pathlib import Path

import label
import numpy as np
import pytest
from edit_thresholds import analyse, best_split, derive, to_markdown
from schema import GeneratedRow, HumanRow, Kind, Lang, Split

TH = {"en": (0.1, 0.5), "ja": (0.2, 0.6)}


def fake_embed(texts: Sequence[str]) -> np.ndarray:
    """Text 'x:<angle>' maps to a unit vector at that angle; distance to angle 0 is 1 - cos(angle)."""
    out = []
    for t in texts:
        a = float(t.split("\n")[0].split(":")[1]) if ":" in t else 0.0
        out.append([np.cos(a), np.sin(a)])
    return np.array(out, dtype=np.float32)


def human(i: str, lang: Lang = "en") -> HumanRow:
    return HumanRow(i, "d" + i, lang, "news", "src", "2020-01-01", "cc", "h", "train")


def gen(i: str, src: str, kind: Kind, angle: float, lang: Lang = "en", gen_: str = "m") -> GeneratedRow:
    return GeneratedRow(i, src, kind, "p", gen_, lang, "news", f"x:{angle}", "train")


@pytest.mark.parametrize(
    ("d", "expected"),
    [(0.0, 0), (0.1, 0), (0.199, 0), (0.201, 1), (0.301, 2), (0.401, 3), (0.5, 3), (5.0, 3)],
)
def test_bucket_edges(d: float, expected: int) -> None:
    # taus 0.1..0.5, N=4: each bucket spans 0.1 above tau_low
    assert label.bucket_of(d, 0.1, 0.5) == expected


def test_bucket_at_taus() -> None:
    assert label.bucket_of(0.03, 0.03, 0.15) == 0
    assert label.bucket_of(0.15, 0.03, 0.15) == 3
    assert label.bucket_of(0.5, 0.03, 0.15) == 3
    assert label.bucket_of(0.0, 0.03, 0.15) == 0


def test_bucket_rejects_degenerate_taus() -> None:
    with pytest.raises(ValueError):
        label.bucket_of(0.1, 0.2, 0.2)


def test_label_rows_pinning_and_buckets() -> None:
    humans = [human("a"), human("b", "ja")]
    gens = [
        gen("e1", "a", "edit", 0.0),  # d = 0 -> bucket 0
        gen("e2", "a", "edit", 1.0),  # d = 1 - cos(1) ~ 0.46 -> bucket 3 under en taus
        gen("m1", "a", "mirror", 0.0),  # pinned despite d = 0
        gen("e3", "b", "edit", 1.0, "ja"),
    ]
    rows = {r.id: r for r in label.label_rows(humans, gens, fake_embed, TH)}
    assert (rows["a"].distance, rows["a"].bucket, rows["a"].kind, rows["a"].generator) == (0.0, 0, "human", "human")
    assert rows["e1"].bucket == 0
    assert rows["e2"].distance == pytest.approx(1 - np.cos(1.0), abs=1e-5)
    assert rows["e2"].bucket == 3
    assert rows["m1"].bucket == 3 and rows["m1"].distance == pytest.approx(0.0, abs=1e-5)
    assert rows["e3"].bucket == 2  # (0.46-0.2)/0.4=0.65 -> 2


def test_unknown_source_fails() -> None:
    with pytest.raises(KeyError):
        label.label_rows([human("a")], [gen("e", "zzz", "edit", 0.1)], fake_embed, TH)


def test_stats_shape() -> None:
    rows = label.label_rows(
        [human("a")], [gen("e", "a", "edit", 1.0, gen_="g1"), gen("m", "a", "mirror", 1.0, gen_="g1")], fake_embed, TH
    )
    s = label.bucket_stats(rows)
    assert s["en"]["human"]["human"] == [1, 0, 0, 0]
    assert s["en"]["g1"]["edit"] == [0, 0, 0, 1]
    assert s["en"]["g1"]["mirror"] == [0, 0, 0, 1]


def test_cache_reuses_embeddings(tmp_path: Path) -> None:
    calls: list[int] = []

    def counting(texts: Sequence[str]) -> np.ndarray:
        calls.append(len(texts))
        return fake_embed(texts)

    f = tmp_path / "c.npz"
    texts = ["x:0.1", "x:0.2", "x:0.1"]
    a = label.CachedEmbedder(counting, f)(texts)
    b = label.CachedEmbedder(counting, f)(texts)
    assert calls == [2]  # duplicate deduped, second run fully cached
    assert np.allclose(a, b) and np.allclose(a[0], a[2])


def test_text_key_stable() -> None:
    assert label.text_key("a") == label.text_key("a") != label.text_key("b")
    assert len(hashlib.sha1(b"").hexdigest()) == len(label.text_key("a"))


def test_derive_on_synthetic_distributions() -> None:
    rng = np.random.default_rng(0)
    light = rng.normal(0.02, 0.005, 200)
    heavy = rng.normal(0.15, 0.03, 200)
    mirror = rng.normal(0.35, 0.05, 200)
    edits = np.concatenate([light, heavy])
    r = derive(edits.tolist(), light.tolist(), mirror.tolist(), heavy.tolist())
    assert r["tau_high"] == pytest.approx(np.quantile(edits, 0.95))
    assert r["tau_low"] == pytest.approx(np.quantile(light, 0.9))
    ref = r["mirror_sep_threshold"]
    acc = r["mirror_sep_acc"]
    assert ref is not None and 0.15 < ref < 0.35 and acc is not None and acc > 0.95
    assert r["tau_high"] < ref  # the old cut sat in the gap above the edits
    assert derive(edits.tolist(), light.tolist(), tau_high_q=0.5)["tau_high"] == pytest.approx(np.quantile(edits, 0.5))
    res: dict[str, dict[str, object]] = {
        "en": {**r, "edit_buckets": [1, 2, 3, 4], "n": {"mirror": 1}, "quantiles": {"mirror": [0.0]}}
    }
    assert "[1, 2, 3, 4]" in to_markdown(res)


def test_best_split_and_overlap_error() -> None:
    t, acc = best_split([0.1, 0.2], [0.8, 0.9])
    assert 0.2 < t <= 0.8 and acc == 1.0
    with pytest.raises(ValueError):
        derive([0.1, 0.12], [0.2, 0.3])


def test_analyse_names_the_missing_group() -> None:
    humans = [human("a")]
    gens = [gen("m1", "a", "mirror", 1.5), gen("e1", "a", "edit", 0.3)]  # prompt "p" is not a light category
    with pytest.raises(ValueError, match="en: no light-edit rows"):
        analyse(humans, gens, fake_embed, heavy={"x"}, light={"y"})


def many_edits(n: int, split: Split = "train", angle: float = 0.3) -> list[GeneratedRow]:
    out = []
    for i in range(n):
        a = angle * (i + 1) / n
        out.append(
            GeneratedRow(
                f"e{split}{i}", "a", "edit", "light" if i < n // 2 else "heavy", "m", "en", "news", f"x:{a}", split
            )
        )
    return out


def test_analyse_refuses_small_input_unless_allowed() -> None:
    gens = many_edits(20)
    with pytest.raises(ValueError, match="--allow-small"):
        analyse([human("a")], gens, fake_embed, heavy={"heavy"}, light={"light"})
    assert "en" in analyse([human("a")], gens, fake_embed, {"heavy"}, {"light"}, min_edits=0)


def test_analyse_uses_train_split_only_and_spreads_edits() -> None:
    train = many_edits(200)
    val = many_edits(200, "val", angle=2.0)  # far larger distances: must not move the thresholds
    only_train = analyse([human("a")], train, fake_embed, {"heavy"}, {"light"})
    both = analyse([human("a")], train + val, fake_embed, {"heavy"}, {"light"})
    assert only_train["en"]["tau_high"] == both["en"]["tau_high"]
    hist = only_train["en"]["edit_buckets"]
    assert isinstance(hist, list) and sum(hist) == 200 and hist[0] < 200 and hist[3] > 0


def test_label_canonicalises_every_row_and_carries_prompt_id() -> None:
    h = HumanRow("a", "da", "en", "news", "s", "2020-01-01", "cc", "x:0.0\n\nSecond  line", "train")
    g = GeneratedRow("e", "a", "edit", "grammar_fix-1", "m", "en", "news", "**x:1.0**\n\n\nSecond   line", "train")
    rows = {r.id: r for r in label.label_rows([h], [g], fake_embed, TH)}
    assert rows["a"].text == "x:0.0\nSecond line" and rows["a"].prompt_id == ""
    assert rows["e"].text == "x:1.0\nSecond line" and rows["e"].prompt_id == "grammar_fix-1"


def test_non_finite_embeddings_stop_the_run() -> None:
    def nan_embed(texts: Sequence[str]) -> np.ndarray:
        v = fake_embed(texts)
        v[0, 0] = np.nan
        return v

    with pytest.raises(ValueError, match="non-finite"):
        label.distances([human("a")], [gen("e", "a", "edit", 0.1)], nan_embed)


def test_stats_path_follows_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import dataclasses
    import json
    import sys

    import pyarrow as pa
    import pyarrow.parquet as pq

    pq.write_table(pa.Table.from_pylist([dataclasses.asdict(human("a"))]), tmp_path / "h.parquet")
    pq.write_table(pa.Table.from_pylist([dataclasses.asdict(gen("e", "a", "edit", 1.0))]), tmp_path / "g.parquet")
    (tmp_path / "t.json").write_text(json.dumps({"en": {"tau_low": 0.1, "tau_high": 0.5}}))
    monkeypatch.setattr(label, "make_qwen_embedder", lambda batch_size: fake_embed)
    monkeypatch.setattr(
        sys, "argv", ["label", "--data-dir", str(tmp_path), "--human", str(tmp_path / "h.parquet"),
                      "--generated", str(tmp_path / "g.parquet"), "--thresholds", str(tmp_path / "t.json"),
                      "--out", str(tmp_path / "sub" / "labeled40.parquet")],
    )  # fmt: skip
    label.main()
    assert (tmp_path / "sub" / "labeled40.stats.json").exists()
    assert not (tmp_path / "sub" / "labeled.stats.json").exists()
    assert pq.read_table(tmp_path / "sub" / "labeled40.parquet").column_names.count("prompt_id") == 1


@pytest.mark.parametrize(
    ("cuda", "cap", "mps", "want"),
    [(True, (8, 0), False, ("cuda", "bfloat16")), (True, (7, 5), False, ("cuda", "float32")),
     (False, (0, 0), True, ("mps", "float16")), (False, (0, 0), False, ("cpu", "float32"))],
)  # fmt: skip
def test_dtype_policy(
    monkeypatch: pytest.MonkeyPatch, cuda: bool, cap: tuple[int, int], mps: bool, want: tuple[str, str]
) -> None:
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: cuda)
    monkeypatch.setattr(torch.cuda, "get_device_capability", lambda *a: cap)
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: mps)
    device, dtype = label._default_device()
    assert (device, str(dtype).removeprefix("torch.")) == want


def test_nan_embeddings_are_never_cached(tmp_path: Path) -> None:
    def bad(texts: Sequence[str]) -> np.ndarray:
        return np.full((len(texts), 2), np.nan, dtype=np.float32)

    cache = tmp_path / "e.npz"
    with pytest.raises(ValueError, match="non-finite"):
        label.CachedEmbedder(bad, cache)(["a", "b"])
    assert not cache.exists()
