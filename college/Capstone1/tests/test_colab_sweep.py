"""Check the planned recipes and trainer wiring without launching a trial."""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path

import pytest
import torch

from ml.training.colab_sweep import record_is_complete, trial_configs
from ml.training.loss import ClassWeights, dice_focal_loss
from ml.training.train import make_train_loader, make_val_loader


def test_sweep_changes_one_factor_per_trial_and_caps_work(tmp_path: Path) -> None:
    plans = trial_configs(tmp_path)
    reference = plans["reference"]
    diffs = {
        "reference": set(),
        "lower_lr": {"lr_backbone", "lr_head"},
        "higher_decay": {"weight_decay"},
        "more_dice": {"dice_weight"},
        "smaller_input": {"train_size"},
    }
    assert set(plans) == set(diffs)
    assert len({cfg.experiment_label for cfg in plans.values()}) == len(plans)
    for name, cfg in plans.items():
        base = asdict(reference)
        changes = {key for key, value in asdict(cfg).items() if value != base[key]}
        assert changes - {"experiment_label", "sweep_trial"} == diffs[name]
        assert cfg.sweep_trial == name
        assert cfg.seed == 42 and cfg.val_limit is None and not cfg.class_sampling
        assert (cfg.epochs, cfg.train_limit, cfg.batch_size, cfg.grad_accum) == (4, 512, 4, 1)


def test_loss_mix_applies_at_all_three_scales() -> None:
    generator = torch.Generator().manual_seed(42)
    logits = [torch.randn(1, 7, size, size, generator=generator) for size in (8, 4, 2)]
    masks = torch.zeros(1, 1, 8, 8, dtype=torch.uint8)
    masks[:, :, :4] = 1
    labels = torch.tensor([[1]])

    def loss_at(dice_weight: float) -> tuple[torch.Tensor, dict[str, float]]:
        return dice_focal_loss(
            logits[0],
            logits[1],
            logits[2],
            masks,
            labels,
            7,
            ClassWeights(foreground={1: 1.0}),
            dice_weight=dice_weight,
        )

    dice, dice_parts = loss_at(1.0)
    focal, focal_parts = loss_at(0.0)
    mixed, parts = loss_at(0.7)
    assert not torch.isclose(dice, focal)
    torch.testing.assert_close(mixed, 0.7 * dice + 0.3 * focal)
    for head in ("main", "aux1", "aux2"):
        assert parts[head] == pytest.approx(0.7 * dice_parts[head] + 0.3 * focal_parts[head])


def test_resolution_trial_uses_the_common_validation_grid() -> None:
    root = Path(__file__).resolve().parents[1] / "datasets/CarDD_COCO"
    if not root.is_dir():
        pytest.skip("CarDD-COCO dataset absent")
    cfg = replace(trial_configs(root)["smaller_input"], train_limit=1, val_limit=1)
    for loader, size in (
        (make_train_loader(root, cfg, None), 384),
        (make_val_loader(root, cfg), 512),
    ):
        batch = next(iter(loader))
        assert batch["image"].shape == (1, 3, size, size)
        assert batch["masks"].shape[-2:] == (size, size)


def test_registering_a_completed_trial_is_idempotent(tmp_path: Path) -> None:
    import json

    from ml.training.train import register_result

    cfg = trial_configs(tmp_path)["reference"]
    record = {
        "experiment_id": "test-fixture",
        "config": asdict(cfg),
        "best_val_foreground_miou": 0.0,
        "git_revision": "test-fixture",
        "status": "EXPLORATORY",
    }
    registry = tmp_path / "registry.json"
    for _ in range(2):
        register_result(registry, record)
    (entry,) = json.loads(registry.read_text())
    assert entry["status"] == "EXPLORATORY"
    assert entry["project"] == "Capstone2"
    assert entry["config"] == asdict(cfg)


def test_incomplete_trial_record_is_not_reused(tmp_path: Path) -> None:
    cfg = trial_configs(tmp_path)["reference"]
    record = {
        "config": asdict(cfg),
        "git_revision": "rev",
        "best_val_foreground_miou": 0.1,
        "best_epoch": 0,
        "epochs_detail": [{"epoch": 0}],  # interrupted: only 1/4 epochs
    }
    assert record_is_complete(cfg, record, "rev") is False

    complete = {**record, "epochs_detail": [{}, {}, {}, {}], "best_epoch": 3}
    assert record_is_complete(cfg, complete, "rev") is True

    # mismatched revision/config also rejected
    assert record_is_complete(cfg, complete, "other") is False
    bad_cfg = asdict(cfg)
    bad_cfg["seed"] = 99
    bad = {**complete, "config": bad_cfg}
    assert record_is_complete(cfg, bad, "rev") is False
