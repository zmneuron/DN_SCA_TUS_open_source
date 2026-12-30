"""Public-neighbor recordings remain reviewable but cannot drive the network."""
import csv
from hashlib import sha256

import pytest

from dn_sca_tus.full_network import CurrentDrive, load_current_waveform, replay_current
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from dn_sca_tus.full_network.projection_identity import ProjectionIdentityRecord
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS


def test_public_neighbor_single_current_is_blocked_before_delivery(tmp_path):
    path = tmp_path / "neighbor.csv"
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(WAVEFORM_COLUMNS)
        for index, value in enumerate((-1.0, -2.0, 0.0, 0.0)):
            writer.writerow([
                "neighbor-animal", "neighbor-cell", "neighbor-recording", "EPSC",
                "D_sham", "train", "public-neighbor", "terminal_slice", "confirmed",
                "voltage_clamp", -60.0, "outward_positive", 0.0, 0.4, 0.1,
                index * 0.1, value,
            ])
    source_sha256 = sha256(path.read_bytes()).hexdigest()
    registry = Cohort(
        (Animal("neighbor-animal", "litter", "train", "D_sham", "batch"),),
        "public-neighbor",
    ).register((Sample(
        "neighbor-sample", "neighbor-animal", "synaptic_current", "terminal_slice",
        source_sha256, "confirmed", "public-neighbor", "neighbor-cell", "EPSC",
    ),))
    waveform = load_current_waveform(path, registry=registry, sample_id="neighbor-sample")
    replay = replay_current(waveform, dt_ms=0.1, duration_ms=0.4)
    drive = CurrentDrive(replay, "Lat_E_L", 0, registry=registry, sample_id="neighbor-sample")
    with pytest.raises(ValueError, match="metadata-only"):
        drive.declaration()


def test_animal_single_current_requires_and_retains_verified_identity_sidecar(tmp_path):
    path = tmp_path / "animal.csv"
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(WAVEFORM_COLUMNS)
        for index, value in enumerate((-1.0, -2.0, 0.0, 0.0)):
            writer.writerow([
                "animal", "cell", "recording", "EPSC", "D_sham", "train", "animal",
                "terminal_slice", "confirmed", "voltage_clamp", -60.0,
                "outward_positive", 0.0, 0.4, 0.1, index * 0.1, value,
            ])
    source_sha256 = sha256(path.read_bytes()).hexdigest()
    registry = Cohort(
        (Animal("animal", "litter", "train", "D_sham", "batch"),), "animal"
    ).register((Sample(
        "sample", "animal", "synaptic_current", "terminal_slice", source_sha256,
        "confirmed", "animal", "cell", "EPSC",
    ),))
    waveform = load_current_waveform(path, registry=registry, sample_id="sample")
    replay = replay_current(waveform, dt_ms=0.1, duration_ms=0.4)
    drive = CurrentDrive(replay, "Lat_E_L", 0, registry=registry, sample_id="sample")
    with pytest.raises(ValueError, match="sidecar"):
        drive.declaration()
    sidecar = ProjectionIdentityRecord(
        sample_id="sample", animal_id="animal", unit_id="cell", cell_identity="DN_E",
        presynaptic_cell_class="unknown", postsynaptic_cell_class="DN_E",
        projection_target=None, projection_identity_method=None,
        synaptic_component="EPSC", source_sha256=source_sha256, evidence_label="animal",
        split="train", source_locator="fixture://animal", species="Mus musculus",
        age_months=8.0, cerebellar_region="lateral_cerebellar_nucleus",
        nucleus="lateral_cerebellar_nucleus", laterality="L", preparation="terminal_slice",
        temperature_C=32.0, recording_mode="voltage_clamp", identity_verified=True,
        projection_verified=False, source_digest_verified=True,
        animal_level_holdout_verified=True,
    )
    declaration = CurrentDrive(
        replay, "Lat_E_L", 0, registry=registry, sample_id="sample",
        identity_sidecar=sidecar,
    ).declaration()
    assert declaration["identity_sidecar"]["postsynaptic_cell_class"] == "DN_E"
    assert declaration["recording"]["evidence_label"] == "animal"
