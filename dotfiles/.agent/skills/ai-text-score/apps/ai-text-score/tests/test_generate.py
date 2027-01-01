import argparse
import random
from collections import Counter
from pathlib import Path

import generate as g
import prompts as p
import pytest
from schema import HumanRow, canonical_text


def test_bank_size_categories_and_unique_ids() -> None:
    assert 55 <= len(p.PROMPTS) <= 70
    assert len({x.prompt_id for x in p.PROMPTS}) == len(p.PROMPTS)
    cats = Counter(x.category for x in p.PROMPTS)
    assert len(cats) >= 12
    for x in p.PROMPTS:
        assert "original language" in x.instruction
        assert "Return only the edited text" in x.instruction


def test_prompt_split_is_deterministic_and_covers_every_category() -> None:
    first = {x.prompt_id: p.prompt_split(x.prompt_id) for x in p.PROMPTS}
    assert first == {x.prompt_id: p.prompt_split(x.prompt_id) for x in p.PROMPTS}
    test_share = sum(v == "test" for v in first.values()) / len(first)
    assert 0.08 <= test_share <= 0.25
    train_cats = {x.category for x in p.PROMPTS if first[x.prompt_id] == "train"}
    assert train_cats == {x.category for x in p.PROMPTS}


def test_test_prompts_only_reach_test_passages() -> None:
    test_ids = {x.prompt_id for x in p.PROMPTS if p.prompt_split(x.prompt_id) == "test"}
    for split in ("train", "val"):
        assert not test_ids & {x.prompt_id for x in p.prompts_for(split)}
    assert test_ids <= {x.prompt_id for x in p.prompts_for("test")}
    rng = random.Random(0)
    for _ in range(50):
        assert not test_ids & {x.prompt_id for x in g.pick_prompts("train", 5, rng)}


def test_pick_prompts_distinct_and_capped() -> None:
    picked = g.pick_prompts("test", 3, random.Random(1))
    assert len({x.prompt_id for x in picked}) == 3
    assert len(g.pick_prompts("test", 10_000, random.Random(1))) == len(p.PROMPTS)


def test_mirror_write_prompt_never_contains_the_passage() -> None:
    text = "SECRET-ORIGINAL-SENTENCE"
    assert text in p.describe_message(text)
    msg = p.write_message("A short news item about a bridge.", "ja", len(text))
    assert text not in msg and "Japanese" in msg and f"{len(text)} characters" in msg
    assert "words" in p.write_message("d", "en", 500)


@pytest.mark.parametrize(
    ("raw", "source", "want"),
    [
        ("<think>reasoning</think>\nThe fixed text.", "x", "The fixed text."),
        ("Here is the edited text:\n\nThe fixed text.", "x", "The fixed text."),
        ("Sure! Here's a polished version:\n\nThe fixed text.", "x", "The fixed text."),
        ("以下は修正後の文章です：\n\n直した文章です。", "x", "直した文章です。"),
        ("```text\nThe fixed text.\n```", "x", "The fixed text."),
        ('"The fixed text."', "x", "The fixed text."),
        ("「直した文章です。」", "x", "直した文章です。"),
        ("The fixed text.\n\nNote: I changed the tone.", "x", "The fixed text."),
        ('"Quoted" source stays.', '"Quoted" source.', '"Quoted" source stays.'),
        ("Plain text.", "x", "Plain text."),
    ],
)
def test_clean_output(raw: str, source: str, want: str) -> None:
    assert g.clean_output(raw, source) == want


def test_clean_output_keeps_a_colon_line_that_is_in_the_source() -> None:
    source = "Here is the plan:\nStep one."
    assert g.clean_output("Here is the plan:\nStep one, done.", source).startswith("Here is the plan")


