import json
from pathlib import Path

import pytest
from backends import drift
from common import ChunkRecord, cache_key, load_corpus
from explain_agreement import overlap, pearson
from thresholds import recommend, threshold_table


def rec(label: str, score: float, lang: str = "en") -> ChunkRecord:
    return ChunkRecord(
        name="d", label=label, lang=lang, chunk=0, line=1, tokens=100, score=score, truncated=False, seconds=1.0
    )


def synthetic() -> list[ChunkRecord]:
    human = [rec("human", s) for s in (5, 10, 20, 30, 40, 60, 5, 15, 25, 35)]
    ai = [rec("ai", s) for s in (30, 50, 70, 90)]
    return human + ai + [rec("unknown", 99)]


def test_threshold_table_rates() -> None:
    rows = {(r["lang"], r["threshold"]): r for r in threshold_table(synthetic())}
    assert rows["all", 0]["fpr"] == 1.0
    assert rows["all", 50]["fpr"] == pytest.approx(0.1)  # only the 60
    assert rows["all", 50]["detection"] == pytest.approx(0.75)
    assert rows["all", 100]["fpr"] == 0.0


def test_recommend_picks_lowest_threshold_under_limit() -> None:
    rows = threshold_table(synthetic())
    # FPR(35)=0.3 is too high, FPR(40)=0.2 passes.
    assert recommend(rows, 0.25) == 40
    assert recommend(rows, 0.10) == 45  # FPR(45)=0.1


def test_per_lang_and_missing_labels() -> None:
    rows = threshold_table([rec("human", 10, "ja"), rec("ai", 80, "en")])
    en = next(r for r in rows if r["lang"] == "en" and r["threshold"] == 0)
    assert en["fpr"] is None
    assert recommend(rows, 0.1, "en") is None
    assert recommend(rows, 0.1, "ja") == 15


def test_load_corpus_validation(tmp_path: Path) -> None:
    spec = tmp_path / "c.json"
    spec.write_text(json.dumps([{"path": "~/a.tex", "label": "human", "name": "a"}]))
    assert load_corpus(spec)[0].path == Path.home() / "a.tex"
    for bad in (
        [],
        [{"path": "a", "label": "robot", "name": "a"}],
        [{"path": "a", "label": "ai"}],
        [{"path": "a", "label": "ai", "name": "a"}, {"path": "b", "label": "ai", "name": "a"}],
    ):
        spec.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            load_corpus(spec)


def test_cache_key_tracks_mtime_target_and_model(tmp_path: Path) -> None:
    f = tmp_path / "x.tex"
    f.write_text("a")
    m = tmp_path / "model"
    base = cache_key(f, 650, m)
    assert base == cache_key(f, 650, m)
    assert base != cache_key(f, 900, m)
    assert base != cache_key(f, 650, tmp_path / "other")
    f.write_text("b")
    import os

    os.utime(f, ns=(1, 1))
    assert base != cache_key(f, 650, m)


def test_drift_and_agreement_helpers() -> None:
    d = drift([10.0, 40.0], [12.0, 30.0])
    assert d["max_abs"] == 10.0 and d["mean_abs"] == 6.0 and d["band_agreement"] == 0.5
    assert pearson([1, 2, 3], [2, 4, 6]) == pytest.approx(1.0)
    assert pearson([1, 1, 1], [1, 2, 3]) is None
    assert overlap([5, 1, 0], [4, 0, 3], 1) == 1.0
    assert overlap([5, 1, 0], [0, 3, 4], 2) == 0.5
