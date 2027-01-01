# Development log

Decisions behind ai-text-score, newest last. Each entry names the evidence; scripts that reproduce a number
live in `analysis/` or `tools/`. Measurements are from an Apple M1 Max (64 GB) unless noted.

## 2026-12 Detector choice

- Candidates: Open Pangram EditLens (RoBERTa-large 355M and Llama-3.2-3B LoRA), sloptotal (23 engines), and
  hosted services (Pangram, GPTZero, Originality.ai, Winston). Hosted services were ruled out: drafts must not
  leave the machine.
- On a small local corpus (1 author's papers plus Claude-written controls) EditLens Llama separated the
  controls (ja 69-93, en 99-100) from intros of the author's 2025 human papers (24-48). EditLens RoBERTa could
  not detect Japanese controls (12-16): its 512-token input truncates most Japanese chunks. sloptotal flagged
  formulaic human Japanese (2 of 5 chunks above its 45 line).
- Decision: EditLens Llama as the only model; sloptotal stays an optional second column; RoBERTa dropped.

## 2026-12 Thresholds 35 / 50

- Full-document scoring of the 3 human papers gave 22 chunks, 4 of them >= 50 (57-64), all conclusions or
  bullet-heavy discussion. Controls scored 51-96. The ranges overlap, so `high` means "reread", never "AI".
- Revisit with `analysis/thresholds.py` on a larger labeled corpus.

## 2026-12 Inference backend

Measured on 126 paper chunks against the unmerged PEFT model in bf16 on MPS (`analysis/backends.py` reruns a
smaller version):

| Variant | s/chunk | max abs drift | band agreement |
|---|---|---|---|
| PEFT bf16 (reference) | 3.16 | - | - |
| LoRA merged, bf16 | 3.05 | 1.4 | 126/126 |
| LoRA merged, fp16 | 2.74 | 1.9 | 125/126 |
| MLX bf16 / fp16 / 8-bit | 3.38 / 3.82 / 3.81 | 1.6 / 2.0 / 1.6 | 124-125/126 |
| CPU fp32 (single 599-token chunk) | 44.4 | - | - |
| MPS fp16, batch 4 / 8 (padded to 1024) | 3.10 / 3.86 per seq | - | - |

- Inference is compute-bound: 8-bit weights did not help, and padding made batching slower.
- M1 GPUs lack native bf16, which is why fp16 wins on Apple hardware.
- ONNX Runtime was not pursued: on this Mac it runs on CPU, where even PyTorch fp32 is ~25x slower than MPS.
- Decision: publish the LoRA-merged model in fp16 and pick the backend at runtime: CUDA bf16 (fp16 without
  bf16 support), MPS fp16, CPU fp32 (`device.py`).

## 2026-12 Published merged model

- `tools/publish_merged.py build` merges the adapter in fp32 and casts to fp16; `push` uploads to
  `iamtatsuki05/Llama-3.2-3B-EditLens-merged` as a public, auto-approved gated repo that repeats Pangram's
  non-commercial agreement. The head is stored in `head.safetensors` because `LlamaForSequenceClassification`
  cannot hold the `NormedLinear` head.
- Parity of the built model against the unmerged PEFT bf16 model on the same 126 chunks: max abs drift 3.5,
  mean 0.35, band agreement 125/126. The bf16 reference carries its own rounding error.
- Loading the merged repo removes PEFT from runtime dependencies and the second (meta-llama) gate.

## 2026-12 Sentence attribution

- Two signals per sentence in a high chunk: occlusion (score drop when the sentence is cut out) and prefix
  delta (rise in the score of the text cut right after the sentence; one forward pass because the model is
  causal and reads the last token).
- Prototype (`analysis/explain_agreement.py` reruns it): occlusion finds sentences that add AI-ness on top of
  the rest; prefix delta finds formulaic openings that occlusion misses when later sentences repeat them.
  Correlation between the two was low to moderate, so both are shown (top 3 of each, positive only).
- Pitfalls found: re-joining sentences with spaces moved Japanese scores by ~20 points, so spans are cut by
  character offset; a chunk past 1024 tokens makes occlusion meaningless (the reference score is of a cut
  text), so truncated chunks are not explained.

## 2026-12 Chunking by tokens, any language

- Character budgets per language (ja 900 / en 1500) became model-token budgets: target 650, cap 1000, minimum
  30. The target sits inside the token range the thresholds were observed at (ja ~700-850, en ~350-700).
- Language labels (ja, zh, ko, en, other) come from script ratios plus English stopwords; they decide which
  rule tool runs and keep chunks single-language. Sentence splitting uses full-width terminators anywhere and
  ASCII terminators only before whitespace.

## 2026-12 Settings analysis (`analysis/`)

Corpus: 3 human-assumed Japanese papers (18 chunks), 2 Claude-written controls (ja, en), 3 unlabeled papers.
Timings were taken while another job kept the machine swapping, so treat seconds as indicative.

- `thresholds.py`: human false-positive rate 33% at 35, 17% at 40, 11% at 50, 0% at 55; both controls (97, 100)
  detected at every threshold. The rule "MID = FPR <= 25%, HIGH = FPR <= 10%" gives 40 / 55. Kept 35 / 50:
  18 human chunks, all Japanese, no English human text. Treat 40 / 55 as the hypothesis to test next.
- `chunk_size.py` (targets 300 / 450 / 650 / 900 tokens): smaller chunks raise maxima and create more high
  chunks (thesis max 57.7 at 300 vs 49.9 at 650); 900 moved 4 of 8 thesis chunks across a band. Cost per 1k
  tokens was flat (5.8-7.4 s). Kept 650.
- `backends.py` (6 chunks, published weights, reference CPU fp32): MPS fp16 max drift 0.05 (mean 0.02), MPS
  fp32 0.00, bands identical; 3.2 s/chunk on MPS fp16 vs 7.3 on CPU fp32 for these short chunks. Inferred, not
  measured: most of the 3.5-point gap to the unmerged bf16 adapter is the bf16 reference's own rounding.
- `explain_agreement.py` (4 high chunks): after fixing the first sentence's baseline (below), Pearson between
  prefix and occlusion deltas averaged 0.51 (-0.13 to 0.85); top-1 agreement 50%, top-3 overlap 58%. They still
  disagree often enough that the union of both lists stays. Occlusion costs 28-62 s per
  chunk (one pass per sentence) against 3-6 s for the prefix pass; top_k only limits what is shown. Kept 3.

## 2026-12 Review fixes

An independent review found, among others:
- The first sentence's prefix delta used 100/3 as the empty-prefix score; the model actually scores a BOS-only
  input at 48.4, which inflated first sentences by ~15 points. The baseline is now the model's own BOS score.
- A language change ended a chunk, so Japanese text with English quotes produced chunks far below 650 tokens.
  Chunks now ignore language boundaries and are labelled by their dominant language.
- A failing optional rule tool aborted the run after the model had loaded; it now warns and scoring continues.
- Non-UTF-8 text was read with errors ignored and scored as garbage; it is now rejected.
- `.odt` and `.rtf` were advertised but markitdown cannot convert them; they were removed.
- The gate had an extra checkbox (no enforcement use) that could count as an added restriction under CC BY-NC-SA
  section 2(a)(5)(C); it was removed and the wish kept as a request in the card.
- The detector now pins the Hub revision so weights and head always come from one snapshot.
