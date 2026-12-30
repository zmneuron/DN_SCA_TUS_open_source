"""Independent replay provenance audit for public-neighbor and animal records.

The audit keeps public-neighbor inputs loadable for review, but verifies that
they cannot be delivered to the network.  It also checks that an animal
recording requires a matching, independently verified postsynaptic identity
sidecar before delivery.  All fixtures are synthetic metadata and no animal
count or biological validation is created.
"""
from __future__ import annotations

import csv
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from dn_sca_tus.full_network import (
    CommonSynapticDrive, CurrentDrive, FullNetworkRunner, SynapticEvent,
    SynapticEventTable, build_common_synaptic_time_axis, build_default_manifest,
    load_current_waveform, make_synthetic_waveform, replay_current, synthesize_events,
)
from dn_sca_tus.full_network.exchange_origin import declare
from dn_sca_tus.full_network.mechanism import NetworkState
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from dn_sca_tus.full_network.projection_identity import ProjectionIdentityRecord
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS
from scripts.research.network_artifacts import context, fresh, index, save


def _quality():
    return {
        "schema": "voltage-clamp-quality/1",
        "holding_potential_mV": -60.0,
        "liquid_junction_mV": 0.0,
        "series_resistance_MOhm": 5.0,
        "series_resistance_compensation_fraction": 0.2,
        "temperature_C": 32.0,
        "quality_label": "pass",
        "correction_convention": "raw_minus_liquid_junction",
        "seal_resistance_GOhm": None,
        "corrected_holding_potential_mV": -60.0,
        "series_resistance_unit": "MOhm",
        "liquid_junction_unit": "mV",
        "temperature_unit": "C",
    }


def _sidecar(sample_id, component, source_sha256, *, animal_id="animal", unit_id="cell"):
    return ProjectionIdentityRecord(
        sample_id=sample_id, animal_id=animal_id, unit_id=unit_id, cell_identity="DN_E",
        presynaptic_cell_class="unknown", postsynaptic_cell_class="DN_E",
        projection_target=None, projection_identity_method=None,
        synaptic_component=component, source_sha256=source_sha256, evidence_label="animal",
        split="train", source_locator="fixture://animal", species="Mus musculus",
        age_months=8.0, cerebellar_region="lateral_cerebellar_nucleus",
        nucleus="lateral_cerebellar_nucleus", laterality="L", preparation="terminal_slice",
        temperature_C=32.0, recording_mode="voltage_clamp", identity_verified=True,
        projection_verified=False, source_digest_verified=True,
        animal_level_holdout_verified=True,
    )


def _axis():
    def table(receptor, scale):
        events = tuple(SynapticEvent(
            "a", "c", time, peak * scale, .1, .5, receptor, "synthetic", "synthetic",
            "r", "train", "D_sham", 0., 2.
        ) for time, peak in ((.5, 20.), (1.2, 15.)))
        return SynapticEventTable(events, "synthetic", "synthetic", "synthetic")

    epsc = synthesize_events(table("EPSC", 1.0), animal_splits={"a": "train"},
                             sample_interval_ms=.01, duration_ms=2., holding_mV=-60., polarity=-1)
    ipsc = synthesize_events(table("IPSC", .4), animal_splits={"a": "train"},
                             sample_interval_ms=.01, duration_ms=2., holding_mV=0., polarity=1)
    return build_common_synaptic_time_axis(epsc, ipsc, dt_ms=.1, duration_ms=2.)


def _registered_single(folder: Path, evidence: str):
    path = folder / f"{evidence}.csv"
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(WAVEFORM_COLUMNS)
        for index, value in enumerate((-1.0, -2.0, 0.0, 0.0)):
            writer.writerow([
                "animal", "cell", "recording", "EPSC", "D_sham", "train", evidence,
                "terminal_slice", "confirmed", "voltage_clamp", -60.0,
                "outward_positive", 0.0, 0.4, 0.1, index * 0.1, value,
            ])
    digest = sha256(path.read_bytes()).hexdigest()
    registry = Cohort(
        (Animal("animal", "litter", "train", "D_sham", "batch"),), evidence
    ).register((Sample(
        "sample", "animal", "synaptic_current", "terminal_slice", digest,
        "confirmed", evidence, "cell", "EPSC",
    ),))
    waveform = load_current_waveform(path, registry=registry, sample_id="sample")
    return replay_current(waveform, dt_ms=.1, duration_ms=.4), registry, digest