def en(n: int = 40) -> str:
    return " ".join(["the cat is on the mat and it was not at home"] * (n // 10))


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "empty"),
        ("   \n", "empty"),
        ("I'm sorry, but I can't help with that.", "refusal"),
        ("申し訳ありませんが、お手伝いできません。", "refusal"),
        (en(), "identical"),
        ("the cat is on the mat and it was not", "length_ratio"),
        (en() * 4, "length_ratio"),
        ("これは日本語の文章であり、元の言語とは異なります。" * 10, "wrong_language"),
        (en().replace("cat", "dog"), None),
    ],
)
def test_check_output_reasons(text: str, reason: str | None) -> None:
    assert g.check_output(text, en(), "en") == reason


def test_identical_ignores_whitespace_differences() -> None:
    assert g.check_output("  " + en().replace(" ", "  ") + "\n", en(), "en") == "identical"


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("The committee met on Tuesday and it was decided that the plan would not be changed.", "en"),
        ("委員会は火曜日に開かれ、計画を変更しないことが決まりました。", "ja"),
        ("委员会于周二召开会议,并决定不更改该计划。", "zh"),
        ("위원회는 화요일에 열렸고 계획을 변경하지 않기로 결정했습니다.", "ko"),
        ("Der Ausschuss trat am Dienstag zusammen.", "other"),
    ],
)
def test_lang_of(text: str, lang: str) -> None:
    assert g.lang_of(text) == lang


def test_lang_of_matches_the_project_implementation() -> None:
    from ai_text_score.extract import lang_of

    for t in [
        "The cat is on the mat and it was not at home.",
        "委員会は開かれました。",
        "委员会召开会议。",
        "위원회는 열렸다.",
    ]:
        assert g.lang_of(t) == lang_of(t)


def test_length_helpers() -> None:
    assert g.max_tokens_for("a" * 400, "en") > 250
    assert g.fits("a" * 400, "en", 4096)
    assert not g.fits("a" * 20_000, "en", 4096)


def test_build_edit_jobs_respects_pairing_and_length() -> None:
    def row(i: str, split: str, text: str = "The cat is on the mat and it was not at home today.") -> HumanRow:
        return HumanRow(i, i, "en", "news", "s", "2020-01-01", "cc", text, split)  # type: ignore[arg-type]

    rows = [row("a", "train"), row("b", "test"), row("c", "val"), row("long", "train", "word " * 5000)]
    jobs = g.build_edit_jobs(rows, 5, 4096, 0)
    held_out = {x.prompt_id for x in p.PROMPTS if p.prompt_split(x.prompt_id) == "test"}
    assert {j.row.id for j in jobs} == {"a", "b", "c"}
    assert not any(j.prompt_id in held_out for j in jobs if j.row.split != "test")
    assert all(j.row.text in j.message for j in jobs)


# --- canonical form -------------------------------------------------------------------------------------------


def test_canonical_text_removes_model_formatting() -> None:
    raw = (
        "## Heading\n\n**Bold** start  with *emphasis*.\n\n- first item \n2. second\t\tone\n```\ncode\n```\n---\nEnd.  "
    )
    assert canonical_text(raw) == "Heading\nBold start with emphasis.\nfirst item\nsecond one\ncode\nEnd."
    assert canonical_text("snake_case_name and 2 * 3 stay") == "snake_case_name and 2 * 3 stay"
    assert canonical_text("日本語の段落。\n\n　次の段落。") == "日本語の段落。\n次の段落。"


def test_canonical_text_is_idempotent_and_has_no_blank_lines() -> None:
    once = canonical_text("a\n\n\nb   c\n \n")
    assert once == "a\nb c" and canonical_text(once) == once
    assert "\n\n" not in once and "  " not in once


def test_clean_output_canonicalises() -> None:
    assert g.clean_output("**Title**\n\nPara one.  \n\nPara two.", "x") == "Title\nPara one.\nPara two."


# --- reject rules ---------------------------------------------------------------------------------------------


def test_length_floor_depends_on_category() -> None:
    src = en(100)
    half = " ".join(src.split()[:50])  # ratio ~0.5
    assert g.check_output(half, src, "en", "paraphrase-1") == "length_ratio"
    assert g.check_output(half, src, "en", "concision-1") is None
    assert g.check_output(half, src, "en") == "length_ratio"


