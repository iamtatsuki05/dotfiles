# ai-text-score

CLI behind the `ai-text-score` skill (see `../../SKILL.md` for how agents use it). It scores a draft per chunk
with a LoRA-merged Open Pangram EditLens model, explains high chunks sentence by sentence, and attaches rule
hints from the `natural-japanese` linter and the `stop-slop` phrase dictionary.

```bash
uv run ai-text-score draft.md            # from this directory
uv run ai-text-score --help
```

## Layout

- `src/ai_text_score/`
  - `types.py`: shared data shapes.
  - `extract.py`: documents to chunks (markitdown conversion, LaTeX/Markdown cleanup, token-sized chunks).
  - `device.py`: backend choice.
  - `detector.py`: model loading, scores, prefix scores.
  - `explain.py`: sentence attribution.
  - `rules.py`: rule hints.
  - `sloptotal.py`: optional second detector.
  - `report.py`, `cli.py`: output and entry point.
- `tests/`: pytest; no network, no 3B model (a tiny random Llama stands in).
- `analysis/`: scripts that justify settings (thresholds, chunk size, backends, attribution agreement).
  The private corpus list is `~/.cache/ai-text-score/analysis/corpus.json`; results go to `~/.cache/ai-text-score/analysis/results/`. Nothing about your documents is written inside the repo.
- `tools/publish_merged.py`: builds and publishes the merged model.
- `docs/devlog.md`: decisions and the measurements behind them.

## Analysis

```bash
uv run python analysis/thresholds.py        # band thresholds from a labeled corpus (~/.cache/ai-text-score/analysis/corpus.json)
uv run python analysis/chunk_size.py --names <doc> ...
uv run python analysis/backends.py -n 12    # speed and drift per device/dtype against CPU fp32
uv run python analysis/explain_agreement.py
```

A corpus is JSON: `[{"path": ..., "label": "human" | "ai" | "unknown", "name": ...}]`.

## Checks

```bash
uv run pytest
uv run mypy
uv run ruff check .
uv run ruff format --check .
```
