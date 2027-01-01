"""Open Pangram EditLens (Llama-3.2-3B + LoRA adapter) as a local AI-likeness scorer."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import torch
from huggingface_hub import hf_hub_download
from huggingface_hub.errors import GatedRepoError
from safetensors.torch import load_file, save_file
from transformers import AutoModelForSequenceClassification, AutoTokenizer
from transformers.utils import logging as hf_logging

from ai_text_score.device import Backend, select_backend
from ai_text_score.types import ModelAccessError, ModelScore

# LoRA-merged EditLens published for fast, single-gate loading; tools/publish_merged.py builds it.
MODEL_REPO = "iamtatsuki05/Llama-3.2-3B-EditLens-merged"
# Pinned so the weights and head always come from the same snapshot the bands were checked against.
MODEL_REVISION = "907405ce8647fc4dca3d0bff7572a0894db9138b"
MAX_LEN = 1024


class NormedLinear(torch.nn.Module):  # same head as EditLens scripts/train.py
    def __init__(self, hidden: int, labels: int, dtype: torch.dtype) -> None:
        super().__init__()
        self.norm = torch.nn.LayerNorm(hidden, dtype=dtype)
        self.linear = torch.nn.Linear(hidden, labels, bias=False, dtype=dtype)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out: torch.Tensor = self.linear(self.norm(x))
        return out


def _normalise(text: str) -> str:
    # Must keep the length so character offsets stay valid; a few characters (e.g. "İ") grow when lowercased.
    return "".join(c if len(low := c.lower()) != 1 else low for c in text).replace("\n", " ")


def _access_error(e: Exception) -> ModelAccessError:
    first = (str(e).splitlines() or [repr(e)])[0]
    return ModelAccessError(
        f"could not load {MODEL_REPO}: {first}\n"
        f"  If this is an access error:\n"
        f"  1. `hf auth login` with your Hugging Face account\n"
        f"  2. accept the terms at https://huggingface.co/{MODEL_REPO}"
    )


def save_layout(model: Any, tokenizer: Any, n_buckets: int, dest: Path) -> None:
    """Write the directory layout `EditLensDetector.load` reads: HF model + tokenizer, the trained head
    in head.safetensors (the base class cannot hold a NormedLinear head), and meta.json."""
    model.save_pretrained(dest)
    tokenizer.save_pretrained(dest)
    head = {k: v.detach().cpu().contiguous() for k, v in model.score.state_dict().items()}
    save_file(head, str(dest / "head.safetensors"))
    (dest / "meta.json").write_text(json.dumps({"n_buckets": n_buckets}, indent=1))


class EditLensDetector:
    def __init__(
        self, model: Any, tokenizer: Any, head: NormedLinear, device: str, n_buckets: int, max_length: int = MAX_LEN
    ) -> None:
        model.score = head
        self._model = model.to(device).eval()
        self._head = head
        self._tok = tokenizer
        self._device = device
        self._n = n_buckets
        self.max_length = max_length

    @classmethod
    def load(cls, repo: str | Path = MODEL_REPO, backend: Backend | None = None) -> EditLensDetector:
        """Load from the Hub (or a local directory with the same layout) onto `backend`, by default the best
        one on this machine."""
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        # The base class warns about a freshly initialised `score` head; the trained head replaces it below.
        hf_logging.set_verbosity_error()  # type: ignore[no-untyped-call]
        hf_logging.disable_progress_bar()  # type: ignore[no-untyped-call]
        backend = backend or select_backend()
        try:
            local = Path(repo)
            revision = None if local.is_dir() else MODEL_REVISION if repo == MODEL_REPO else "main"
            if local.is_dir():
                head_path, meta_path = local / "head.safetensors", local / "meta.json"
            else:
                head_path = Path(hf_hub_download(str(repo), "head.safetensors", revision=revision))
                meta_path = Path(hf_hub_download(str(repo), "meta.json", revision=revision))
            n = int(json.loads(meta_path.read_text())["n_buckets"])
            model = AutoModelForSequenceClassification.from_pretrained(repo, dtype=backend.dtype, revision=revision)
            tok = AutoTokenizer.from_pretrained(repo, revision=revision)
        except (GatedRepoError, OSError) as e:  # transformers re-raises gated-repo errors as OSError
            raise _access_error(e) from e
        head = NormedLinear(model.config.hidden_size, n, backend.dtype)
        head.load_state_dict(load_file(str(head_path)))
        return cls(model, tok, head, backend.device, n)

    def count_tokens(self, text: str) -> int:
        return len(self._tok(_normalise(text))["input_ids"])

    def _to_score(self, logits: torch.Tensor) -> torch.Tensor:
        probs = torch.softmax(logits.float(), -1)
        buckets = torch.arange(self._n, device=probs.device)
        return 100 * (probs * buckets).sum(-1) / (self._n - 1)

    @torch.inference_mode()
    def score(self, text: str) -> ModelScore:
        enc = self._tok(_normalise(text), return_tensors="pt")
        truncated = int(enc["input_ids"].shape[1]) > self.max_length
        enc = {k: v[:, : self.max_length].to(self._device) for k, v in enc.items()}
        value = float(self._to_score(self._model(**enc).logits)[0])
        return ModelScore(value, truncated)

    @torch.inference_mode()
    def prefix_scores(self, text: str, ends: list[int]) -> list[float]:
        enc = self._tok(
            _normalise(text),
            truncation=True,
            max_length=self.max_length,
            return_offsets_mapping=True,
            return_tensors="pt",
        )
        offsets = enc.pop("offset_mapping")[0].tolist()
        hidden = self._model.model(**enc.to(self._device)).last_hidden_state[0]
        # Causal attention: the hidden state of the last token inside the prefix is the prefix's own state.
        # Offset end 0 is a special token (BOS), never a prefix end.
        idx = []
        for end in ends:
            inside = [i for i, (_, y) in enumerate(offsets) if 0 < y <= end]
            idx.append(inside[-1] if inside else 0)
        return [float(v) for v in self._to_score(self._head(hidden[idx]))]
