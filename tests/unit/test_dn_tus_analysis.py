import csv
import json
from pathlib import Path

import h5py
import numpy as np

from dn_sca_tus.analysis import analyze_run


def test_dn_tus_analysis_uses_protocol_windows_and_silent_zero_fill(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    with h5py.File(data_dir / "run.h5", "w") as handle:
        group = handle.create_group("recorders/spike_recorder_dn_excitatory_glutamatergic")
        group.attrs["recorded_neuron_ids"] = np.arange(1, 226)
        group.create_dataset("times", data=np.asarray([100.0, 200.0, 1100.0, 1110.0, 1120.0, 2100.0]))
        group.create_dataset("senders", data=np.asarray([1, 1, 1, 1, 1, 1]))
    (tmp_path / "worker_config.json").write_text(
        json.dumps(
            {
                "dn_tus_protocol_id": "dn_tus_enhancement_v1",
                "dn_tus_expected_direction": "enhancement",
                "dn_tus_windows_ms": {
                    "pre": [0.0, 1000.0],
                    "during": [1000.0, 2000.0],
                    "post": [2000.0, 3000.0],
                },
            }
        ),
        encoding="utf-8",
    )

    payload = analyze_run(tmp_path)

    assert payload["dn_tus_metrics"]["protocol_id"] == "dn_tus_enhancement_v1"
    with (tmp_path / "metrics" / "dn_tus_effects.csv").open(encoding="utf-8", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert float(row["during_delta_hz"]) > 0
    with (tmp_path / "metrics" / "dn_tus_window_metrics.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert all(int(row["neuron_count"]) == 225 for row in rows)