def test_one_paragraph_needs_other_paragraphs_verbatim() -> None:
    paras = [f"Paragraph {c} says the cat is on the mat and it was not at home today." for c in "ABCD"]
    src = "\n".join(paras)
    edited_one = "\n".join(
        [paras[0], "The first sentence of B was rewritten by the editor and it was not at home.", *paras[2:]]
    )
    assert g.check_output(edited_one, src, "en", "one_paragraph-1") is None
    rewritten_all = "\n".join(p.replace("cat", "dog").replace("says", "notes") for p in paras)
    assert g.check_output(rewritten_all, src, "en", "one_paragraph-1") == "paragraphs_changed"
    assert g.check_output(rewritten_all, src, "en", "paraphrase-1") is None  # only one_paragraph is judged this way


# --- row selection --------------------------------------------------------------------------------------------


def hrow(i: int, lang: str = "en", domain: str = "news", split: str = "train") -> HumanRow:
    return HumanRow(f"{lang}{domain}{i}", f"doc{lang}{domain}{i}", lang, domain, "s", "2020-01-01", "cc", "t", split)  # type: ignore[arg-type]


def test_shards_partition_the_rows_stably() -> None:
    rows = [hrow(i) for i in range(200)]
    parts = [g.select_rows(rows, shard=(i, 3)) for i in range(3)]
    assert sorted(r.id for p in parts for r in p) == sorted(r.id for r in rows)
    assert parts == [g.select_rows(rows, shard=(i, 3)) for i in range(3)]
    assert all(40 < len(p) < 100 for p in parts)


def test_filters_and_even_limit() -> None:
    rows = [
        hrow(i, lang, dom, "test" if i % 2 else "train")
        for lang in ("en", "ja")
        for dom in ("news", "qa")
        for i in range(50)
    ]
    rows += [hrow(0, "en", "web")]  # a small stratum must still be represented
    assert {r.split for r in g.select_rows(rows, splits=["test"])} == {"test"}
    assert {r.lang for r in g.select_rows(rows, langs=["ja"])} == {"ja"}
    picked = g.select_rows(rows, limit=25, seed=1)
    assert len(picked) == 25 == len({r.id for r in picked})
    counts = Counter((r.lang, r.domain) for r in picked)
    assert len(counts) == 5 and counts[("en", "web")] == 1  # the small stratum is exhausted, not skipped
    big = [v for k, v in counts.items() if k != ("en", "web")]
    assert max(big) - min(big) <= 1
    assert picked == g.select_rows(rows, limit=25, seed=1)


def test_parse_shard() -> None:
    assert g.parse_shard("1/4") == (1, 4)
    for bad in ("4/4", "x", "1/0", "-1/2"):
        with pytest.raises(argparse.ArgumentTypeError):
            g.parse_shard(bad)


# --- per-model handling ---------------------------------------------------------------------------------------


def test_harmony_final_keeps_only_the_final_channel() -> None:
    full = (
        "<|channel|>analysis<|message|>think think<|end|><|start|>assistant"
        "<|channel|>final<|message|>The text.<|return|>"
    )
    assert g.harmony_final(full) == "The text."
    assert g.harmony_final("analysisWe should edit.assistantfinalThe text.") == "The text."
    assert g.harmony_final("<|channel|>analysis<|message|>cut off while thinking") == ""


def test_profiles() -> None:
    assert g.profile_for("mistralai/Ministral-3-8B-Instruct-2512").llm_kwargs["tokenizer_mode"] == "mistral"
    assert g.profile_for("openai/gpt-oss-20b").postprocess is g.harmony_final
    assert g.profile_for("Qwen/Qwen3-8B").chat_kwargs == {"enable_thinking": False}
    assert g.profile_for("google/gemma-4-E4B-it") is g.DEFAULT_PROFILE
    with pytest.raises(SystemExit, match="fp8"):
        g.profile_for("microsoft/phi-4")
    assert g.profile_for("microsoft/phi-4", "fp8").needs_quantization
    assert g.profile_for("someone/phi-4-awq")
    assert all(p.status for p in g.PROFILES)


# --- resumable generation -------------------------------------------------------------------------------------


