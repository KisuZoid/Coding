"""Build a CarDD view with train-only COCO area metadata corrections."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from ml.datasets.cardd_audit import polygon_area
from ml.datasets.verify_cardd import original_image_keys


def build(source: Path, output: Path) -> None:
    source, output = source.resolve(), output.resolve()
    if source == output or source in output.parents:
        raise ValueError("Use a derived directory outside the original CarDD root")
    originals = {}
    for split in ("train2017", "val2017", "test2017"):
        original_image_keys(source, split)
        originals[split] = (source / "annotations" / f"instances_{split}.json").read_bytes()
    train = json.loads(originals["train2017"])
    corrected = []
    for annotation in train["annotations"]:
        area = sum(map(polygon_area, annotation["segmentation"]))
        reported = annotation["area"]
        if abs(area - reported) > 0.02 * max(reported, 1e-6):
            annotation["area"] = area
            corrected.append(annotation["id"])
    if len(corrected) != 25:
        raise ValueError("Expected 25 train area metadata corrections from the original audit")
    originals["train2017"] = json.dumps(train, separators=(",", ":")).encode()
    (output / "annotations").mkdir(parents=True, exist_ok=True)
    for split, raw in originals.items():
        (output / "annotations" / f"instances_{split}.json").write_bytes(raw)
    manifest = {
        "dataset_version": "cardd_v2",
        "evidence": "REAL GROUND TRUTH",
        "source": "CarDD_COCO",
        "image_root": os.path.relpath(source, output),
        "changes": {"train_area_metadata_corrections": sorted(corrected)},
        "external_datasets": [],
        "split_counts": {"train2017": 2816, "val2017": 810, "test2017": 374},
        "annotation_sha256": {
            split: hashlib.sha256(raw).hexdigest() for split, raw in originals.items()
        },
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{output}: 25 train area fields corrected; 810 val and 374 test images preserved")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.data_root, args.output)


if __name__ == "__main__":
    main()
