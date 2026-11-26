from __future__ import annotations

import csv
from pathlib import Path

import pytest

from dn_sca_tus.readout import EmgDatasetError, fit_open_emg_dataset


def test_open_dataset_rejects_mixed_evidence_and_degenerate_domain(tmp_path: Path):
    dataset = tmp_path / "bad.csv"
    rows = []
    for index in range(5):
        rows.append(
            {
                "sample_id": f"sample-{index}",
                "source_id": "OPEN:1",
                "source_url": "https://example.org/open-data",
                "license_id": "CC-BY-4.0",
                "species": "Rattus norvegicus",
                "anatomical_region": "deep cerebellar nuclei",
                "evidence_level": "regional_open_data" if index < 4 else "hypothesis_only",
                "dn_e_rate_hz": 50.0 + index,
                "dn_e_burst_fraction": 0.1,
                "dn_e_locking_value": 0.2,
                "dn_e_rebound_peak_hz": 60.0,
                "emg_event": index % 2,
                "emg_amplitude": 1.0 if index % 2 else 0.0,
                "emg_latency_ms": 30.0 if index % 2 else 0.0,
            }
        )
    with dataset.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(EmgDatasetError, match="four-dimensional"):
        fit_open_emg_dataset(dataset, model_id="bad")


def test_open_dataset_rejects_unknown_license(tmp_path: Path):
    dataset = tmp_path / "unknown_license.csv"
    feature_rows = [
        (20.0, 0.02, 0.05, 25.0),
        (80.0, 0.02, 0.05, 25.0),
        (20.0, 0.40, 0.05, 25.0),
        (20.0, 0.02, 0.70, 25.0),
        (20.0, 0.02, 0.05, 120.0),
    ]
    rows = []
    for index, values in enumerate(feature_rows):
        event = index % 2
        rows.append(
            {
                "sample_id": f"sample-{index}",
                "source_id": "OPEN:1",
                "source_url": "https://example.org/open-data",
                "license_id": "unknown",
                "species": "Rattus norvegicus",
                "anatomical_region": "deep cerebellar nuclei",
                "evidence_level": "regional_open_data",
                "dn_e_rate_hz": values[0],
                "dn_e_burst_fraction": values[1],
                "dn_e_locking_value": values[2],
                "dn_e_rebound_peak_hz": values[3],
                "emg_event": event,
                "emg_amplitude": 1.0 if event else 0.0,
                "emg_latency_ms": 30.0 if event else 0.0,
            }
        )
    with dataset.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(EmgDatasetError, match="explicit reusable license"):
        fit_open_emg_dataset(dataset, model_id="bad-license")
