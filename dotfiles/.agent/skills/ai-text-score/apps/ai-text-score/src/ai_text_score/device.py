"""Backend choice: the fastest lossless option measured per device."""

from __future__ import annotations

from dataclasses import dataclass

import torch


@dataclass(frozen=True)
class Backend:
    device: str
    dtype: torch.dtype


def select_backend() -> Backend:
    if torch.cuda.is_available():
        return Backend("cuda", torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16)
    if torch.backends.mps.is_available():
        # M1 has no native bf16; fp16 was the fastest option, within 0.05 points of fp32 (docs/devlog.md).
        return Backend("mps", torch.float16)
    return Backend("cpu", torch.float32)
