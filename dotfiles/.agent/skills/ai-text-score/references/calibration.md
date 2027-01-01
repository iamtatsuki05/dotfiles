# Calibration notes (2026-12)

Why the bands are 35 / 50. This is a small check on one author's papers and Claude-written controls, not a
general accuracy claim. Rerun and extend it with `apps/ai-text-score/analysis/thresholds.py`.

## Setup

- Assumed human: three Japanese documents from 2025 (thesis, conference paper, research summary). The label
  comes from when they were written, not from ground truth.
- Controls: Claude-written Japanese paragraphs (four) and English paragraphs (two).
- Compared: EditLens Llama (this skill), EditLens RoBERTa (`pangram/editlens_roberta-large`), and sloptotal.

## Results (0-100, higher = more AI-like)

Whole documents scored with this tool (650-token chunks, published model; `analysis/thresholds.py`):

| Document | Chunks | Range | >= 50 |
|---|---|---|---|
| Thesis | 10 | 12.6-49.9 | 0 |
| Conference paper | 5 | 18.0-53.4 | 1 (conclusion) |
| Research summary | 3 | 17.8-50.5 | 1 (bulleted discussion) |
| Claude control, Japanese | 1 | 97.0 | 1 |
| Claude control, English | 1 | 100.0 | 1 |

Share of the 18 human chunks at or above a threshold: 33% at 35, 17% at 40, 11% at 50, 0% at 55.

Three detectors on two intro chunks per document, from an earlier character-based chunking (one chunk for the
short summary; values do not match the table above):

| Text | EditLens Llama | EditLens RoBERTa | sloptotal |
|---|---|---|---|
| Assumed human (5 chunks) | 24-48 | 22-31 | 16-56 (2 above 45) |
| Claude control, Japanese | 69-93 | 12-16 (missed) | 78-97 |
| Claude control, English | 99-100 | 97-99 | 81-82 |

## Reading

- EditLens Llama detected the controls in both languages, so it is the scorer.
- Human writing also reached 50-53 in a conclusion and a bulleted discussion: 2 of 18 chunks were at 50 or more,
  and smaller chunks push human maxima up (57-59 at 300 tokens). The ranges can overlap, so `high` marks a
  passage to reread and never decides authorship. A 40 / 55 split fits this corpus better but rests on 18
  Japanese chunks; it is the hypothesis to test with more data.
- EditLens RoBERTa cannot detect Japanese (its 512-token input truncates most Japanese chunks); unused.
- sloptotal rated formulaic Japanese as AI-leaning, so it is only an optional second opinion.
- Papers co-written with AI and then edited heavily scored mostly human on all three detectors. A low score
  does not prove human authorship.
- Only Japanese and English were checked locally. Other languages run but are uncalibrated.

## Differences from the official implementation

- Official inference quantizes the base to 4-bit with bitsandbytes on CUDA. This tool uses the LoRA-merged
  model in fp16 (bf16 on CUDA with bf16 support, fp32 on CPU), so scores can differ slightly; on 126 chunks the
  published fp16 model was within 3.5 points (mean 0.35) of the unmerged bf16 adapter, same band in 125.
  Against a CPU fp32 run of the published weights, fp16 on MPS drifted at most 0.05 points (6 chunks), which
  suggests (not measured directly) that most of that gap comes from the bf16 reference.
- Preprocessing drops `remove_ai_header` and `remove_think_tag` from the official `clean_text`. Both target
  chat-model preambles; on drafts they either delete real text or do nothing.
