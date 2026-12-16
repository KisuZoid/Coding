"""Regression tests for the configured loss, augmentation and validation statistics."""

from __future__ import annotations

import numpy as np
import pytest
import torch
from torch.nn import functional as F

from ml.evaluation.accuracy_summary import adjust, paired
from ml.evaluation.calibration import reliability_counts, summarize_calibration
from ml.training.cardd_dataset import CarddInstanceSegDataset
from ml.training.data_policy import AugmentationPolicy, paste_instance
from ml.training.loss import PIXEL_IGNORE_INDEX, ClassWeights, dice_focal_loss


def test_dice_focal_ignores_an_explicit_mask_footprint() -> None:
    masks = torch.zeros(1, 2, 8, 8, dtype=torch.uint8)
    masks[0, 0, 1:4, 1:4] = 1
    masks[0, 1, 5:, 5:] = 1
    labels = torch.tensor([[1, PIXEL_IGNORE_INDEX]])
    logits = torch.randn(1, 7, 8, 8, requires_grad=True)
    weights = ClassWeights({1: 1.0})
    value, _ = dice_focal_loss(logits, None, None, masks, labels, 7, weights)
    grad = torch.autograd.grad(value, logits)[0]
    assert not grad[..., 5:, 5:].any()
    assert grad[..., :4, :4].abs().sum() > 0
    for name in ("lovasz", "boundary"):
        value, parts = dice_focal_loss(
            logits,
            None,
            None,
            masks,
            labels,
            7,
            weights,
            extra_loss=name,
            extra_weight=0.1,
        )
        assert torch.isfinite(value) and parts[name] >= 0
        assert not torch.autograd.grad(value, logits)[0][..., 5:, 5:].any()


def test_geometry_match_and_binary_masks(monkeypatch: pytest.MonkeyPatch) -> None:
    mask = torch.zeros(1, 24, 24, dtype=torch.uint8)
    mask[:, 5:9, 10:13] = 1
    image = mask.float().expand(3, -1, -1).clone()
    # Flip, zero rotation, legacy scale draw, policy scale and translation, photometry.
    scalar_values = iter((0.0, 0.5, 0.5, 0.0, 0.5, 0.5, 1.0, 1.0))

    def rand(size: int | tuple[()]) -> torch.Tensor:
        if size == 2:
            return torch.tensor([1.0, 0.5])
        return torch.full((1,) if size == 1 else (), next(scalar_values))

    monkeypatch.setattr(torch, "rand", rand)
    policy = AugmentationPolicy(
        min_scale=0.8,
        max_scale=0.8,
        max_translation=0.25,
        brightness_span=0.0,
        contrast_span=0.0,
        blur_probability=0.0,
        glare_probability=0.0,
    )
    warped, warped_mask = CarddInstanceSegDataset._augment(image, mask, policy)
    affine = torch.tensor([[[0.8, 0, 0.25], [0, 0.8, 0]]])
    grid = F.affine_grid(affine, [1, 3, 24, 24], align_corners=False)
    expected_mask = F.grid_sample(
        mask.flip(-1)[None].float(), grid, mode="nearest", align_corners=False
    )
    expected_image = F.grid_sample(
        image.flip(-1)[None], grid, mode="bilinear", padding_mode="border", align_corners=False
    )
    assert torch.equal(warped_mask, expected_mask[0].to(torch.uint8))
    torch.testing.assert_close(warped, expected_image[0])
    assert torch.unique(warped_mask).tolist() == [0, 1]


def test_copy_paste_moves_only_donor_pixels_and_preserves_labels() -> None:
    image = torch.zeros(3, 6, 6)
    donor = torch.ones_like(image)
    masks = torch.zeros(1, 6, 6, dtype=torch.uint8)
    masks[0, 0, 0] = 1
    patch = torch.zeros_like(masks[0])
    patch[2:4, 3:5] = 1
    labels = torch.tensor([6])
    composite, output, categories = paste_instance(image, masks, labels, donor, patch, 4)
    assert torch.equal(composite, patch.float().expand_as(image))
    assert torch.equal(output[0], masks[0])
    assert torch.equal(output[1], patch)
    assert categories.tolist() == [6, 4]
    for blocked in (6, 4):
        result = paste_instance(image, masks, labels, donor, masks[0], blocked)
        assert all(torch.equal(a, b) for a, b in zip(result, (image, masks, labels), strict=True))


def test_calibration_and_paired_counts_use_image_units() -> None:
    bins = reliability_counts(
        torch.tensor([0.75, 0.75, 0.99]), torch.tensor([1, 1, 0]), torch.tensor([1, 0, 1])
    )
    confusion = np.zeros((1, 7, 7), dtype=np.int32)
    confusion[0, 0, 1] = confusion[0, 1, 1] = confusion[0, 1, 0] = 1
    result = summarize_calibration(bins.numpy()[None], confusion)
    assert result["ece_15"] == pytest.approx(0.25)
    assert result["foreground_prediction_pixels"] == 2
    effect = np.zeros((1, 6, 2, 7), dtype=np.int32)
    effect[0, 0, 1, 0] = 1
    corrected = adjust(confusion, effect, [1, 0, 0, 0, 0, 0])
    assert corrected[0, 0, 0] == 1 and corrected[0, 0, 1] == 0
    delta = paired(corrected, confusion, 42)
    assert delta["delta"] > 0
    assert delta["ci95"] == pytest.approx([delta["delta"], delta["delta"]])


