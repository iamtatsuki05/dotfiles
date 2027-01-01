---
license: other
license_name: cc-by-nc-sa-4.0-and-llama3.2
license_link: LICENSE.md
base_model:
- meta-llama/Llama-3.2-3B
- pangram/editlens_Llama-3.2-3B
pipeline_tag: text-classification
tags:
- ai-text-detection
- editlens
- llama
extra_gated_heading: Non-commercial use only
extra_gated_description: >-
  This is a merged copy of Pangram Labs' EditLens adapter, released under CC BY-NC-SA 4.0.
  Access mirrors the original repository's agreement.
extra_gated_fields:
  First Name: text
  Last Name: text
  Institution: text
  Country: country
  How do you intend to use this model?: text
  I agree to use this model for non-commercial use ONLY: checkbox
---

# Llama-3.2-3B-EditLens-merged

Built with Llama.

This repository is [pangram/editlens_Llama-3.2-3B](https://huggingface.co/pangram/editlens_Llama-3.2-3B)
(adapter revision `{adapter_revision}`) merged into
[meta-llama/Llama-3.2-3B](https://huggingface.co/meta-llama/Llama-3.2-3B) and stored in fp16. Nothing was
retrained. Merging removes the PEFT dependency and the second gated download, so the model loads in one step.

EditLens is Pangram Labs' open AI-text detector ([Introducing Open Pangram](https://www.pangram.com/blog/introducing-open-pangram),
[code](https://github.com/pangramlabs/EditLens)). It predicts 4 buckets from human-written to AI-generated.
Score = expected bucket / 3, from 0 (human) to 1 (AI).

## Files

- `model.safetensors`, `config.json`, tokenizer files: the merged `LlamaForSequenceClassification` backbone.
- `head.safetensors`: the trained classification head (`LayerNorm` → `Linear(3072, 4, bias=False)`), stored apart
  because the stock class cannot hold it. Apply it to the hidden state of the last token.
- `meta.json`: number of buckets.

## Usage

Load the backbone with `AutoModelForSequenceClassification.from_pretrained`, then apply `head.safetensors`
(`LayerNorm` then `Linear`) to the last token's hidden state and take softmax-weighted bucket / 3. The
`ai-text-score` CLI does this, picks CUDA, Apple MPS or CPU, scores text per chunk and points at the sentences
behind a high score.

## Differences from the original

- The adapter is merged in fp32 and the result cast to fp16. The official inference script quantizes the base
  to 4-bit with bitsandbytes instead. On 126 paper chunks the merged fp16 model differs from the unmerged bf16
  adapter by at most 3.5 score points (mean 0.35) and agrees on the 35/50 bands in 125 of 126 chunks.
  That reference is itself bf16: against a CPU fp32 run of this repository's weights, fp16 on Apple MPS drifts
  at most 0.05 points (6 chunks).
- Pangram evaluated EditLens on English only. Scores on other languages are unvalidated.

## License

- Adapter and this merged model: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
  Non-commercial use only; derivatives must keep the same license. Credit: Pangram Labs.
- Base model: Llama 3.2 Community License, included as `LLAMA_3.2_LICENSE.txt`, with the required `NOTICE`.
- Pangram asks that the model not be used to enforce AI-use policies in education or the workplace. This is
  a request, not a license condition. A detector score is not proof of authorship.
- Provided as is, without warranties, as stated in Section 5 of CC BY-NC-SA 4.0.
