from __future__ import annotations

from pathlib import Path

import pytest
import torch

from ml.inference.engine import SegmentationEngine
from ml.models.segformer import MIT_B1_WEIGHTS, SEGFORMER_ARCH, SegFormerB1
from ml.training.ema import EMA
from ml.training.train import TrainingConfig, build_model, build_optimizer, save_checkpoint


def test_segformer_checkpoint_roundtrip_and_ema(tmp_path: Path) -> None:
    pytest.importorskip("transformers")
    model = build_model(SEGFORMER_ARCH, 7, 0, False, None)
    assert isinstance(model, SegFormerB1)
    config = TrainingConfig(data_root="unused", model_arch=SEGFORMER_ARCH)
    optimizer = build_optimizer(model, config)
    backbone = {id(p) for p in model.encoder.parameters()}
    assert backbone == {id(p) for p in optimizer.param_groups[0]["params"]}
    assert {id(p) for p in optimizer.param_groups[1]["params"]} == {
        id(p) for p in model.parameters() if id(p) not in backbone
    }
    ema = EMA(model)
    assert model.aux1.bias is not None
    with torch.no_grad():
        model.aux1.bias.add_(1.0)
    path = tmp_path / "best_checkpoint.pt"
    save_checkpoint(path, model, ema, optimizer, config, 0, 0.0, {}, {})
    stored = torch.load(path, weights_only=True)
    assert torch.equal(stored["training_model_state"]["aux1.bias"], model.aux1.bias)
    assert not torch.equal(stored["model_state"]["aux1.bias"], model.aux1.bias)
    engine = SegmentationEngine.from_checkpoint(path, device="cpu")
    assert engine.metadata.arch == "SegFormerB1"
    inputs = torch.rand(1, 3, 65, 83)
    with torch.no_grad():
        ema.apply_shadow(model)
        expected = model.eval()(inputs)
        restored = engine._model.eval()(inputs)
    for a, b in zip(expected, restored, strict=True):
        torch.testing.assert_close(a, b)
    assert [tuple(t.shape) for t in restored] == [(1, 7, 65, 83), (1, 7, 17, 21), (1, 7, 9, 11)]


@pytest.mark.skipif(not MIT_B1_WEIGHTS.is_dir(), reason="local NVIDIA weights absent")
def test_offline_encoder_transfer_preserves_fresh_head(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("transformers")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE", "1")
    torch.manual_seed(42)
    first = SegFormerB1(weights_path=MIT_B1_WEIGHTS)
    torch.manual_seed(2024)
    second = SegFormerB1(weights_path=MIT_B1_WEIGHTS)
    for name, tensor in first.encoder.state_dict().items():
        assert torch.equal(tensor, second.encoder.state_dict()[name])
    assert not torch.equal(
        first.decode_head.classifier.weight, second.decode_head.classifier.weight
    )


@pytest.mark.skipif(not MIT_B1_WEIGHTS.is_dir(), reason="local NVIDIA weights absent")
def test_offline_mit_b1_load_has_zero_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    transformers = pytest.importorskip("transformers")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE", "1")
    config = transformers.SegformerConfig.from_pretrained(MIT_B1_WEIGHTS, local_files_only=True)
    state = torch.load(MIT_B1_WEIGHTS / "pytorch_model.bin", map_location="cpu", weights_only=True)
    model, info = transformers.SegformerForImageClassification.from_pretrained(
        None,
        config=config,
        state_dict=state,
        local_files_only=True,
        output_loading_info=True,
    )
    assert list(info.get("missing_keys", [])) == []
    assert list(info.get("unexpected_keys", [])) == []
    assert list(info.get("mismatched_keys", [])) == []
    assert len(model.segformer.state_dict()) == 192
    # Our wrapper must also load the encoder strictly.
    wrapped = SegFormerB1(weights_path=MIT_B1_WEIGHTS)
    assert len(wrapped.encoder.state_dict()) == 192
