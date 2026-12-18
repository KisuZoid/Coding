"""Build the offline three-model CarDD training bundle from an explicit file list."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
CODE = (
    "ml/__init__.py",
    "ml/datasets/__init__.py",
    "ml/datasets/cardd_adapter.py",
    "ml/datasets/dataset_paths.py",
    "ml/datasets/verify_cardd.py",
    "ml/datasets/cardd_audit.py",
    "ml/datasets/build_cardd_v2.py",
    "ml/datasets/external_ablation.py",
    "ml/models/cardd_hybrid.py",
    "ml/models/cardd_unet.py",
    "ml/models/hybrid_segmentation.py",
    "ml/models/resnet34_unet.py",
    "ml/models/segformer.py",
    "ml/evaluation/__init__.py",
    "ml/evaluation/compare_runs.py",
    "ml/evaluation/metrics.py",
    "ml/evaluation/paired.py",
    "ml/evaluation/resolution.py",
    "ml/evaluation/calibration.py",
    "ml/evaluation/capstone1_checkpoints.py",
    "ml/evaluation/small_damage.py",
    "ml/evaluation/evaluate_run.py",
    "docs/decisions/0016-segformer-b1.md",
    "docs/decisions/0017-bounded-colab-sweep.md",
    "docs/decisions/0018-capstone2-class-stats-cache-and-research-deps.md",
    "ml/training/__init__.py",
    "ml/training/cardd_dataset.py",
    "ml/training/class_stats.py",
    "ml/training/ema.py",
    "ml/training/loss.py",
    "ml/training/train.py",
    "ml/training/colab_sweep.py",
    "ml/training/ablation_plan.json",
    "ml/training/colab_runs.py",
    "ml/training/colab_timing.py",
    "ml/training/compose_winners.py",
    "ml/training/label_overrides.py",
    "ml/datasets/reports/capstone2/label_overrides.json",
    "ml/training/data_policy.py",
    "docs/colab/COLAB_GUIDE.md",
    "docs/colab/TRAINING.md",
    "docs/review/arm_priority.md",
    "docs/review/smoke_matrix.md",
    "ml/datasets/reports/capstone2/label_qa/README.md",
)
WEIGHTS = {
    "weights/mit-b1/LICENSE": "f549820c06519e3105e5174a2fd7285224ffd2268a7f879a843b1a255fd04a61",
    "weights/mit-b1/README.md": "da990a6fcb42ccf29df270ba2dc34bf11967c21a894a5471734e1f61e999115f",
    "weights/mit-b1/config.json": (
        "8fd62155be0484e51dbdbc7d240c407d8d355e72a739bde0339a89a3416e6eb1"
    ),
    "weights/mit-b1/preprocessor_config.json": (
        "d96ab2cb112985c19d5ea32f1d1f2369104fc78b1379f5ce26e33ca8646202a7"
    ),
    "weights/mit-b1/pytorch_model.bin": (
        "980b86b60db37b1b1528086f6c53d253d879e9e09ebe07397b40fd275738a3bf"
    ),
    "weights/resnet34-b627a593.pth": (
        "b627a593bcbe140c234610266fe4f8ae95ea42fc881d091c9b6052e6b1d0590f"
    ),
}


def describe(path: Path) -> None:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    print(f"{path}  {path.stat().st_size:,} bytes  sha256={digest}")


def pack_data(output: Path, name: str, files: list[tuple[Path, str]]) -> None:
    with TemporaryDirectory(dir=output) as staging:
        temporary = Path(staging) / name
        with ZipFile(temporary, "w", ZIP_STORED) as archive:
            for path, member in files:
                archive.write(path, member)
        with ZipFile(temporary) as archive:
            if archive.testzip() or set(archive.namelist()) != {member for _, member in files}:
                raise ValueError("Data archive integrity check failed")
        temporary.replace(output / name)
    describe(output / name)


def original_files(
    splits: tuple[str, ...] = ("train2017", "val2017", "test2017"),
) -> list[tuple[Path, str]]:
    root = ROOT / "datasets" / "CarDD_COCO"
    files = []
    for split in splits:
        filename = f"instances_{split}.json"
        manifest = root / "annotations" / filename
        files.append((manifest, f"datasets/CarDD_COCO/annotations/{filename}"))
        for row in json.loads(manifest.read_bytes())["images"]:
            image = row["file_name"]
            if not re.fullmatch(r"[0-9]+[.]jpg", image):
                raise ValueError(f"Unexpected CarDD filename: {image}")
            files.append((root / split / image, f"datasets/CarDD_COCO/{split}/{image}"))
    return files


def external_files() -> list[tuple[Path, str]]:
    root = ROOT / "datasets" / "cardd_v2_external"
    prefix = "datasets/cardd_v2_external"
    manifest = root / "manifest.json"
    selected = json.loads(manifest.read_bytes())["external_images"]
    files = [(manifest, f"{prefix}/manifest.json")]
    for row in selected:
        name = row["file_name"]
        if not re.fullmatch(r"external_[0-9]+[.]jpg", name):
            raise ValueError("Malformed external manifest filename")
        path = root / "train2017" / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"Derived external image hash mismatch: {name}")
        files.append((path, f"{prefix}/train2017/{name}"))
    for split in ("train2017", "val2017", "test2017"):
        name = f"annotations/instances_{split}.json"
        files.append((root / name, f"{prefix}/{name}"))
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    dataset = parser.add_mutually_exclusive_group()
    dataset.add_argument("--include-data", action="store_true")
    dataset.add_argument("--include-train-val", action="store_true")
    dataset.add_argument("--include-final-test", action="store_true")
    parser.add_argument("--include-external", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist/colab")
    args = parser.parse_args()
    output = args.output_dir / "autoinspect-c2-training.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    manifest = hashlib.sha256()
    with TemporaryDirectory(dir=output.parent) as staging:
        temp = Path(staging) / output.name
        with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=1) as archive:
            for name in (*CODE, *WEIGHTS):
                data = (ROOT / name).read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                if name in WEIGHTS and digest != WEIGHTS[name]:
                    raise ValueError(f"Unexpected SHA-256 for {name}: {digest}")
                manifest.update(f"{digest}  {name}\n".encode())
                archive.writestr(name, data)
            archive.writestr("SOURCE_REVISION", f"{revision}+bundle.{manifest.hexdigest()}\n")
        with ZipFile(temp) as archive:
            if archive.testzip() or set(archive.namelist()) != {*CODE, *WEIGHTS, "SOURCE_REVISION"}:
                raise ValueError("Bundle integrity check failed")
        # A failed build leaves any previous bundle intact.
        temp.replace(output)
    describe(output)
    if args.include_data:
        pack_data(output.parent, "autoinspect-cardd.zip", original_files())
    if args.include_train_val:
        pack_data(
            output.parent,
            "autoinspect-cardd-train-val.zip",
            original_files(("train2017", "val2017")),
        )
    if args.include_final_test:
        pack_data(output.parent, "autoinspect-cardd-final-test.zip", original_files(("test2017",)))
    if args.include_external:
        pack_data(output.parent, "autoinspect-cardd-exploratory.zip", external_files())


if __name__ == "__main__":
    main()
