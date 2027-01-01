"""Stage 1: build the human side of the training corpus from pre-ChatGPT public text.

Every source is one row of REGISTRY: where to stream it, how to read a row, which date or acceptance filter
applies and how many passages to keep. Rows are cut into passages of whole paragraphs and written to
DATA_DIR/<name>.parquet (never into the repo) plus a stats JSON next to it.

    uv run --group train python training/build_human.py --scale 0.01 --name human_smoke
    uv run --group train python training/build_human.py
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
import re
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import date
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Literal

from schema import DATA_DIR, HUMAN_CUTOFF, REVISION_CUTOFF, Domain, HumanRow, Lang, Split, canonical_text, split_of

from ai_text_score.extract import lang_of, paragraphs
from ai_text_score.types import Document

Row = Mapping[str, Any]
Fmt = Literal["md", "txt", "lines"]  # "lines": every newline is a paragraph break (web text, stories)

MAX_PASSAGES_PER_DOC = 3
# (min, max) passage size: words for space-delimited languages, characters for ja/zh.
WORDS = (120, 600)
CHARS = (250, 1200)
UNSPACED: frozenset[Lang] = frozenset({"ja", "zh"})
STACKEXCHANGE_CUTOFF = "2020-12-31"
LAST_PRE_CHATGPT_DUMP = "CC-MAIN-2022-21"
SCAN_FACTOR = 400  # documents examined per wanted passage before a source is given up on

# ---------- dates and acceptance ----------

ISO_DATE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
ACCEPTED_COMMENT = re.compile(r"accepted (?:at|to|for)|to appear|published in|proceedings of", re.I)


def iso_date(value: object) -> str | None:
    """YYYY-MM-DD from the date spellings the sources use ("2003-8-18", "2010-02-10T10:45:00+0900", ...)."""
    m = ISO_DATE.search(str(value or ""))
    return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}" if m else None


def dump_date(dump: str) -> str:
    """Monday of the Common Crawl dump's ISO week: "CC-MAIN-2022-21" -> "2022-05-23"."""
    year, week = dump.rsplit("-", 2)[-2:]
    return date.fromisocalendar(int(year), int(week), 1).isoformat()


def dump_ok(dump: str) -> bool:
    return dump <= LAST_PRE_CHATGPT_DUMP  # CC-MAIN-YYYY-WW sorts chronologically


def date_ok(created: str | None, cutoff: str = HUMAN_CUTOFF) -> bool:
    return created is not None and created <= cutoff


def _present(value: object) -> bool:
    return value is not None and str(value).strip() not in ("", "None")


def is_accepted(journal_ref: object, doi: object, comments: object) -> bool:
    """arXiv papers count as peer-reviewed when they name a venue/DOI or say they were accepted."""
    return _present(journal_ref) or _present(doi) or bool(ACCEPTED_COMMENT.search(str(comments or "")))


def arxiv_version_dates(versions: object) -> list[str]:
    if isinstance(versions, str):
        versions = ast.literal_eval(versions)
    assert isinstance(versions, list)
    return [parsedate_to_datetime(v["created"]).date().isoformat() for v in versions]


def arxiv_eligible(row: Row) -> bool:
    """First version before HUMAN_CUTOFF, no revision after REVISION_CUTOFF, and accepted somewhere."""
    dates = arxiv_version_dates(row["versions"])
    return (
        bool(dates)
        and min(dates) <= HUMAN_CUTOFF
        and max(dates) <= REVISION_CUTOFF
        and is_accepted(row.get("journal-ref"), row.get("doi"), row.get("comments"))
    )


# ---------- text decoding ----------

WIKI_MARKERS = re.compile(r"_START_(?:ARTICLE|SECTION|PARAGRAPH)_|_NEWLINE_")


def decode_literal(text: object) -> str:
    """wiki40b rows may arrive as bytes or as the repr of bytes (b"...\\xe6..."); other text passes through."""
    if isinstance(text, bytes):
        return text.decode("utf-8")
    s = str(text)
    if s[:2] in ("b'", 'b"'):
        decoded = ast.literal_eval(s)
        return decoded.decode("utf-8") if isinstance(decoded, bytes) else str(decoded)
    return s


