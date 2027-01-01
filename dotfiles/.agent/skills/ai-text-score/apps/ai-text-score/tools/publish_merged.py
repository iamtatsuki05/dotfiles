"""Build the LoRA-merged EditLens model in the layout the detector loads, and optionally push it to the Hub.

    uv run python tools/publish_merged.py build OUT_DIR
    uv run python tools/publish_merged.py push OUT_DIR --repo iamtatsuki05/Llama-3.2-3B-EditLens-merged

`build` needs access to meta-llama/Llama-3.2-3B and pangram/editlens_Llama-3.2-3B. `push` creates a public,
auto-approved gated repo that asks for the same non-commercial agreement as Pangram's original.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import torch
from huggingface_hub import HfApi, hf_hub_download
from peft import PeftModel
from safetensors import safe_open
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from ai_text_score.detector import MODEL_REPO, NormedLinear, save_layout

ADAPTER = "pangram/editlens_Llama-3.2-3B"
BASE = "meta-llama/Llama-3.2-3B"
# fp16 runs natively on CUDA and Apple GPUs (M1 has no bf16); the detector upcasts to fp32 on CPU.
DTYPE = torch.float16
CARD = Path(__file__).with_name("model_card.md")


def build(out: Path) -> None:
    revision = HfApi().model_info(ADAPTER).sha
    adapter = hf_hub_download(ADAPTER, "adapter_model.safetensors", revision=revision)
    with safe_open(adapter, framework="pt") as f:
        n = next(f.get_tensor(k).shape[0] for k in f.keys() if "score" in k and "linear.weight" in k)  # noqa: SIM118
    tok = AutoTokenizer.from_pretrained(BASE)
    tok.pad_token = tok.pad_token or tok.eos_token
    # Merge in fp32 on CPU so rounding happens once, at the final cast.
    model = AutoModelForSequenceClassification.from_pretrained(BASE, num_labels=n, dtype=torch.float32)
    model.config.pad_token_id = tok.pad_token_id
    model.score = NormedLinear(model.config.hidden_size, n, torch.float32)
    merged = PeftModel.from_pretrained(model, ADAPTER, revision=revision).merge_and_unload().to(DTYPE)
    out.mkdir(parents=True, exist_ok=True)
    save_layout(merged, tok, n, out)
    shutil.copy(hf_hub_download(BASE, "LICENSE.txt"), out / "LLAMA_3.2_LICENSE.txt")
    (out / "NOTICE").write_text(
        "Llama 3.2 is licensed under the Llama 3.2 Community License, "
        "Copyright © Meta Platforms, Inc. All Rights Reserved.\n"
    )
    (out / "LICENSE.md").write_text(
        "This merged model combines two licensed works.\n\n"
        f"- EditLens adapter by Pangram Labs ({ADAPTER}): CC BY-NC-SA 4.0, "
        "https://creativecommons.org/licenses/by-nc-sa/4.0/ .\n"
        "  This merged model is distributed under the same license.\n"
        f"- Base model ({BASE}): Llama 3.2 Community License, see LLAMA_3.2_LICENSE.txt and NOTICE.\n"
    )
    (out / "README.md").write_text(CARD.read_text().replace("{adapter_revision}", str(revision)))
    print(f"built {out} from {ADAPTER}@{revision} on {BASE} ({DTYPE})")


def push(out: Path, repo: str) -> None:
    api = HfApi()
    api.create_repo(repo, repo_type="model", private=False, exist_ok=True)
    api.update_repo_settings(repo, gated="auto")
    api.upload_folder(repo_id=repo, folder_path=str(out), commit_message="Upload LoRA-merged EditLens (fp16)")
    print(f"pushed {out} to https://huggingface.co/{repo}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").add_argument("out", type=Path)
    p = sub.add_parser("push")
    p.add_argument("out", type=Path)
    p.add_argument("--repo", default=MODEL_REPO)
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.out)
    else:
        push(a.out, a.repo)


if __name__ == "__main__":
    main()
