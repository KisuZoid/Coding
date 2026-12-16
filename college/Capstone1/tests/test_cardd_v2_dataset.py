from __future__ import annotations

from pathlib import Path

import pytest

from ml.datasets.verify_cardd import original_image_keys

REPO = Path(__file__).resolve().parents[1]
CARDD = REPO / "datasets" / "CarDD_COCO"
CARDD_V2 = REPO / "datasets" / "cardd_v2"


@pytest.fixture(scope="module")
def roots() -> tuple[Path, Path]:
    if not (CARDD / "annotations" / "instances_train2017.json").exists():
        pytest.skip("CarDD_COCO dataset not present on disk")
    if not (CARDD_V2 / "annotations" / "instances_train2017.json").exists():
        pytest.skip("cardd_v2 dataset not present on disk")
    return CARDD, CARDD_V2


def test_cardd_v2_val_test_match_original(roots: tuple[Path, Path]) -> None:
    cardd, v2 = roots
    for split in ("val2017", "test2017"):
        assert original_image_keys(v2, split) == original_image_keys(cardd, split)


def test_cardd_v2_loads_with_adapter(roots: tuple[Path, Path]) -> None:
    from ml.training.cardd_dataset import CarddInstanceSegDataset

    _, v2 = roots
    ds = CarddInstanceSegDataset(v2, split="train2017", limit=2)
    item = ds[0]
    assert item["image"].shape[0] == 3
    assert item["masks"].ndim == 3


def test_curated_train_changes_only_audited_area_fields(roots: tuple[Path, Path]) -> None:
    import hashlib
    import json

    from ml.datasets.verify_cardd import check_batch
    from ml.training.cardd_dataset import CarddInstanceSegDataset, collate_seg
    from ml.training.data_policy import IMPROVED_AUGMENTATION

    cardd, v2 = roots
    original_path = cardd / "annotations/instances_train2017.json"
    derived_path = v2 / "annotations/instances_train2017.json"
    original = json.loads(original_path.read_bytes())
    derived = json.loads(derived_path.read_bytes())
    manifest = json.loads((v2 / "manifest.json").read_bytes())
    assert (
        manifest["annotation_sha256"]["train2017"]
        == hashlib.sha256(derived_path.read_bytes()).hexdigest()
    )
    changed = []
    for before, after in zip(original["annotations"], derived["annotations"], strict=True):
        if before != after:
            assert after == {**before, "area": after["area"]}
            changed.append(before["id"])
    assert sorted(changed) == manifest["changes"]["train_area_metadata_corrections"]
    assert len(changed) == 25
    derived["annotations"] = original["annotations"]
    assert original == derived
    ds = CarddInstanceSegDataset(
        v2,
        "train2017",
        target_size=544,
        limit=4,
        augment=True,
        augmentation_policy=IMPROVED_AUGMENTATION,
    )
    assert check_batch(collate_seg([ds[i] for i in range(4)]), 544).shape == (4, 544, 544)
