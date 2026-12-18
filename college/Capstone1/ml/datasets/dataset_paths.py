"""Dataset root resolution for Capstone2 controlled vs augmented runs."""

from __future__ import annotations

import hashlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASETS = {
    "cardd": REPO_ROOT / "datasets" / "CarDD_COCO",
    "cardd_v2": REPO_ROOT / "datasets" / "cardd_v2",
}


def resolve_data_root(data_root: str | None = None, dataset: str | None = None) -> Path:
    if data_root and dataset:
        raise ValueError("Pass either --data-root or --dataset, not both")
    if dataset:
        if dataset not in DATASETS:
            raise ValueError(f"Unknown dataset {dataset!r}; expected one of {sorted(DATASETS)}")
        return DATASETS[dataset]
    if data_root:
        return Path(data_root)
    raise ValueError("Provide --data-root or --dataset")


def dataset_version(data_root: Path) -> str:
    manifest = data_root / "manifest.json"
    if manifest.is_file():
        data = json_load(manifest)
        v = data.get("dataset_version")
        if isinstance(v, str) and v:
            return v
    return data_root.name


def json_load(path: Path) -> dict[str, object]:
    import json

    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return obj


def dataset_manifest_hash(
    data_root: Path, *, splits: tuple[str, ...] = ("train2017", "val2017", "test2017")
) -> str:
    """Hash the dataset manifest or frame the original split files in fixed order."""
    manifest = data_root / "manifest.json"
    if manifest.is_file():
        return hashlib.sha256(manifest.read_bytes()).hexdigest()
    digest = hashlib.sha256()
    for split in splits:
        path = data_root / "annotations" / f"instances_{split}.json"
        digest.update(split.encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()
