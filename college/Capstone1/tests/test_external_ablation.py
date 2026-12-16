import json
from pathlib import Path

import pytest

from ml.datasets.external_ablation import fingerprint, near
from ml.datasets.verify_cardd import verify_held_out


def test_derived_external_images_clear_held_out_dedup() -> None:
    root = Path(__file__).resolve().parents[1] / "datasets/cardd_v2_external"
    manifest = root / "manifest.json"
    if not manifest.is_file():
        pytest.skip("Exploratory dataset absent")
    assert verify_held_out(root) == {"val2017": 810, "test2017": 374}
    held_out = [
        fingerprint(path)[0]
        for split in ("val2017", "test2017")
        for path in (root / split).glob("*.jpg")
    ]
    assert len(held_out) == 1184
    selected = json.loads(manifest.read_text())["external_images"]
    assert len(selected) >= 300
    for row in selected:
        assert not near(fingerprint(root / "train2017" / row["file_name"]), held_out)
