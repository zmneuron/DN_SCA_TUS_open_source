import importlib.util
from pathlib import Path

import numpy as np


SCRIPT = Path(__file__).parents[2] / "scripts/research/audit_dn_tus_open_datasets.py"
SPEC = importlib.util.spec_from_file_location("audit_dn_tus_open_datasets", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)

PRIOR_SCRIPT = Path(__file__).parents[2] / "scripts/research/derive_open_tfus_spike_priors.py"
PRIOR_SPEC = importlib.util.spec_from_file_location("derive_open_tfus_spike_priors", PRIOR_SCRIPT)
PRIOR_MODULE = importlib.util.module_from_spec(PRIOR_SPEC)
assert PRIOR_SPEC.loader is not None
PRIOR_SPEC.loader.exec_module(PRIOR_MODULE)


def test_parse_tfus_identifier_extracts_parameters():
    parsed = MODULE.parse_tfus_identifier("BH597_3000_200_67_15_S1")

    assert parsed == {
        "condition_type": "tfus",
        "prf_hz": 3000,
        "pulse_duration_us": 200,
        "ultrasound_duration_ms": 67,
        "drive_voltage_v": 15,
        "target_or_recording_label": "S1",
    }


def test_parse_tfus_identifier_rejects_optogenetic_condition():
    assert MODULE.parse_tfus_identifier("BH597_50ms_180mA_S1_3000") == {
        "condition_type": "non_tfus_or_unresolved"
    }


def test_all_open_data_transfers_are_nonformal():
    matrix = MODULE.evidence_transfer_matrix()

    assert matrix
    assert all(row["formal_parameter_transfer"] is False for row in matrix)
    assert any(row["dataset_id"] == "geo-gse184385-counts" for row in matrix)


def test_window_rate_uses_equal_duration_trial_windows():
    spikes = np.array([0.95, 1.01, 1.03, 1.95, 2.02])
    onsets = np.array([1.0, 2.0])

    rate = PRIOR_MODULE.window_rate(spikes, onsets, 0.0, 0.05)

    assert rate == 30.0


def test_awake_dataset_identifier_uses_fixed_duration_without_inventing_voltage():
    parsed = PRIOR_MODULE.parse_tfus_identifier(
        "BH498_3000_200_2", "dandi-000945-awake-s1-tfus"
    )

    assert parsed["prf_hz"] == 3000
    assert parsed["pulse_duration_us"] == 200
    assert parsed["ultrasound_duration_ms"] == 67
    assert parsed["drive_voltage_v"] is None
    assert parsed["anesthesia_state"] == "awake"


def test_celltype_labels_are_mapped_only_for_declared_rsu_fsu_values():
    assert PRIOR_MODULE.unit_cell_class("1.0") == "RSU_putative_excitatory"
    assert PRIOR_MODULE.unit_cell_class("2.0") == "FSU_putative_inhibitory"
    assert PRIOR_MODULE.unit_cell_class("0.0") == "unknown"
    assert PRIOR_MODULE.unit_cell_class("S1") == "unknown"
