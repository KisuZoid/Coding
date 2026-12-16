"""Model-free CarDD integrity checks, including failures that counts alone miss."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
import torch

from ml.datasets.verify_cardd import (
    ORIGINAL_SHA256,
    check_batch,
    original_image_keys,
    verify_epoch,
    verify_held_out,
)


@pytest.fixture
def batch() -> dict[str, Any]:
    masks = torch.zeros((2, 2, 4, 4), dtype=torch.uint8)
    masks[0, 0, 1, 1] = 1
    masks[1, :, 2, 2] = 1
    return {
        "image": torch.zeros((2, 3, 4, 4)),
        "masks": masks,
        "labels": torch.tensor([[6, -1], [1, 3]]),
        "image_id": torch.tensor([11, 12]),
        "file_name": ["a.jpg", "b.jpg"],
    }


def test_epoch_checks_targets_padding_and_all_image_keys(batch: dict[str, Any]) -> None:
    expected = [(12, "b.jpg"), (11, "a.jpg")]
    result = verify_epoch([batch], expected, 4)
    assert result["unique_images"] == 2
    assert result["instances"] == 3
    assert result["semantic_classes_seen"] == [0, 1, 6]
    with pytest.raises(ValueError, match="omitted"):
        verify_epoch([batch], [*expected, (13, "c.jpg")], 4)
    with pytest.raises(ValueError, match="duplicate or unexpected"):
        verify_epoch([batch, batch], expected, 4)
    with pytest.raises(ValueError, match="duplicate or unexpected"):
        verify_epoch([batch], [(11, "b.jpg"), (12, "a.jpg")], 4)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.1, 1.1])
def test_rejects_invalid_image_values(batch: dict[str, Any], value: float) -> None:
    batch["image"][0, 1, 0, 0] = value
    with pytest.raises(ValueError, match="finite and in"):
        check_batch(batch, 4)


@pytest.mark.parametrize(
    ("field", "replacement", "error"),
    [
        ("image", torch.zeros(2, 1, 4, 4), "RGB images"),
        ("masks", torch.zeros(2, 2, 3, 4, dtype=torch.uint8), "instance masks"),
        ("masks", torch.full((2, 2, 4, 4), float("nan")), "uint8 instance masks"),
        ("masks", torch.full((2, 2, 4, 4), 2, dtype=torch.uint8), "binary"),
        ("labels", torch.tensor([[7, -1], [1, 3]]), "instance labels"),
        ("labels", torch.tensor([[0, -1], [1, 3]]), "instance labels"),
        ("labels", torch.tensor([[-1, 6], [1, 3]]), "padding must be trailing"),
    ],
)
def test_rejects_invalid_batch(
    batch: dict[str, Any], field: str, replacement: torch.Tensor, error: str
) -> None:
    batch[field] = replacement
    with pytest.raises(ValueError, match=error):
        check_batch(batch, 4)


def test_padding_cannot_hide_damage_pixels(batch: dict[str, Any]) -> None:
    batch["masks"][0, 1, 0, 1] = 1
    with pytest.raises(ValueError, match="empty masks"):
        check_batch(batch, 4)


def test_class_stats_does_not_overwrite_tracked_cache(tmp_path: Path) -> None:
    import json

    from ml.training.class_stats import DEFAULT_CACHE, get_train_class_stats

    before = DEFAULT_CACHE.read_bytes()
    # Use an explicit valid cache path so no recompute/write to DEFAULT_CACHE occurs.
    payload = json.loads(DEFAULT_CACHE.read_text())
    payload["sampling_weights"] = [1.0 for _ in payload["image_ids"]]
    valid = tmp_path / "train2017_class_stats.json"
    valid.write_text(json.dumps(payload))
    stats = get_train_class_stats(Path("datasets/CarDD_COCO"), "train2017", cache_path=valid)
    assert stats.sampling_weights and all(w == 1.0 for w in stats.sampling_weights)
    assert DEFAULT_CACHE.read_bytes() == before


def test_raw_manifest_check_detects_even_whitespace_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = b'{"images":[{"id":11,"file_name":"a.jpg"}]}'
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    path = annotations / "instances_val2017.json"
    monkeypatch.setitem(ORIGINAL_SHA256, "val2017", hashlib.sha256(original).hexdigest())
    path.write_bytes(original)
    assert original_image_keys(tmp_path, "val2017") == [(11, "a.jpg")]
    path.write_bytes(original + b"\n")
    with pytest.raises(ValueError, match="bytes differ"):
        original_image_keys(tmp_path, "val2017")


def test_real_held_out_dataset_lists_match_originals() -> None:
    root = Path(__file__).resolve().parents[1] / "datasets/CarDD_COCO"
    if not root.is_dir():
        pytest.skip("CarDD dataset absent")
    assert verify_held_out(root) == {"val2017": 810, "test2017": 374}
