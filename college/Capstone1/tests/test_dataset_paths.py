from __future__ import annotations

from pathlib import Path

import pytest

from ml.datasets.dataset_paths import dataset_version, resolve_data_root


def test_resolve_data_root_requires_one_source() -> None:
    with pytest.raises(ValueError):
        resolve_data_root("/tmp/a", "cardd")


def test_resolve_data_root_dataset() -> None:
    p = resolve_data_root(dataset="cardd_v2")
    assert p.name == "cardd_v2"


def test_dataset_version_reads_manifest(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text('{"dataset_version":"cardd_v2"}', encoding="utf-8")
    assert dataset_version(tmp_path) == "cardd_v2"