def fake_args(tmp_path: Path, rows: list[HumanRow]) -> argparse.Namespace:
    import dataclasses

    import pyarrow as pa
    import pyarrow.parquet as pq

    src = tmp_path / "human.parquet"
    pq.write_table(pa.Table.from_pylist([dataclasses.asdict(r) for r in rows]), src)
    return argparse.Namespace(
        input=src, output=tmp_path / "out" / "gen.parquet", model="Qwen/Qwen3-8B", per_passage=1, mirror_rate=0.0,
        splits=[], langs=[], shard=(0, 1), limit=0, max_model_len=4096, dtype="auto", quantization=None,
        gpu_memory_utilization=0.9, enforce_eager=False, seed=0,
    )  # fmt: skip


def test_generation_resumes_after_a_crash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pyarrow.parquet as pq

    monkeypatch.setattr(g, "PART_EVERY", 4)  # 4 sources per part
    text = "The cat is on the mat and it was not at home today, so it sat down and it was not sad."
    rows = [HumanRow(f"r{i}", f"d{i}", "en", "news", "s", "2020-01-01", "cc", text, "train") for i in range(10)]
    args = fake_args(tmp_path, rows)
    seen: list[int] = []

    def good_chat(msgs: list[str], mt: list[int], temps: list[float], seed: int) -> tuple[list[str], int]:
        seen.append(len(msgs))
        return [m.split("Passage:\n")[1].replace("cat", "dog") for m in msgs], 1

    calls = 0

    def crashing_chat(msgs: list[str], mt: list[int], temps: list[float], seed: int) -> tuple[list[str], int]:
        nonlocal calls
        calls += 1
        if calls == 2:  # second part
            raise RuntimeError("VM died")
        return good_chat(msgs, mt, temps, seed)

    with pytest.raises(RuntimeError):
        g.run(args, lambda: crashing_chat)
    assert len(list((tmp_path / "out" / "gen.parts").glob("part-*.parquet"))) == 1
    assert not (tmp_path / "out" / "gen.parquet").exists()

    seen.clear()
    stats = g.run(args, lambda: good_chat)
    assert stats["resumed_sources"] == 4
    assert sum(seen) == 6  # only the unfinished sources are generated again
    merged = pq.read_table(args.output).to_pylist()
    assert sorted(r["source_id"] for r in merged) == sorted(r.id for r in rows)
    assert len({r["id"] for r in merged}) == 10 and stats["kept"] == 10

    def never() -> g.Chat:
        raise AssertionError("a finished run must not load the model")

    assert g.run(args, never)["kept"] == 10
    args.per_passage = 2
    with pytest.raises(SystemExit, match="another config"):
        g.run(args, never)


def test_canonical_text_strips_emphasis_inside_cjk_and_is_idempotent() -> None:
    from schema import canonical_text

    assert canonical_text("これは*重要*な点です。") == "これは重要な点です。"
    for s in ("a ____ b", "2. 2. item", "x **y** _z_\n\n\n  w  "):
        once = canonical_text(s)
        assert canonical_text(once) == once


def test_output_budget_never_exceeds_context() -> None:
    assert g.output_budget(5000, 3000, 4096) == 4096 - 3000 - g.PROMPT_TEMPLATE_SLACK
    assert g.output_budget(100, 10, 4096) == 100
    assert g.output_budget(100, 5000, 4096) == 1


def test_phi4_mini_is_not_forced_into_quantization() -> None:
    assert not g.profile_for("microsoft/Phi-4-mini-instruct").needs_quantization
    with pytest.raises(SystemExit):
        g.profile_for("microsoft/phi-4")


def test_config_key_tracks_row_selection() -> None:
    import argparse

    base = dict(model="m", per_passage=2, mirror_rate=0.3, seed=0, quantization=None, max_model_len=4096)
    a = argparse.Namespace(**base, splits=["train"], langs=None, shard=None, limit=0)
    b = argparse.Namespace(**base, splits=["test"], langs=None, shard=None, limit=0)
    assert g.config_key(a) != g.config_key(b)
