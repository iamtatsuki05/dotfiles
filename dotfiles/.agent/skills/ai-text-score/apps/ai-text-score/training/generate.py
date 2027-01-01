"""Stage 2 on a Colab VM: AI-edit human passages at varied strength and write synthetic mirrors with vLLM.

Standalone: imports only schema.py and prompts.py, uploaded next to it. Open-weight models only.

  python generate.py --input human.parquet --output generated.parquet --model Qwen/Qwen3-8B \
      --per-passage 3 --mirror-rate 0.3 --splits train val --shard 0/2 --limit 4000

Resumable: every ~2000 outputs a part file goes to `<output stem>.parts/` next to the output (atomic write, lists the
source ids it finished). A rerun with the same arguments skips finished sources; the final merge writes the
GeneratedRow parquet plus `<output>.stats.json` (rejects by reason, kept rate per language, throughput). Use a new
output name when model, --per-passage, --mirror-rate or --seed change: parts from another config are refused.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import random
import re
import time
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from prompts import PROMPTS, Prompt, describe_message, prompts_for, write_message
from schema import GeneratedRow, HumanRow, Kind, canonical_text

MIN_RATIO, MAX_RATIO = 0.6, 3.0
# Categories whose outputs are legitimately much shorter; one_paragraph is judged by paragraph survival instead.
MIN_RATIO_BY_CATEGORY = {"concision": 0.3, "one_paragraph": 0.3}
CATEGORY = {p.prompt_id: p.category for p in PROMPTS}
PART_EVERY = 2000  # outputs per part file
TEMP_RANGE = (0.7, 1.0)
# Rough characters per token by language; only used to size max_tokens, never to judge outputs.
CHARS_PER_TOKEN = {"en": 4.0, "ja": 1.5, "zh": 1.6, "ko": 2.0}

KANA = re.compile(r"[぀-ヿ]")
HANGUL = re.compile(r"[가-힯]")
HAN = re.compile(r"[一-鿿]")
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
        "it",
        "for",
        "as",
        "with",
        "was",
        "on",
        "be",
        "by",
        "this",
        "are",
        "at",
        "from",
        "or",
        "an",
        "which",
        "not",
        "but",
        "have",
        "has",
        "had",
        "they",
        "you",
        "we",
        "he",
        "she",
        "his",
        "her",
        "their",
        "its",
        "were",
        "been",
        "will",
        "would",
        "can",
        "could",
        "there",
        "what",
        "when",
        "who",
        "how",
    ]
)

THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
FENCE = re.compile(r"^```[\w-]*\n(.*?)\n?```$", re.DOTALL)
PREAMBLE = re.compile(
    r"^\s*(here(?:'s| is| are)|sure|certainly|of course|okay|ok|below is|the following|以下|こちら|修正(?:後|版)|"
    r"好的|当然|以下是|这是|다음은|아래는|네,)[^\n]{0,120}[:：]\s*\n+",
    re.IGNORECASE,
)
TRAILING_NOTE = re.compile(r"\n+\s*[(（]?\s*(?:note|notes|注|※|참고)\b[^\n]*\Z", re.IGNORECASE)
REFUSAL = re.compile(
    r"^\W*(i['’]?m sorry|i am sorry|sorry,|i can['’]?t|i cannot|i['’]?m unable|i am unable|as an ai|"
    r"申し訳|すみません|抱歉|对不起|很抱歉|죄송|미안)",
    re.IGNORECASE,
)
QUOTE_PAIRS = {'"': '"', "'": "'", "“": "”", "「": "」", "『": "』", "‘": "’"}

REASONS = ("empty", "refusal", "identical", "length_ratio", "paragraphs_changed", "wrong_language")


def lang_of(text: str) -> str:
    """Script-ratio language label; same idea as ai_text_score.extract.lang_of, reimplemented for the VM."""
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


def clean_output(text: str, source: str = "") -> str:
    """Strip reasoning blocks, code fences, chatty preambles and wrapping quotes the model added around the text,
    then put it in the canonical text form (see schema.canonical_text)."""
    text = THINK.sub("", text)
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    text = text.strip()
    if m := FENCE.match(text):
        text = m.group(1).strip()
    if m := PREAMBLE.match(text):
        first = text[: m.end()].strip()
        if first not in source:
            text = text[m.end() :]
    text = TRAILING_NOTE.sub("", text).strip()
    if (
        len(text) > 1
        and QUOTE_PAIRS.get(text[0]) == text[-1]
        and not (source[:1] == text[0] and source[-1:] == text[-1])
    ):
        text = text[1:-1].strip()
    return canonical_text(text)


def check_output(text: str, source: str, lang: str, prompt_id: str = "") -> str | None:
    """Reject reason for a cleaned output, or None when it is usable. Both texts are canonical."""
    if not text.strip():
        return "empty"
    if REFUSAL.match(text[:200]):
        return "refusal"
    if " ".join(text.split()) == " ".join(source.split()):
        return "identical"
    category = CATEGORY.get(prompt_id, "")
    ratio = len(text) / max(1, len(source))
    if not MIN_RATIO_BY_CATEGORY.get(category, MIN_RATIO) <= ratio <= MAX_RATIO:
        return "length_ratio"
    if category == "one_paragraph":
        # One paragraph is rewritten, so at least half of the other source paragraphs must come back verbatim.
        src = source.split("\n")
        kept = len(set(src) & set(text.split("\n")))
        if kept < len(src) // 2:  # ceil((n - 1) / 2) of the others
            return "paragraphs_changed"
    if lang_of(text) != lang:
        return "wrong_language"
    return None


# --- per-model handling -----------------------------------------------------------------------------------------


def harmony_final(raw: str) -> str:
    """gpt-oss answers in harmony format: reasoning in the analysis channel, the answer in the final channel.

    Keep only the final-channel text. With special tokens kept, the marker is `<|channel|>final<|message|>`; with
    them skipped it collapses to `assistantfinal`. No final channel (generation cut off in analysis) gives ''."""
    for marker in ("<|channel|>final<|message|>", "assistantfinal"):
        if marker in raw:
            raw = raw.rsplit(marker, 1)[1]
            return re.split(r"<\|(?:return|end|start)\|>", raw)[0].strip()
    return ""


@dataclasses.dataclass(frozen=True)
class ModelProfile:
    """vLLM kwargs and output handling for one model family. `status` says what was verified and what is assumed."""

    match: tuple[str, ...]  # lowercase substrings of the HF model id
    llm_kwargs: dict[str, Any] = dataclasses.field(default_factory=dict)
    chat_kwargs: dict[str, Any] = dataclasses.field(default_factory=lambda: {"enable_thinking": False})
    skip_special_tokens: bool = True
    postprocess: Callable[[str], str] = lambda raw: raw
    token_factor: float = 1.0  # multiplies max_tokens (reasoning models spend tokens before the answer)
    needs_quantization: bool = False
    status: str = ""
    exclude: tuple[str, ...] = ()  # model basenames the pattern would wrongly catch


PROFILES: tuple[ModelProfile, ...] = (
    ModelProfile(
        match=("mistral", "ministral"),
        llm_kwargs={"tokenizer_mode": "mistral", "config_format": "mistral", "load_format": "mistral"},
        chat_kwargs={},
        status="ASSUMED from the Mistral/Ministral model cards (vLLM flags tokenizer/config/load format = mistral). "
        "Not run by us. Empty chat_template_kwargs: the mistral tokenizer has no enable_thinking variable.",
    ),
    ModelProfile(
        match=("gpt-oss",),
        chat_kwargs={"reasoning_effort": "low"},
        skip_special_tokens=False,
        postprocess=harmony_final,
        token_factor=2.0,
        status="ASSUMED: harmony markers and reasoning_effort per the gpt-oss model card; the final-channel parser is "
        "unit-tested on sample strings only, never against real vLLM output. Check the first part file by eye. "
        "MXFP4 weights fit 24 GB (documented by the card, not run by us).",
    ),
    ModelProfile(
        match=("phi-4",),
        exclude=("phi-4-mini-instruct", "phi-4-mini-reasoning", "phi-4-mini-flash-reasoning"),
        needs_quantization=True,
        chat_kwargs={},
        status="ASSUMED: phi-4 (14B) bf16 is ~29 GB and does not fit 24 GB; run with --quantization fp8 or a "
        "quantized variant (awq/gptq). FP8 fit and quality not run by us.",
    ),
    ModelProfile(
        match=("qwen3",),
        status="VERIFIED: Qwen/Qwen3-1.7B on a T4 smoke run (enable_thinking=False honoured). Larger Qwen3 sizes "
        "share the template.",
    ),
)
DEFAULT_PROFILE = ModelProfile(
    match=(),
    status="UNVERIFIED default: enable_thinking=False is ignored by templates without that variable; no special "
    "kwargs or post-processing. Smoke-test before a long run.",
)
QUANTIZED_TAGS = ("fp8", "awq", "gptq", "int4", "int8", "bnb", "4bit", "8bit")


def profile_for(model: str, quantization: str | None = None) -> ModelProfile:
    """First profile whose pattern occurs in the model id. Fails fast when the model cannot fit without quantization."""
    name = model.lower()
    base = name.rsplit("/", 1)[-1]
    prof = next((p for p in PROFILES if any(m in name for m in p.match) and base not in p.exclude), DEFAULT_PROFILE)
    if prof.needs_quantization and not quantization and not any(t in name for t in QUANTIZED_TAGS):
        raise SystemExit(f"{model} needs --quantization fp8 (or a quantized variant) to fit 24 GB; {prof.status}")
    return prof


# --- row selection ----------------------------------------------------------------------------------------------


def shard_of(doc_id: str, n: int) -> int:
    """Stable shard by document, so every passage of a document lands in the same shard."""
    return int(hashlib.sha1(doc_id.encode()).hexdigest()[:8], 16) % n


def parse_shard(spec: str) -> tuple[int, int]:
    i, sep, n = spec.partition("/")
    if not sep or not i.isdigit() or not n.isdigit() or not 0 <= int(i) < int(n):
        raise argparse.ArgumentTypeError(f"--shard expects i/n with 0 <= i < n, got {spec!r}")
    return int(i), int(n)


def select_rows(
    rows: Sequence[HumanRow],
    splits: Sequence[str] = (),
    langs: Sequence[str] = (),
    shard: tuple[int, int] = (0, 1),
    limit: int = 0,
    seed: int = 0,
) -> list[HumanRow]:
    """Filter by split/lang/shard, then take `limit` rows spread evenly over lang x domain (round robin)."""
    kept = [
        r
        for r in rows
        if (not splits or r.split in splits)
        and (not langs or r.lang in langs)
        and shard_of(r.doc_id, shard[1]) == shard[0]
    ]
    if not limit or limit >= len(kept):
        return kept
    strata: dict[tuple[str, str], list[HumanRow]] = {}
    for r in sorted(kept, key=lambda r: r.id):
        strata.setdefault((r.lang, r.domain), []).append(r)
    rng = random.Random(seed)
    queues = [strata[k] for k in sorted(strata)]
    for q in queues:
        rng.shuffle(q)
    picked: list[HumanRow] = []
    while len(picked) < limit:
        for q in queues:
            if q and len(picked) < limit:
                picked.append(q.pop())
    return picked


def pick_prompts(split: str, n: int, rng: random.Random) -> list[Prompt]:
    """n distinct prompts allowed for a passage of this split (held-out prompts only reach test passages)."""
    pool = prompts_for(split)
    return rng.sample(pool, min(n, len(pool)))


def est_tokens(text: str, lang: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN[lang]) + 1


def max_tokens_for(text: str, lang: str) -> int:
    return int(est_tokens(text, lang) * 2.5) + 64


def fits(text: str, lang: str, max_model_len: int) -> bool:
    """Prompt plus the largest allowed output must fit the context, with headroom for the instruction."""
    return est_tokens(text, lang) * 3.5 + 400 <= max_model_len


@dataclasses.dataclass(frozen=True)
class Job:
    row: HumanRow
    prompt_id: str
    message: str
    max_tokens: int
    temperature: float


def row_rng(seed: int, row_id: str, salt: str) -> random.Random:
    """Per-row randomness, so a restart that skips finished rows gives the others the choices they would have had."""
    return random.Random(f"{seed}:{salt}:{row_id}")


def build_edit_jobs(rows: Sequence[HumanRow], per_passage: int, max_model_len: int, seed: int) -> list[Job]:
    jobs: list[Job] = []
    for row in rows:
        if not fits(row.text, row.lang, max_model_len):
            continue
        rng = row_rng(seed, row.id, "edit")
        for p in pick_prompts(row.split, per_passage, rng):
            jobs.append(
                Job(
                    row,
                    p.prompt_id,
                    f"{p.instruction}\n\nPassage:\n{row.text}",
                    max_tokens_for(row.text, row.lang),
                    rng.uniform(*TEMP_RANGE),
                )
            )
    return jobs


Chat = Callable[[list[str], list[int], list[float], int], tuple[list[str], int]]


PROMPT_TEMPLATE_SLACK = 64  # chat-template tokens around the user message


def output_budget(wanted: int, prompt_tokens: int, max_model_len: int) -> int:
    """max_tokens never exceeds what the context leaves after the prompt (reasoning models scale `wanted` up)."""
    return max(1, min(wanted, max_model_len - prompt_tokens - PROMPT_TEMPLATE_SLACK))


def make_chat(llm: Any, prof: ModelProfile, max_model_len: int) -> Chat:
    """Batched vLLM chat. No system role: the instruction rides in the user turn, which every template accepts."""
    from vllm import SamplingParams

    tok = llm.get_tokenizer()

    def chat(messages: list[str], max_tokens: list[int], temps: list[float], seed: int) -> tuple[list[str], int]:
        params = [
            SamplingParams(
                temperature=t,
                top_p=0.95,
                max_tokens=output_budget(int(m * prof.token_factor), len(tok.encode(msg)), max_model_len),
                seed=seed + i,
                skip_special_tokens=prof.skip_special_tokens,
                # Harmony channel markers are special tokens; spaces between them would break harmony_final.
                spaces_between_special_tokens=prof.skip_special_tokens,
            )
            for i, (t, m, msg) in enumerate(zip(temps, max_tokens, messages, strict=True))
        ]
        convs = [[{"role": "user", "content": m}] for m in messages]
        outs = llm.chat(convs, params, chat_template_kwargs=prof.chat_kwargs or None, use_tqdm=False)
        return [prof.postprocess(o.outputs[0].text) for o in outs], sum(len(o.outputs[0].token_ids) for o in outs)

    return chat


def read_rows(path: Path) -> list[HumanRow]:
    """Human rows with canonical text, so old human.parquet files are prompted and compared in the same form."""
    import pyarrow.parquet as pq

    return [
        dataclasses.replace(r, text=canonical_text(r.text))
        for r in (HumanRow(**r) for r in pq.read_table(path).to_pylist())
    ]


def _table(rows: Sequence[GeneratedRow]) -> Any:
    import pyarrow as pa

    names = [f.name for f in dataclasses.fields(GeneratedRow)]
    return pa.table({n: [getattr(r, n) for r in rows] for n in names})


def write_rows(path: Path, rows: Sequence[GeneratedRow], meta: dict[str, str] | None = None) -> None:
    """Atomic: write beside the target, then rename, so a killed run never leaves a half-written parquet."""
    import pyarrow.parquet as pq

    path.parent.mkdir(parents=True, exist_ok=True)
    table = _table(rows)
    if meta:
        table = table.replace_schema_metadata(meta)
    tmp = path.with_name(path.name + ".tmp")
    pq.write_table(table, tmp)
    tmp.replace(path)


def config_key(args: argparse.Namespace) -> str:
    # Selection args too: parts made from a different row selection must not be merged into one output.
    keys = (
        "model",
        "per_passage",
        "mirror_rate",
        "seed",
        "quantization",
        "max_model_len",
        "splits",
        "langs",
        "shard",
        "limit",
    )
    return json.dumps({k: getattr(args, k) for k in keys}, sort_keys=True)


def parts_dir(output: Path) -> Path:
    return output.with_name(output.stem + ".parts")


def load_parts(directory: Path, config: str) -> tuple[list[GeneratedRow], set[str], dict[str, Any]]:
    """All finished parts: their rows, the source ids they covered, and their summed counters."""
    import pyarrow.parquet as pq

    rows: list[GeneratedRow] = []
    done: set[str] = set()
    sums: dict[str, Any] = {"total": Counter(), "kept": Counter(), "rejects": Counter(), "tokens": 0, "gen_s": 0.0}
    for f in sorted(directory.glob("part-*.parquet")):
        t = pq.read_table(f)
        meta = {k.decode(): v.decode() for k, v in (t.schema.metadata or {}).items()}
        if meta.get("config") != config:
            raise SystemExit(f"{f} was written with another config; use a new --output name or delete {directory}")
        rows += [GeneratedRow(**r) for r in t.to_pylist()]
        done |= set(json.loads(meta["done_ids"]))
        st = json.loads(meta["stats"])
        for k in ("total", "kept", "rejects"):
            sums[k].update(st[k])
        sums["tokens"] += st["tokens"]
        sums["gen_s"] += st["gen_s"]
    return list({r.id: r for r in rows}.values()), done, sums


def process_chunk(
    rows: Sequence[HumanRow], args: argparse.Namespace, chat: Chat
) -> tuple[list[GeneratedRow], dict[str, Any]]:
    """Edits and mirrors for one chunk of source rows, with this chunk's counters."""
    st: dict[str, Any] = {"total": Counter(), "kept": Counter(), "rejects": Counter(), "tokens": 0, "gen_s": 0.0}
    out: list[GeneratedRow] = []

    def accept(kind: Kind, row: HumanRow, prompt_id: str, raw: str) -> None:
        st["total"][f"{kind}/{row.lang}"] += 1
        text = clean_output(raw, row.text)
        reason = check_output(text, row.text, row.lang, prompt_id)
        if reason:
            st["rejects"][f"{kind}/{reason}"] += 1
            return
        st["kept"][f"{kind}/{row.lang}"] += 1
        out.append(
            GeneratedRow(
                f"{row.id}:{prompt_id}", row.id, kind, prompt_id, args.model, row.lang, row.domain, text, row.split
            )
        )

    jobs = build_edit_jobs(rows, args.per_passage, args.max_model_len, args.seed)
    if jobs:
        t = time.time()
        texts, n_tok = chat(
            [j.message for j in jobs], [j.max_tokens for j in jobs], [j.temperature for j in jobs], args.seed
        )
        st["gen_s"] += time.time() - t
        st["tokens"] += n_tok
        for j, raw in zip(jobs, texts, strict=True):
            accept("edit", j.row, j.prompt_id, raw)

    # Mirror step 1 sees the passage; step 2 sees only the description plus its language and length.
    mirror_rows = [
        r
        for r in rows
        if row_rng(args.seed, r.id, "mirror").random() < args.mirror_rate and fits(r.text, r.lang, args.max_model_len)
    ]
    if mirror_rows:
        t = time.time()
        descs, n1 = chat(
            [describe_message(r.text) for r in mirror_rows],
            [400] * len(mirror_rows),
            [0.3] * len(mirror_rows),
            args.seed,
        )
        usable = [(r, clean_output(d)) for r, d in zip(mirror_rows, descs, strict=True)]
        for r, d in usable:
            if not d or REFUSAL.match(d[:200]):
                st["rejects"]["mirror/bad_description"] += 1
                st["total"][f"mirror/{r.lang}"] += 1
        usable = [(r, d) for r, d in usable if d and not REFUSAL.match(d[:200])]
        texts, n2 = chat(
            [write_message(d, r.lang, len(r.text)) for r, d in usable],
            [max_tokens_for(r.text, r.lang) for r, _ in usable],
            [row_rng(args.seed, r.id, "mirror-temp").uniform(*TEMP_RANGE) for r, _ in usable],
            args.seed + 7,
        )
        st["gen_s"] += time.time() - t
        st["tokens"] += n1 + n2
        for (r, _), raw in zip(usable, texts, strict=True):
            accept("mirror", r, "mirror", raw)
    return out, st