def test_capture_degradations_keep_mask_alignment() -> None:
    mask = torch.zeros(1, 24, 24, dtype=torch.uint8)
    mask[:, 10:14, 10:14] = 1
    image = mask.float().expand(3, -1, -1).clone()
    with torch.random.fork_rng():
        torch.manual_seed(42)
        geometry_only, original = CarddInstanceSegDataset._augment(
            image, mask, AugmentationPolicy(blur_probability=0, glare_probability=0)
        )
        torch.manual_seed(42)
        degraded, final_mask = CarddInstanceSegDataset._augment(
            image, mask, AugmentationPolicy(blur_probability=1, glare_probability=1)
        )
    assert torch.equal(original, final_mask)
    assert not torch.equal(geometry_only, degraded)
    assert 0 <= degraded.min() <= degraded.max() <= 1


def test_multiscale_and_ensemble_preserve_spatial_contract() -> None:
    from ml.evaluation.capstone1_checkpoints import MultiscaleFlip, SoftmaxEnsemble

    x = torch.tensor([0.2, -0.3, 0.7]).view(1, 3, 1, 1).expand(1, 3, 32, 32)
    identity = torch.nn.Identity()
    torch.testing.assert_close(MultiscaleFlip(identity)(x), x)
    model = torch.nn.Conv2d(3, 3, 1, bias=False)
    with torch.no_grad():
        model.weight.zero_()
    expected = (x.softmax(1) + model(x).softmax(1)) * 0.5
    torch.testing.assert_close(SoftmaxEnsemble([identity, model])(x).exp(), expected)


def test_ema_restore_keeps_checkpoint_buffers_and_requires_complete_shadow() -> None:
    from ml.evaluation.capstone1_checkpoints import restore_ema_shadow

    model = torch.nn.BatchNorm2d(2)
    state = {name: tensor.clone() for name, tensor in model.state_dict().items()}
    state["running_mean"].fill_(4.0)
    shadow = {"weight": torch.full((2,), 2.0), "bias": torch.full((2,), 3.0)}

    checkpoint = {"model_state": state, "ema_state": {"shadow": shadow}}
    assert restore_ema_shadow(model, checkpoint) == 2
    restored = model.state_dict()
    torch.testing.assert_close(restored["weight"], shadow["weight"])
    torch.testing.assert_close(restored["bias"], shadow["bias"])
    torch.testing.assert_close(restored["running_mean"], state["running_mean"])

    with pytest.raises(ValueError, match="missing=.*bias"):
        restore_ema_shadow(
            model, {"model_state": state, "ema_state": {"shadow": {"weight": shadow["weight"]}}}
        )
    with pytest.raises(ValueError, match="unexpected=.*running_mean"):
        restore_ema_shadow(
            model,
            {
                "model_state": state,
                "ema_state": {"shadow": {**shadow, "running_mean": torch.zeros(2)}},
            },
        )


def test_ema_multiscale_cli_defaults_off_and_requires_validation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from ml.evaluation.evaluate_run import parse_args

    command = ["evaluate_run", "--dataset", "cardd", "--run-dir", "final60_hybrid_seed42"]
    monkeypatch.setattr("sys.argv", command)
    defaults = parse_args()
    assert not defaults.ema_multi_scale_tta
    assert not defaults.ema_all_four_ensemble
    monkeypatch.setattr("sys.argv", [*command, "--ema-multi-scale-tta"])
    active = parse_args()
    assert active.ema_multi_scale_tta
    assert active.split == "val2017"

    for options, error in (
        (["--split", "test2017"], "requires --split val2017"),
        (["--multi-scale-tta"], "not allowed with argument"),
        (["--flip-tta"], "Choose horizontal flip, multiscale flip, or an ensemble"),
    ):
        monkeypatch.setattr("sys.argv", [*command, "--ema-multi-scale-tta", *options])
        with pytest.raises(SystemExit):
            parse_args()
        assert error in capsys.readouterr().err


def test_ema_ensemble_cli_requires_validation_and_excludes_other_modes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from ml.evaluation.evaluate_run import parse_args

    command = [
        "evaluate_run",
        "--dataset",
        "cardd",
        "--run-dir",
        "final60_hybrid_seed42",
        "--ema-all-four-ensemble",
    ]
    monkeypatch.setattr("sys.argv", command)
    assert parse_args().ema_all_four_ensemble

    for options, error in (
        (["--split", "test2017"], "requires --split val2017"),
        (["--ensemble", "all_four"], "not allowed with argument"),
        (["--ema-multi-scale-tta"], "not allowed with argument"),
        (["--flip-tta"], "Choose horizontal flip, multiscale flip, or an ensemble"),
    ):
        monkeypatch.setattr("sys.argv", [*command, *options])
        with pytest.raises(SystemExit):
            parse_args()
        assert error in capsys.readouterr().err
