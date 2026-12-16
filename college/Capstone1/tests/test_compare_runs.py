from __future__ import annotations

import json
from pathlib import Path

from ml.evaluation.compare_runs import collect_run, summarize


def test_collect_and_summarize(tmp_path: Path) -> None:
    run = tmp_path / "ml" / "experiments" / "smoke_x"
    (run / "evaluation").mkdir(parents=True)
    (run / "run_record.json").write_text(
        json.dumps(
            {
                "config": {"model_arch": "baseline", "seed": 42},
                "dataset_version": "CarDD_COCO",
                "best_val_foreground_miou": 0.1,
                "best_epoch": 1,
            }
        ),
        encoding="utf-8",
    )
    (run / "evaluation" / "evaluation_summary.json").write_text(
        json.dumps(
            {
                "val2017": {
                    "foreground_miou": 0.1,
                    "foreground_mdice": 0.2,
                    "small_damage_foreground_miou": 0.01,
                },
                "test2017": {
                    "foreground_miou": 0.09,
                    "foreground_mdice": 0.18,
                    "small_damage_foreground_miou": 0.02,
                },
            }
        ),
        encoding="utf-8",
    )
    row = collect_run(run)
    assert row["model_arch"] == "baseline"
    assert row["test2017_small_fg_miou"] == 0.02
    summary = summarize([row], ["model_arch", "dataset_version"])
    assert summary[0]["n"] == 1