def strip_wiki40b(text: object) -> str:
    """Drop article titles, section headings and markers; _NEWLINE_ becomes a paragraph break."""
    out: list[str] = []
    skip = False
    for line in decode_literal(text).split("\n"):
        if line in ("_START_ARTICLE_", "_START_SECTION_"):
            skip = True  # the next line is a title or heading
        elif line == "_START_PARAGRAPH_":
            skip = False
        elif not skip and line.strip():
            out.append(WIKI_MARKERS.sub("\n\n", line))
    return "\n\n".join(out)


def unquote_json(text: str) -> str:
    """Some common-pile rows hold the document as a JSON string literal ("...\\n...")."""
    if len(text) > 1 and text[0] == '"' and text[-1] == '"' and "\\n" in text:
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError:
            return text
        return decoded if isinstance(decoded, str) else text
    return text


DETOKENIZE = (
    (re.compile(r"``\s*|\s*''"), '"'),
    (re.compile(r"\s+(n't|'s|'re|'ve|'ll|'d|'m)\b"), r"\1"),
    (re.compile(r"\s+([.,;:!?)\]])"), r"\1"),
    (re.compile(r"([(\[])\s+"), r"\1"),
)


def detokenize(text: str) -> str:
    """WritingPrompts is PTB-tokenised ("do n't", "`` Hi ''"); that spacing would otherwise read as "human"."""
    text = text.replace("<newline>", "\n")
    for pattern, repl in DETOKENIZE:
        text = pattern.sub(repl, text)
    return text


EMAIL_CUT = re.compile(
    r"^\s*(?:-{3,}\s*(?:Original Message|Forwarded by)|_{5,}|\*{4}|From:\s.*\n\s*(?:Sent|To):)", re.M | re.I
)


def clean_email(body: str) -> str:
    """Keep what the sender wrote: cut at the first forwarded/quoted block and drop ">" quote lines."""
    m = EMAIL_CUT.search(body)
    body = body[: m.start()] if m else body
    return "\n".join(line for line in body.splitlines() if not line.lstrip().startswith(">")).strip()


# ---------- passage cutting ----------

MD_ESCAPE = re.compile(r"\\([^\w\s])")
# Pinyin pasted between Han characters ("lu透社") marks scrambled spam pages.
SCRAMBLED = re.compile(r"[\u4e00-\u9fff][a-z]{2,9}[\u4e00-\u9fff]")
URL = re.compile(r"https?://\S+|www\.\S+")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
SYMBOLS = frozenset("{}<>=\\|^_~$@;")
TERMINATOR = re.compile(r"[.!?。！？…]")
REFERENCE_MARK = re.compile(r"\bet al\.|doi:|arxiv:|\bproc\.|\bvol\.|\bpp\.", re.I)
BOILERPLATE = re.compile(
    r"all rights reserved|copyright\s*[©(]|©|cookie|privacy policy|terms of (?:use|service)|subscribe to|"
    r"click here|sign up|log ?in to|newsletter|published:|updated:|"
    r"無断転載|プライバシーポリシー|利用規約|お問い合わせ|著作権|ログイン|"
    r"版权所有|隐私政策|免责声明|点击|"
    r"저작권|개인정보|무단\s?전재|로그인",
    re.I,
)


def size_of(text: str, lang: Lang) -> int:
    return len(text) if lang in UNSPACED else len(text.split())