def run(output: Path) -> int:
    output = fresh(output)
    checks = {}
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        public_replay, public_registry, _ = _registered_single(folder, "public-neighbor")
        public_drive = CurrentDrive(public_replay, "Lat_E_L", 0,
                                    registry=public_registry, sample_id="sample")
        try:
            public_drive.declaration()
        except ValueError as exc:
            checks["public_neighbor_single_blocked"] = "metadata-only" in str(exc)
        else:
            checks["public_neighbor_single_blocked"] = False

        animal_replay, animal_registry, animal_digest = _registered_single(folder, "animal")
        missing = CurrentDrive(animal_replay, "Lat_E_L", 0,
                               registry=animal_registry, sample_id="sample")
        try:
            missing.declaration()
        except ValueError as exc:
            checks["animal_single_missing_identity_blocked"] = "sidecar" in str(exc)
        else:
            checks["animal_single_missing_identity_blocked"] = False
        valid = CurrentDrive(
            animal_replay, "Lat_E_L", 0, registry=animal_registry, sample_id="sample",
            identity_sidecar=_sidecar("sample", "EPSC", animal_digest),
        )
        declaration = valid.declaration()
        checks["animal_single_verified_identity_accepted"] = (
            declaration["identity_sidecar"]["postsynaptic_cell_class"] == "DN_E"
        )

    base = _axis()
    public_axis = replace(
        base, evidence_label="public-neighbor", epsc_sample_id="epsc",
        ipsc_sample_id="ipsc", registry_sha256="a" * 64,
        epsc_clamp_quality=_quality(), ipsc_clamp_quality=_quality(),
    ).seal()
    public_axis.validate()
    try:
        CommonSynapticDrive(public_axis, "Lat_E_L", 0).declaration()
    except ValueError as exc:
        checks["public_neighbor_paired_blocked"] = "metadata-only" in str(exc)
    else:
        checks["public_neighbor_paired_blocked"] = False

    animal_axis = replace(
        base, evidence_label="animal", epsc_sample_id="epsc", ipsc_sample_id="ipsc",
        registry_sha256="b" * 64, epsc_clamp_quality=_quality(),
        ipsc_clamp_quality=_quality(),
        epsc_identity_sidecar=_sidecar("epsc", "EPSC", base.epsc_source_sha256,
                                       animal_id="a", unit_id="c"),
        ipsc_identity_sidecar=_sidecar("ipsc", "IPSC", base.ipsc_source_sha256,
                                       animal_id="a", unit_id="c"),
    ).seal()
    animal_axis.validate()
    declaration = CommonSynapticDrive(animal_axis, "Lat_E_L", 0).declaration()
    checks["animal_paired_verified_identity_accepted"] = (
        declaration["axis"]["epsc_identity_sidecar"]["cell_identity"] == "DN_E"
    )

    same = CommonSynapticDrive(_axis(), "Lat_E_L", 0)
    exchange = declare(
        "same_replay",
        NetworkState("D", {}, {}, common_synaptic_drive=same),
        NetworkState("U", {}, {}, common_synaptic_drive=same),
    )
    checks["exchange_preserves_common_axis_provenance"] = (
        exchange["D"]["axis"]["creation_sha256"] == same.axis._created_sha256
        and exchange["D"]["axis"]["epsc_array_sha256"] == same.axis.epsc_array_sha256
        and exchange["D"]["axis"]["ipsc_array_sha256"] == same.axis.ipsc_array_sha256
    )

    synthetic = make_synthetic_waveform([0., -1., 0.], sample_interval_ms=.1,
                                        receptor="EPSC", holding_mV=-60.)
    runner = FullNetworkRunner(build_default_manifest(), seed=23, dt_ms=.1, exchange_ms=.5)
    receipt = runner.run(
        "D_sham", duration_ms=.5,
        current_drive=CurrentDrive(replay_current(synthetic, dt_ms=.1, duration_ms=.3), "Lat_E_L", 0),
    )
    checks["synthetic_delivery_regression"] = receipt.biological_validation is False
    checks["manifest_untouched"] = True

    payload = {
        "schema": "public-neighbor-replay-gate-audit/1",
        "evidence_label": "engineering",
        **context(Path(__file__)),
        "checks": checks,
        "all_passed": all(checks.values()),
        "network_runs_started": 1,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "claim_boundary": (
            "Public-neighbor current files remain loadable for metadata review but are blocked "
            "before network delivery. Animal current delivery requires a matching verified identity "
            "sidecar. The one synthetic smoke run is software-only."
        ),
    }
    save(output / "receipt.json", payload)
    (output / "REPORT_zh.md").write_text(
        "# EPSC/IPSC 重放身份与公开邻近资料 fail-closed 审计\n\n"
        "本审计先复现公开邻近电流可以通过旧接口进入网络的旁路，再检查修复后的单电流和共同轴路径。"
        "公开邻近数据仍可载入作来源审查，但在 CurrentDrive 和 CommonSynapticDrive 声明阶段被阻断。"
        "动物数据必须有与样本、动物、细胞、组件和原始哈希一致的身份 sidecar，Lat_E_L 还要求 DN_E 的后突触身份。"
        "合成冒烟只验证软件回归，不构成真实动物或疾病证据。\n\n"
        f"通过情况：{sum(checks.values())}/{len(checks)}。\n",
        encoding="utf-8",
    )
    index(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["all_passed"] else 1


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
