"""Build a train-only exploratory view from eligible ai_proyect polygons."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

import cv2
import numpy as np

CLASS_MAP = {"Dent": 1, "Scratch": 2, "tire_flat": 6}
MAX_DISTANCE = 8
MIN_IMAGES = 300


def fingerprint(image: Path) -> list[tuple[int, int]]:
    gray = cv2.imread(str(image), cv2.IMREAD_GRAYSCALE | cv2.IMREAD_REDUCED_GRAYSCALE_4)
    if gray is None:
        raise ValueError(f"Cannot decode {image}")
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)
    views = [np.rot90(view, k) for view in (small, np.fliplr(small)) for k in range(4)]
    result = []
    for view in views:
        low = cv2.dct(view.astype(np.float32))[:8, :8].ravel()
        grad = cv2.resize(view, (9, 8), interpolation=cv2.INTER_AREA)
        phash = int.from_bytes(np.packbits(low > np.median(low[1:])).tobytes(), "big")
        dhash = int.from_bytes(np.packbits(grad[:, 1:] > grad[:, :-1]).tobytes(), "big")
        result.append((phash, dhash))
    return result


def near(variants: list[tuple[int, int]], bank: list[tuple[int, int]]) -> bool:
    return any(
        (a ^ c).bit_count() <= MAX_DISTANCE or (b ^ d).bit_count() <= MAX_DISTANCE
        for a, b in variants
        for c, d in bank
    )


def build(cardd: Path, external: Path, output: Path) -> None:
    cardd, external, output = cardd.resolve(), external.resolve(), output.resolve()
    if any(output == root or root in output.parents for root in (cardd, external)):
        raise ValueError("Use a separate derived directory")
    cv2.setNumThreads(1)
    sources = {}
    bank = []
    official_stems = set()
    for split in ("train2017", "val2017", "test2017"):
        path = cardd / "annotations" / f"instances_{split}.json"
        source = json.loads(path.read_bytes())
        sources[split] = source
        for item in source["images"]:
            name = item["file_name"]
            official_stems.add(Path(name).stem)
            bank.append(fingerprint(cardd / split / name)[0])
    keep: list[tuple[Path, dict[str, Any], list[dict[str, Any]], dict[int, str]]] = []
    rejected: dict[str, int] = defaultdict(int)
    for split in ("train", "valid", "test"):
        directory = external / split
        data = json.loads((directory / "_annotations.coco.json").read_bytes())
        names = {row["id"]: row["name"] for row in data["categories"]}
        annotations: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for annotation in data["annotations"]:
            annotations[annotation["image_id"]].append(annotation)
        for item in data["images"]:
            masks = annotations[item["id"]]
            if not masks or any(names[a["category_id"]] not in CLASS_MAP for a in masks):
                rejected["ambiguous_or_missing_classes"] += 1
                continue
            image = directory / item["file_name"]
            stem = image.name.split(".rf.", 1)[0].removesuffix("_jpg")
            variants = fingerprint(image)
            if stem in official_stems or near(variants, bank):
                rejected["duplicate_of_cardd_or_selected"] += 1
                continue
            bank.append(variants[0])
            keep.append((image, item, masks, names))
    print(f"Eligible external images: {len(keep)}; exclusions: {dict(rejected)}", flush=True)
    if len(keep) < MIN_IMAGES:
        return
    for split in ("train2017", "val2017", "test2017"):
        (output / split).mkdir(parents=True, exist_ok=True)
    (output / "annotations").mkdir(exist_ok=True)

    def link(source: Path, dest: Path) -> None:
        if dest.is_symlink() and dest.resolve() == source.resolve():
            return
        dest.symlink_to(os.path.relpath(source, dest.parent))

    train = sources["train2017"]
    for split, source in sources.items():
        for image_item in source["images"]:
            name = image_item["file_name"]
            link(cardd / split / name, output / split / name)
    ids = max(row["id"] for row in train["images"])
    annotation_id = max(row["id"] for row in train["annotations"])
    manifest = []
    for index, (image, source_item, masks, names) in enumerate(keep, start=ids + 1):
        dest_name = f"external_{index}.jpg"
        link(image, output / "train2017" / dest_name)
        train["images"].append({**source_item, "id": index, "file_name": dest_name})
        for mask in masks:
            annotation_id += 1
            train["annotations"].append(
                {
                    **mask,
                    "id": annotation_id,
                    "image_id": index,
                    "category_id": CLASS_MAP[names[mask["category_id"]]],
                }
            )
        manifest.append(
            {
                "source": image.relative_to(external).as_posix(),
                "file_name": dest_name,
                "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
            }
        )
    for split in sources:
        filename = f"instances_{split}.json"
        raw = (
            (cardd / "annotations" / filename).read_bytes()
            if split != "train2017"
            else json.dumps(train, separators=(",", ":")).encode()
        )
        (output / "annotations" / filename).write_bytes(raw)
    (output / "manifest.json").write_text(
        json.dumps(
            {
                "dataset_version": "cardd_v2_external_exploratory",
                "status": "EXPLORATORY",
                "external_evidence": "WEAK LABEL",
                "image_root": "../CarDD_COCO",
                "source": "https://universe.roboflow.com/ai-proyect/car-damages-segmentation",
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "class_map": CLASS_MAP,
                "max_distance": MAX_DISTANCE,
                "exclusions": dict(rejected),
                "external_images": manifest,
                "train_annotation_sha256": hashlib.sha256(
                    (output / "annotations" / "instances_train2017.json").read_bytes()
                ).hexdigest(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cardd", required=True, type=Path)
    parser.add_argument("--external", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    build(args.cardd, args.external, args.output)


if __name__ == "__main__":
    main()
