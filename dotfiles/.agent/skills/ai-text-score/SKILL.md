---
name: ai-text-score
description: Score the AI-likeness of the user's own draft (papers, articles, reports, any language; Markdown, LaTeX, UTF-8 text, .docx, .pdf, .pptx, .xlsx, .html, .epub) per chunk with a local Open Pangram EditLens model, show which sentences push a high score up plus rule-based hints, and revise only the passages that read as generic. Use when the user wants a detector number, e.g. "measure how AI-like this is", "Pangram-style score", "check AI detection before I submit", "which paragraphs would a detector flag". Not for judging someone else's authorship, for edits whose only aim is evading detectors, or for plain prose polishing without a score (use natural-japanese or no-ai-slop).
---

# AI text score

The CLI splits a draft into chunks, scores each from 0 to 100 with a local Open Pangram EditLens model (higher = more AI-like), and for high chunks lists the sentences that raise the score and any rule-based hints. Treat the score as a pointer to where to reread, not as a verdict. Human writing can score high (see `references/calibration.md`), and edits tuned to a detector make prose worse and do not transfer to other detectors.

## Prerequisites

- `uv` on PATH. The CLI is a uv project at `apps/ai-text-score/` next to this file; `uv run --project` installs its dependencies on first use.
- A Hugging Face login (`hf auth login`) whose account accepted the terms at [iamtatsuki05/Llama-3.2-3B-EditLens-merged](https://huggingface.co/iamtatsuki05/Llama-3.2-3B-EditLens-merged). Accepting is the user's own action and sends the repo owner their name, institution, country and intended use. If loading fails, the CLI prints these steps; relay them.
- First run downloads about 6.5 GB. The backend is chosen automatically: CUDA (bf16, or fp16 without bf16 support), Apple MPS (fp16), otherwise CPU (fp32, about 13 GB RAM and tens of seconds per chunk).
- `.docx`, `.pdf`, `.pptx`, `.xlsx`, `.html` and `.epub` are converted to Markdown with the bundled markitdown library; the converted file is kept in a temporary directory (its path is printed) so line numbers can be looked up. For Google Docs, export as `.docx` first (File > Download, or a Drive export). Plain text must be UTF-8; other encodings are rejected rather than guessed.
- Scoring runs locally; the draft is never uploaded.
- License: the model is CC BY-NC-SA 4.0 (non-commercial) on top of the Llama 3.2 Community License. Before using it on work deliverables, confirm with the user that this is allowed. Pangram also asks (as a request, not a license term) that it not be used to police AI use in schools or workplaces.

## Steps

1. Score the draft.

   ```bash
   uv run --project <skill-dir>/apps/ai-text-score ai-text-score draft.md --json draft.score.json
   uv run --project <skill-dir>/apps/ai-text-score ai-text-score report.docx
   uv run --project <skill-dir>/apps/ai-text-score ai-text-score draft.md --per-paragraph
   ```

   Chunks are about 650 model tokens; a chunk may mix languages and is labelled by its dominant one. The table shows each chunk's source `line` (for converted documents, the line in the converted Markdown whose path is printed), language, score and band. Short documents that fit in one or two chunks need `--per-paragraph` to locate the problem; scores of short paragraphs are noisy, so use them only as location hints. A chunk marked `(truncated)` holds a single sentence longer than the 1024-token model limit; its tail was not scored and it gets no sentence analysis. Split that sentence in the source if it matters.

2. Read the bands as an order of rereading, not as pass or fail.

   - `low` (< 35): leave it.
   - `mid` (35-50): common in human writing too. Reread only if the user asked for polishing.
   - `high` (>= 50): reread. Claude-written controls scored 97-100, but human papers also reached 50-53 in conclusions and bulleted discussion (2 of 18 chunks).

3. For each high chunk, read the listed sentences and rule hints, then confirm in the source what makes the passage generic. `occl` is how much the score drops when the sentence is removed; `prefix` is how much it rose when the sentence was read. Rule hints come from the `natural-japanese` linter (Japanese) and the `stop-slop` phrase dictionary (English) when available. Treat matches as suggestions. Typical causes:

   - Empty openings and wrap-ups ("In recent years X has attracted attention", "is expected to contribute").
   - Abstract nouns without numbers, conditions, names or comparisons.
   - Triplets and parallel clauses everywhere; every paragraph the same length and shape.
   - Emphasis without evidence ("crucial", "significantly", "comprehensive").

   If rereading finds nothing concrete, leave the passage. Conclusions and lists score high by structure, and breaking them up hurts readability.

4. Rewrite only the passages with a concrete problem, following the writing skill that fits the document (`natural-japanese` or `japanese-tech-writing` for Japanese, `no-ai-slop` for English). Use their phrase lists and rewrite guidance; their full workflows are not required. Keep numbers, citations, names, claim strength and conditions; add no facts. When the passage is generic because facts are missing (numbers, scope, baselines) and the source does not have them, do not invent them; list what the author should add.

5. Rescore the rewritten passages once and compare. Match chunks by `line` or with `--per-paragraph`, because chunk boundaries move when text length changes. Locating runs with `--per-paragraph` do not count as the rescore. Keep a rewrite that reads better even if the score did not drop; never rewrite again only to move the score.

6. Report per chunk the line, score and band; for each rewrite the before and after score and what changed; and every high chunk left as is with the reason (nothing concrete found, facts needed from the author). Say that the score is a reference value and not proof of who wrote the text.

## Do not

- Edit to lower the score: inject typos or spelling variants, swap words at random, insert invisible or look-alike characters, or scramble word order. It burdens readers and degrades the text.
- Call someone else's text AI-written on the strength of the score. Human writing scores high too, and a false accusation does real harm.
- Read non-English scores with English-level confidence. Pangram validated EditLens in English only; local checks covered Japanese and English.

## Optional: sloptotal as a second opinion

Only if the user wants another detector's view: with a running [sloptotal](https://github.com/pablocaeg/sloptotal) server, add `--sloptotal http://localhost:8000` for one more column (flagged above 45, `n/a` if the server fails). sloptotal tends to flag formulaic human Japanese, so weigh EditLens first. Starting the server (Docker, about 12 GB RAM) is the user's decision; this skill does not start it.

## Development

Code, tests, analysis scripts for thresholds, chunk size and backends, the model publishing tool, and the development log live in `apps/ai-text-score/` (see its README).