def paragraph_kind(text: str, lang: Lang) -> Literal["ok", "skip", "bad"]:
    """Bad paragraphs (references, math, code, URLs, boilerplate) end a passage; skipped ones (headings) are dropped."""
    n = len(text)
    words = max(1, len(text.split()))
    url_chars = sum(len(m) for m in URL.findall(text))
    if (
        url_chars / n > 0.15
        or sum(c.isalpha() for c in text) / n < 0.65
        or sum(c in SYMBOLS for c in text) / n > 0.03
        or BOILERPLATE.search(text)
        or (len(YEAR.findall(text)) >= 3 and len(YEAR.findall(text)) / words > 0.05)
        or len(REFERENCE_MARK.findall(text)) >= 2
    ):
        return "bad"
    letters = [c for c in text if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.7:
        return "skip"  # ALL-CAPS heading
    short = n < 40 if lang in UNSPACED else words < 12
    return "skip" if short and not TERMINATOR.search(text) else "ok"


def paragraph_list(text: str, fmt: Fmt) -> list[str]:
    if fmt == "lines":
        text = re.sub(r"[ \t]*\n[ \t]*", "\n\n", text)
    elif fmt == "md":
        text = MD_ESCAPE.sub(r"\1", text)  # pandoc output escapes quotes and brackets ("Student\'s")
    return [p for _, p in paragraphs(Document(text=text, kind="md" if fmt == "md" else "txt", path=None))]


def cut_passages(text: str, lang: Lang, fmt: Fmt, doc_id: str, size: tuple[int, int] | None = None) -> list[str]:
    """Up to MAX_PASSAGES_PER_DOC passages of whole paragraphs, spread over the document."""
    lo, hi = size or (CHARS if lang in UNSPACED else WORDS)
    candidates: list[str] = []
    cur: list[str] = []
    cur_size = 0

    def flush() -> None:
        nonlocal cur, cur_size
        if cur_size >= lo:
            candidates.append("\n".join(cur))
        cur, cur_size = [], 0

    for para in paragraph_list(text, fmt):
        kind = paragraph_kind(para, lang)
        if kind == "skip":
            continue
        s = size_of(para, lang)
        if kind == "bad" or s > hi:
            flush()
        elif cur_size + s > hi:
            flush()
            cur, cur_size = [para], s
        else:
            cur.append(para)
            cur_size += s
    flush()
    candidates = [c for c in candidates if passage_ok(c, lang)]
    if len(candidates) > MAX_PASSAGES_PER_DOC:
        picked = sorted(random.Random(doc_id).sample(range(len(candidates)), MAX_PASSAGES_PER_DOC))
        candidates = [candidates[i] for i in picked]
    return candidates


NATIVE_SCRIPT = {"ko": re.compile(r"[\uac00-\ud7af]"), "zh": re.compile(r"[\u4e00-\u9fff]")}


def passage_ok(text: str, lang: Lang) -> bool:
    """Whole-passage checks: the right language, and sentences rather than lists of fragments."""
    per = 200 if lang in UNSPACED else 80
    if lang in UNSPACED and len(SCRAMBLED.findall(text)) >= 3:
        return False
    if lang in NATIVE_SCRIPT and len(NATIVE_SCRIPT[lang].findall(text)) < 0.5 * max(1, sum(c.isalpha() for c in text)):
        return False  # lang_of accepts 20% Hangul/Han, which lets bilingual pages through
    return lang_of(text) == lang and len(TERMINATOR.findall(text)) >= size_of(text, lang) / per


# ---------- source registry ----------


@dataclass(frozen=True)
class Doc:
    doc_id: str
    created: str
    text: str
    license: str | None = None  # overrides the source's license when the row carries its own


Extractor = Callable[[Row, Any], Doc | None]  # (row, aux) -> Doc, or None when the filter rejects it


@dataclass(frozen=True)
class Source:
    name: str
    hf_id: str
    lang: Lang
    domain: Domain
    license: str
    target: int  # passages at scale 1.0
    extract: Extractor
    configs: tuple[str, ...] = ("default",)  # streamed one after the other, each with an equal share of the target
    split: str = "train"
    data_files: str | None = None  # explicit parquet path when the repo's own loader is unusable
    fmt: Fmt = "txt"
    size: tuple[int, int] | None = None
    aux: Callable[[], Any] | None = None  # side data loaded once (join tables)
    forced_split: Split | None = None  # out-of-domain test sets


def _meta_license(row: Row) -> str | None:
    meta = row.get("metadata")
    return meta.get("license") if isinstance(meta, Mapping) else None


def _common_pile(prefix: str, cutoff: str = HUMAN_CUTOFF) -> Extractor:
    def extract(row: Row, aux: Any) -> Doc | None:
        created = iso_date(row.get("created"))
        if not date_ok(created, cutoff) or created is None:
            return None
        # Ids are only unique per site in StackExchange; the URL is unique everywhere.
        meta = row.get("metadata")
        key = meta.get("url") if isinstance(meta, Mapping) and meta.get("url") else row["id"]
        return Doc(f"{prefix}:{key}", created, unquote_json(row["text"]), _meta_license(row))

    return extract


def _arxiv_accepted() -> set[str]:
    return load_arxiv_accepted(DATA_DIR / "arxiv_accepted_ids.txt")


def load_arxiv_accepted(cache: Path) -> set[str]:
    """Ids passing arxiv_eligible, from one streaming pass over the metadata snapshot (cached in DATA_DIR)."""
    if cache.exists():
        return set(cache.read_text().split())
    from datasets import load_dataset

    cols = ["id", "comments", "journal-ref", "doi", "versions"]
    ds = load_dataset("librarian-bots/arxiv-metadata-snapshot", split="train", streaming=True).select_columns(cols)
    ids = [r["id"] for r in ds if arxiv_eligible(r)]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text("\n".join(sorted(ids)) + "\n")
    return set(ids)


def _arxiv(row: Row, accepted: set[str]) -> Doc | None:
    if row["id"] not in accepted:
        return None
    return _common_pile("arxiv")(row, None)


def _acl_years() -> dict[str, str]:
    from datasets import load_dataset

    ds = load_dataset("KRLabsOrg/acl-anthology-md", "metadata", split="train", streaming=True)
    return {r["anthology_id"]: r["year"] for r in ds.select_columns(["anthology_id", "year"])}


def _acl(row: Row, years: dict[str, str]) -> Doc | None:
    year = years.get(row["anthology_id"], "")
    if not year.isdigit() or int(year) > 2021:
        return None
    return Doc(f"acl:{row['anthology_id']}", f"{year}-12-31", row["markdown"])


def _pubmed(row: Row, aux: Any) -> Doc | None:
    doc = _common_pile("pubmed")(row, None)
    if doc is None:
        return None
    text = re.sub(r"\[@[^\]]*\]|\{[^{}]*\}", "", doc.text)  # pandoc citation keys and attribute blocks
    return Doc(doc.doc_id, doc.created, text, doc.license)


def _cnn(row: Row, aux: Any) -> Doc | None:
    return Doc(f"cnn:{row['id']}", "2015-12-31", row["article"])  # collected 2007-2015; exact dates are not in the data


def _writingprompts(row: Row, aux: Any) -> Doc | None:
    text = detokenize(row["story"])
    return Doc(
        f"wp:{hashlib.sha1(text.encode()).hexdigest()[:16]}", "2018-12-31", text
    )  # r/WritingPrompts, Fan et al. 2018


def _usgpo(row: Row, aux: Any) -> Doc | None:
    created = iso_date(row.get("date"))
    if not date_ok(created) or created is None:
        return None
    return Doc(f"usgpo:{row['id']}", created, unquote_json(row["text"]), _meta_license(row))


def _enron(row: Row, aux: Any) -> Doc | None:
    created = iso_date(row.get("date"))
    if created is None:
        return None
    return Doc(f"enron:{row['message_id']}", created, clean_email(row["body"]))


def _wiki40b(row: Row, aux: Any) -> Doc | None:
    # Dumps from 2019-2020 per the Wiki-40B paper; the exact date is not in the data, so the end of 2020 is recorded.
    return Doc(f"wiki40b:{decode_literal(row['wikidata_id'])}", "2020-12-31", strip_wiki40b(row["text"]))


def _fineweb(prefix: str) -> Extractor:
    def extract(row: Row, aux: Any) -> Doc | None:
        if not dump_ok(row["dump"]):
            return None
        return Doc(f"{prefix}:{row['id']}", iso_date(row.get("date")) or dump_date(row["dump"]), row["text"])

    return extract


def _livedoor(row: Row, aux: Any) -> Doc | None:
    created = iso_date(row.get("date"))
    if not date_ok(created) or created is None:
        return None
    return Doc(f"livedoor:{row['url']}", created, f"{row['title']}\n\n{row['content']}")


FINEWEB_EDU_DUMPS = ("CC-MAIN-2019-18", "CC-MAIN-2020-16", "CC-MAIN-2021-17", LAST_PRE_CHATGPT_DUMP)
CC_BY_SA = "CC BY-SA 3.0 (Wikipedia)"
FINEWEB_LICENSE = "ODC-By 1.0 (FineWeb); underlying pages keep their own rights"
LIVEDOOR_PARQUET = "hf://datasets/shunk031/livedoor-news-corpus@refs%2Fconvert%2Fparquet/default/train/0000.parquet"

REGISTRY: tuple[Source, ...] = (
    Source(
        "arxiv",
        "common-pile/arxiv_papers",
        "en",
        "academic",
        "per paper (CC BY / CC0 / public domain)",
        1500,
        _arxiv,
        fmt="md",
        aux=_arxiv_accepted,
    ),
    Source(
        "pubmed",
        "common-pile/pubmed",
        "en",
        "academic",
        "per article (PMC open access, CC BY / CC0)",
        1000,
        _pubmed,
        fmt="md",
    ),
    Source(
        "acl",
        "KRLabsOrg/acl-anthology-md",
        "en",
        "academic",
        "ACL Anthology (CC BY 4.0 since 2016; CC BY-NC-SA before)",
        700,
        _acl,
        configs=("fulltext",),
        fmt="md",
        aux=_acl_years,
    ),
    Source(
        "cnn_dailymail",
        "abisee/cnn_dailymail",
        "en",
        "news",
        "Apache-2.0 (CNN/DailyMail; articles keep publisher rights)",
        1200,
        _cnn,
        configs=("3.0.0",),
        fmt="lines",
    ),
    Source(
        "writingprompts",
        "euclaise/writingprompts",
        "en",
        "creative",
        "Reddit user stories (WritingPrompts; research use)",
        1000,
        _writingprompts,
        fmt="lines",
    ),
    Source(
        "fineweb_edu",
        "HuggingFaceFW/fineweb-edu",
        "en",
        "web",
        FINEWEB_LICENSE,
        1200,
        _fineweb("fwedu"),
        configs=FINEWEB_EDU_DUMPS,
        fmt="lines",
    ),
    Source(
        "stackexchange",
        "common-pile/stackexchange",
        "en",
        "qa",
        "per post (CC BY-SA)",
        1000,
        _common_pile("se", STACKEXCHANGE_CUTOFF),
    ),
    Source("usgpo", "common-pile/usgpo", "en", "government", "Public domain (US government)", 400, _usgpo),
    Source(
        "enron",
        "corbt/enron-emails",
        "en",
        "email",
        "Enron corpus (public record via FERC); out-of-domain test only",
        300,
        _enron,
        size=(40, 600),
        forced_split="test",
    ),
    Source("wiki40b_ja", "google/wiki40b", "ja", "encyclopedia", CC_BY_SA, 1300, _wiki40b, configs=("ja",)),
    Source(
        "fineweb2_ja",
        "HuggingFaceFW/fineweb-2",
        "ja",
        "web",
        FINEWEB_LICENSE,
        1500,
        _fineweb("fw2ja"),
        configs=("jpn_Jpan",),
        fmt="lines",
    ),
    Source(
        "livedoor",
        "shunk031/livedoor-news-corpus",
        "ja",
        "news",
        "CC BY-ND 2.1 JP (livedoor News); private use only",
        700,
        _livedoor,
        data_files=LIVEDOOR_PARQUET,
        fmt="lines",
    ),
    Source("wiki40b_zh", "google/wiki40b", "zh", "encyclopedia", CC_BY_SA, 600, _wiki40b, configs=("zh-cn",)),
    Source(
        "fineweb2_zh",
        "HuggingFaceFW/fineweb-2",
        "zh",
        "web",
        FINEWEB_LICENSE,
        900,
        _fineweb("fw2zh"),
        configs=("cmn_Hani",),
        fmt="lines",
    ),
    Source("wiki40b_ko", "google/wiki40b", "ko", "encyclopedia", CC_BY_SA, 600, _wiki40b, configs=("ko",)),
    Source(
        "fineweb2_ko",
        "HuggingFaceFW/fineweb-2",
        "ko",
        "web",
        FINEWEB_LICENSE,
        900,
        _fineweb("fw2ko"),
        configs=("kor_Hang",),
        fmt="lines",
    ),
)


def scaled_target(source: Source, scale: float) -> int:
    return max(1, round(source.target * scale))


# ---------- streaming ----------


def open_stream(source: Source, config: str) -> Any:
    from datasets import load_dataset

    if source.data_files:
        ds = load_dataset("parquet", data_files=source.data_files, split="train", streaming=True)
    else:
        ds = load_dataset(source.hf_id, config, split=source.split, streaming=True)
    return ds.shuffle(seed=0, buffer_size=1000)  # shuffles shard order too, so rows span the whole dataset


@dataclass
class SourceResult:
    rows: list[HumanRow]
    scanned: int = 0
    error: str | None = None
    hit_scan_cap: bool = False


def collect(source: Source, target: int, stream: Callable[[str], Any] | None = None) -> SourceResult:
    """Stream until `target` passages are cut; a failure keeps the rows found so far and is reported."""
    open_ = stream or (lambda config: open_stream(source, config))
    result = SourceResult([])
    quota = -(-target // len(source.configs))
    try:
        aux = source.aux() if source.aux else None
        for config in source.configs:
            got = 0
            scan_cap = SCAN_FACTOR * quota + 5000
            scanned = 0
            for row in open_(config):
                if got >= quota:
                    break
                if scanned >= scan_cap:
                    result.hit_scan_cap = True
                    break
                scanned += 1
                doc = source.extract(row, aux)
                if doc is None or not doc.text.strip():
                    continue
                for i, text in enumerate(cut_passages(doc.text, source.lang, source.fmt, doc.doc_id, source.size)):
                    result.rows.append(
                        HumanRow(
                            id=f"{source.name}:{doc.doc_id}#{i}",  # wiki40b shares doc ids across languages
                            doc_id=doc.doc_id,
                            lang=source.lang,
                            domain=source.domain,
                            source=source.hf_id,
                            created=doc.created,
                            license=doc.license or source.license,
                            text=text,
                            split=source.forced_split or split_of(doc.doc_id),
                        )
                    )
                    got += 1
            result.scanned += scanned
    except Exception as e:  # one broken source must not lose the others; the error lands in the stats
        result.error = f"{type(e).__name__}: {e}"
    del result.rows[target + MAX_PASSAGES_PER_DOC :]  # per-config quotas round up; a doc may overshoot by < 3
    return result


# ---------- assembly and stats ----------


def canonicalise(rows: list[HumanRow]) -> list[HumanRow]:
    """Same text form as generate.py/label.py use for AI text (schema.canonical_text); drops rows left empty."""
    out = [replace(r, text=canonical_text(r.text)) for r in rows]
    return [r for r in out if r.text]


def dedupe(rows: list[HumanRow]) -> list[HumanRow]:
    seen: set[str] = set()
    out: list[HumanRow] = []
    for r in rows:
        key = hashlib.sha1(re.sub(r"\W+", "", r.text).lower().encode()).hexdigest()
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def percentiles(values: list[int]) -> dict[str, int]:
    if not values:
        return {}
    qs = statistics.quantiles(values, n=20, method="inclusive") if len(values) > 1 else [values[0]] * 19
    return {
        "min": min(values),
        "p5": round(qs[0]),
        "p25": round(qs[4]),
        "p50": round(qs[9]),
        "p75": round(qs[14]),
        "p95": round(qs[18]),
        "max": max(values),
    }


def build_stats(
    rows: list[HumanRow], results: Mapping[str, SourceResult], targets: Mapping[str, int]
) -> dict[str, Any]:
    def count(key: Callable[[HumanRow], str]) -> dict[str, int]:
        return dict(sorted(Counter(key(r) for r in rows).items()))

    kept = {r.id for r in rows}
    per_source: dict[str, Any] = {}
    for name, res in results.items():
        mine = [r for r in res.rows if r.id in kept]
        per_source[name] = {
            "target": targets[name],
            "passages": len(mine),
            "documents": len({r.doc_id for r in mine}),
            "scanned": res.scanned,
            "error": res.error,
            "hit_scan_cap": res.hit_scan_cap,
            "created_range": [min(r.created for r in mine), max(r.created for r in mine)] if mine else None,
            "words": percentiles([len(r.text.split()) for r in mine]),
            "chars": percentiles([len(r.text) for r in mine]),
        }
    return {
        "total": len(rows),
        "by_lang": count(lambda r: r.lang),
        "by_domain": count(lambda r: f"{r.lang}/{r.domain}"),
        "by_source": count(lambda r: r.source),
        "by_split": count(lambda r: r.split),
        "by_lang_split": count(lambda r: f"{r.lang}/{r.split}"),
        "sources": per_source,
    }


def write_parquet(rows: list[HumanRow], path: Path) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist([asdict(r) for r in rows]), path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scale", type=float, default=1.0, help="multiplies every source's target passage count")
    ap.add_argument("--only", nargs="+", metavar="SOURCE", help="build just these registry names")
    ap.add_argument("--name", default="human", help="output name under DATA_DIR (<name>.parquet, <name>_stats.json)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--force", action="store_true", help="ignore cached per-source results")
    args = ap.parse_args(argv)

    known = {s.name for s in REGISTRY}
    if args.only and (bad := set(args.only) - known):
        ap.error(f"unknown source(s) {sorted(bad)}; choose from {sorted(known)}")
    sources = [s for s in REGISTRY if not args.only or s.name in args.only]
    targets = {s.name: scaled_target(s, args.scale) for s in sources}
    parts = DATA_DIR / f"{args.name}.parts"
    started = time.time()

    def run(source: Source) -> SourceResult:
        cache = parts / f"{source.name}@{targets[source.name]}.json"
        if cache.exists() and not args.force:
            blob = json.loads(cache.read_text())
            return SourceResult(
                [HumanRow(**r) for r in blob["rows"]], blob["scanned"], blob["error"], blob["hit_scan_cap"]
            )
        t0 = time.time()
        res = collect(source, targets[source.name])
        print(
            f"{source.name}: {len(res.rows)}/{targets[source.name]} passages, scanned {res.scanned}, "
            f"{time.time() - t0:.0f}s{' ERROR ' + res.error if res.error else ''}",
            flush=True,
        )
        if res.error is None:  # failed sources are retried on the next run
            parts.mkdir(parents=True, exist_ok=True)
            cache.write_text(
                json.dumps(
                    {
                        "rows": [asdict(r) for r in res.rows],
                        "scanned": res.scanned,
                        "error": None,
                        "hit_scan_cap": res.hit_scan_cap,
                    }
                )
            )
        return res

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = dict(zip((s.name for s in sources), pool.map(run, sources), strict=True))
    rows = dedupe(canonicalise([r for res in results.values() for r in res.rows]))
    out = DATA_DIR / f"{args.name}.parquet"
    write_parquet(rows, out)
    stats = build_stats(rows, results, targets)
    stats["seconds"] = round(time.time() - started)
    (DATA_DIR / f"{args.name}_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"wrote {len(rows)} rows to {out}")
    return 1 if any(r.error for r in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
