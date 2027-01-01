import pytest
import torch

from ai_text_score.device import Backend, select_backend


def _patch(monkeypatch: pytest.MonkeyPatch, cuda: bool, mps: bool, bf16: bool = False) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: cuda)
    monkeypatch.setattr(torch.cuda, "is_bf16_supported", lambda: bf16, raising=False)
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: mps)


@pytest.mark.parametrize(
    ("cuda", "mps", "bf16", "expected"),
    [
        (True, True, True, Backend("cuda", torch.bfloat16)),
        (True, False, False, Backend("cuda", torch.float16)),
        (False, True, False, Backend("mps", torch.float16)),
        (False, False, False, Backend("cpu", torch.float32)),
    ],
)
def test_select_backend(monkeypatch: pytest.MonkeyPatch, cuda: bool, mps: bool, bf16: bool, expected: Backend) -> None:
    _patch(monkeypatch, cuda, mps, bf16)
    assert select_backend() == expected
