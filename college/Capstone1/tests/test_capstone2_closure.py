"""Regression checks for the optional Capstone2 paths using synthetic inputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
import torch
from torch import nn
from torch.amp.grad_scaler import GradScaler

import ml.training.train as trainer
from ml.evaluation.calibration import CrossFitTemperature
from ml.evaluation.compare_runs import pair_counts
from ml.evaluation.resolution import evaluation_logits
from ml.evaluation.small_damage import SizeMetrics
from ml.training.ema import EMA
from ml.training.label_overrides import apply_override, read_overrides
from ml.training.loss import ClassWeights, auxiliary_objective, dice_focal_loss
from ml.training.train import (
    NonFiniteBudget,
    TrainingConfig,
    WarmupCosineLR,
    restore_training_state,
    save_checkpoint,
)


def test_size_domains_and_small_components() -> None:
    truth = np.zeros((8, 8), dtype=int)
    truth[1:3, 1:3] = 3
    truth[5:, 5:] = 1
    pred = truth.copy()
    pred[1, 1:3] = 0
    pred[0, 7] = 3
    sizes = SizeMetrics(5, 8)
    sizes.update(pred, truth, np.stack((truth == 3, truth == 1)), np.array([3, 1]), [4, 9])
    summary: Any = sizes.summary()
    assert summary["per_class"]["3"]["small_instance_pixel_recall"] == 0.5
    assert summary["per_class"]["3"]["small_instance_detection_rate"] == 1
    assert summary["per_class"]["3"]["small_component_precision"] == 0.5
    assert summary["size_stratified_iou"]["small"]["foreground_miou"] == 0.5
    assert summary["size_stratified_iou"]["large"]["foreground_miou"] == 1


def test_native_tiling_stitches_overlap_and_restores_reference_shape() -> None:
    shape = (32, 32)
    images = torch.ones(1, 3, *shape)
    raw = np.full((346, 518, 3), 255, dtype=np.uint8)

    def predict(tensor: torch.Tensor) -> torch.Tensor:
        return tensor[:, :1].expand(-1, 7, -1, -1).contiguous()

    tiled = evaluation_logits(images, [raw], "native", predict)
    assert tiled.shape == (1, 7, *shape)
    torch.testing.assert_close(tiled, torch.ones_like(tiled))
    torch.testing.assert_close(evaluation_logits(images, None, 64, predict), tiled)


@pytest.mark.parametrize("name", ["tversky", "focal_tversky"])
def test_tversky_one_step_ignores_masked_gradients(name: str) -> None:
    logits = torch.zeros((1, 7, 8, 8), requires_grad=True)
    target = torch.zeros((1, 8, 8), dtype=torch.long)
    target[:, 2:5, 2:5] = 3
    valid = torch.ones_like(target, dtype=torch.bool)
    valid[:, 5:, :] = False
    loss = auxiliary_objective(logits, target, valid, name, alpha=0.3, beta=0.7)
    grad = torch.autograd.grad(loss, logits)[0]
    assert loss.isfinite() and grad[:, :, 5:, :].count_nonzero() == 0
    assert grad[:, 3, 2, 2] < 0


def test_nonfinite_loss_skipped_before_optimizer_step(monkeypatch: pytest.MonkeyPatch) -> None:
    model = nn.Conv2d(3, 7, 1)
    optimizer = torch.optim.SGD(model.parameters(), lr=0.1)
    ema = EMA(model, decay=0.9)
    calls = iter((False, True))

    def injected(*args: Any, **kwargs: Any) -> tuple[torch.Tensor, dict[str, float]]:
        if not next(calls):
            return torch.tensor(float("nan")), {}
        return dice_focal_loss(*args, **kwargs)

    monkeypatch.setattr(trainer, "dice_focal_loss", injected)
    batch = {
        "image": torch.ones(1, 3, 8, 8),
        "masks": torch.ones(1, 1, 8, 8),
        "labels": torch.tensor([[3]]),
    }
    dataset = cast(torch.utils.data.Dataset[dict[str, torch.Tensor]], [batch, batch])
    loader = torch.utils.data.DataLoader(dataset, batch_size=None)
    budget = NonFiniteBudget(1, 5)
    stats = trainer.train_epoch(
        loader,
        model,
        optimizer,
        None,
        ema,
        torch.device("cpu"),
        7,
        ClassWeights({3: 1.0}),
        TrainingConfig("unused", grad_accum=1),
        budget=budget,
    )
    assert (stats["nonfinite_batches"], stats["n_batches"], stats["amp_scale"]) == (1, 1, 1)
    with pytest.raises(ValueError, match="budget exceeded"):
        budget.observe(False)


def test_epoch_interruption_restores_optimizer_ema_scaler_lr_rng_history(tmp_path: Path) -> None:
    torch.manual_seed(123)
    model = nn.Linear(2, 2)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.02)
    scheduler = WarmupCosineLR(optimizer, 2, 5, 1e-6)
    scheduler.step(1)
    ema = EMA(model, decay=0.9)
    scaler = GradScaler("cpu", init_scale=32.0, growth_interval=2)
    scaler.scale(model(torch.rand(3, 2)).square().sum()).backward()
    scaler.step(optimizer)
    scaler.update()
    ema.update(model)
    path = tmp_path / "epoch.pt"
    history = [{"epoch": 1, "train": {"nonfinite_batches": 1}}]
    save_checkpoint(
        path,
        model,
        ema,
        optimizer,
        TrainingConfig("unused"),
        1,
        0.3,
        {},
        {},
        scaler=scaler,
        epochs_detail=history,
    )
    expected_rng = torch.rand(3)
    fresh_model = nn.Linear(2, 2)
    fresh_optimizer = torch.optim.AdamW(fresh_model.parameters(), lr=0.02)
    fresh_ema = EMA(fresh_model, decay=0.9)
    fresh_scheduler = WarmupCosineLR(fresh_optimizer, 2, 5, 1e-6)
    fresh_scaler = GradScaler("cpu", init_scale=2.0)
    epoch, restored = restore_training_state(
        torch.load(path, weights_only=True),
        fresh_model,
        fresh_ema,
        fresh_optimizer,
        fresh_scaler,
        fresh_scheduler,
        torch.device("cpu"),
    )
    assert (epoch, restored) == (2, history)
    torch.testing.assert_close(fresh_model.state_dict(), model.state_dict())
    torch.testing.assert_close(fresh_ema.state_dict(), ema.state_dict())
    torch.testing.assert_close(
        fresh_optimizer.state_dict()["state"], optimizer.state_dict()["state"]
    )
    assert fresh_scaler.state_dict() == scaler.state_dict()
    assert fresh_scheduler.get_last_lr() == scheduler.epoch_lrs(2)
    torch.testing.assert_close(torch.rand(3), expected_rng)


def test_label_overrides_train_only_and_human_sourced(tmp_path: Path) -> None:
    p = tmp_path / "overrides.json"
    p.write_text("malformed")
    assert read_overrides(p, "val2017") == {}
    assert read_overrides(p, "test2017") == {}  # synthetic path, zero dataset access
    row = {
        "image_id": 2,
        "action": "ignore_region",
        "reviewer": "Reviewer",
        "date": "2026-12-16",
        "replace_mask_path": "human.npy",
    }
    p.write_text(json.dumps([row]))
    with pytest.raises(ValueError, match="human provenance"):
        read_overrides(p, "train2017")
    np.save(tmp_path / "human.npy", np.eye(4, dtype=np.uint8))
    p.write_text(json.dumps([{**row, "source": "human"}]))
    result, labels = apply_override(
        np.ones((1, 4, 4)), np.array([1]), read_overrides(p, "train2017")[2]
    )
    assert labels.tolist() == [1, -100]
    np.testing.assert_array_equal(result[1], np.eye(4))


def test_paired_reference_guard_and_noise(tmp_path: Path) -> None:
    cm = np.tile(np.eye(7, dtype=np.int64), (6, 1, 1))
    identities = np.arange(len(cm))
    names = [str(i) for i in identities]
    reference, candidate = (tmp_path / f"{i}.npz" for i in ("ref", "candidate"))
    np.savez(reference, split="val2017", image_names=names, image_ids=identities, cm=cm)
    np.savez(candidate, split="val2017", image_names=names[::-1], image_ids=identities[::-1], cm=cm)
    assert pair_counts(reference, candidate)["interpretation"] == "within noise"
    cm[0, 0, 0] += 1
    np.savez(candidate, split="val2017", image_names=names, image_ids=identities, cm=cm)
    with pytest.raises(ValueError, match="truth counts"):
        pair_counts(reference, candidate)


def test_temperature_preserves_predictions_and_crossfits() -> None:
    logits = torch.zeros(4, 7, 3, 3)
    logits[:, 2] = 3
    prediction = logits.argmax(1)
    truth = prediction.clone()
    truth[:, :, 0] = 1
    cm = np.zeros((4, 7, 7), dtype=np.int64)
    cm[:, 1, 2], cm[:, 2, 2] = 3, 6
    fit = CrossFitTemperature()
    fit.update(logits, prediction, truth)
    result = fit.summarize(cm, ["a", "b", "c", "d"])
    assert len(result["folds"]) == 2
    assert result["segmentation_predictions_preserved"]