def run(args: argparse.Namespace, chat_factory: Callable[[], Chat] | None = None) -> dict[str, Any]:
    prof = profile_for(args.model, args.quantization)
    rows = select_rows(read_rows(args.input), args.splits, args.langs, args.shard, args.limit, args.seed)
    directory = parts_dir(args.output)
    config = config_key(args)
    done = load_parts(directory, config)[1] if directory.exists() else set()
    todo = [r for r in rows if r.id not in done]
    stats: dict[str, Any] = {
        "model": args.model,
        "profile_status": prof.status,
        "input_rows": len(rows),
        "resumed_sources": len(rows) - len(todo),
    }
    chunk_rows = max(1, int(PART_EVERY / (args.per_passage + args.mirror_rate)))
    llm_chat: Chat | None = None
    t0 = time.time()
    for s in range(0, len(todo), chunk_rows):
        if llm_chat is None:  # loaded lazily, so a fully finished rerun never touches the GPU
            if chat_factory:
                llm_chat = chat_factory()
            else:
                from vllm import LLM

                llm = LLM(
                    model=args.model,
                    dtype=args.dtype,
                    max_model_len=args.max_model_len,
                    seed=args.seed,
                    gpu_memory_utilization=args.gpu_memory_utilization,
                    enforce_eager=args.enforce_eager,
                    **({"quantization": args.quantization} if args.quantization else {}),
                    **prof.llm_kwargs,
                )
                llm_chat = make_chat(llm, prof, args.max_model_len)
            stats["load_s"] = round(time.time() - t0, 1)
        chunk = todo[s : s + chunk_rows]
        out, st = process_chunk(chunk, args, llm_chat)
        key = hashlib.sha1("\0".join(r.id for r in chunk).encode()).hexdigest()[:12]
        write_rows(
            directory / f"part-{key}.parquet",
            out,
            {
                "config": config,
                "done_ids": json.dumps([r.id for r in chunk]),
                "stats": json.dumps({k: (dict(v) if isinstance(v, Counter) else v) for k, v in st.items()}),
            },
        )
        print(f"part {s // chunk_rows}: {len(chunk)} sources -> {len(out)} rows", flush=True)

    # The merge reads parts back from disk: it is the only path, so resumed and fresh runs end identically.
    merged, _, sums = load_parts(directory, config) if directory.exists() else ([], set(), None)
    sums = sums or {"total": Counter(), "kept": Counter(), "rejects": Counter(), "tokens": 0, "gen_s": 0.0}
    write_rows(args.output, merged)
    stats["gen_s"] = round(sums["gen_s"], 1)
    stats["tokens"] = sums["tokens"]
    stats["tokens_per_s"] = round(sums["tokens"] / sums["gen_s"], 1) if sums["gen_s"] else 0.0
    stats["kept"] = len(merged)
    stats["kept_rate"] = {k: round(sums["kept"][k] / v, 3) for k, v in sorted(sums["total"].items())}
    stats["total"] = dict(sorted(sums["total"].items()))
    stats["rejects"] = dict(sorted(sums["rejects"].items()))
    return stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=Path, required=True, help="HumanRow parquet")
    ap.add_argument("--output", type=Path, required=True, help="GeneratedRow parquet (parts go to <stem>.parts/)")
    ap.add_argument("--model", required=True, help="open-weight HF model id")
    ap.add_argument("--per-passage", type=int, default=3, help="AI edits per passage")
    ap.add_argument("--mirror-rate", type=float, default=0.3, help="share of passages that also get a synthetic mirror")
    ap.add_argument("--splits", nargs="+", choices=["train", "val", "test"], default=[], help="default: every split")
    ap.add_argument("--langs", nargs="+", choices=["en", "ja", "zh", "ko"], default=[], help="default: every language")
    ap.add_argument("--shard", type=parse_shard, default=(0, 1), metavar="I/N", help="documents with hash %% N == I")
    ap.add_argument("--limit", type=int, default=0, help="N rows spread evenly over lang x domain (0 = all)")
    ap.add_argument("--max-model-len", type=int, default=4096)
    ap.add_argument("--dtype", default="auto", help="use half on T4 (no bf16)")
    ap.add_argument("--quantization", help="vLLM quantization, e.g. fp8 (phi-4 needs it on 24 GB)")
    ap.add_argument("--gpu-memory-utilization", type=float, default=0.9)
    ap.add_argument("--enforce-eager", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    stats = run(a)
    stats_path = a.output.with_name(a.output.name + ".stats.json")
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2))
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
