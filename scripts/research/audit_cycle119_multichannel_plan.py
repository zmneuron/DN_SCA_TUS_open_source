"""Independent recheck for the explicit multi-channel synaptic plan contract."""
from __future__ import annotations

import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (
    MultiChannelSynapticPlan,
    build_common_synaptic_time_axis,
    make_synthetic_waveform,
)
from dn_sca_tus.full_network.backend_capability import inspect_canonical_backend


ROOT = Path(__file__).resolve().parents[2]
BOUNDARY = {
    "disease_profile": "SCA_unspecified",
    "real_samples": 0,
    "animal_count": 0,
    "biological_validation": False,
    "scientific_completion": False,
}


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def make_axis(cell_id: str):
    epsc = make_synthetic_waveform(
        np.linspace(-20.0, -5.0, 20, dtype="<f8"), sample_interval_ms=0.1,
        receptor="EPSC", holding_mV=-60.0, cell_id=cell_id,
    )
    ipsc = make_synthetic_waveform(
        np.linspace(8.0, 2.0, 20, dtype="<f8"), sample_interval_ms=0.1,
        receptor="IPSC", holding_mV=0.0, cell_id=cell_id,
    )
    return build_common_synaptic_time_axis(epsc, ipsc, dt_ms=0.1, duration_ms=2.0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    axis0, axis1 = make_axis("cell-0"), make_axis("cell-1")
    plan = MultiChannelSynapticPlan(
        "Lat_E_L", ((0, axis0), (1, axis1))
    )
    declaration = plan.declaration()
    arrays = plan.inward_components(duration_ms=2.1)
    backend = inspect_canonical_backend()
    checks = {
        "two_unique_targets": declaration["target_local_ids"] == [0, 1],
        "per_channel_components": set(arrays) == {0, 1}
        and all(set(values) == {"EPSC", "IPSC", "total"} for values in arrays.values()),
        "component_superposition": all(
            np.array_equal(values["total"], values["EPSC"] + values["IPSC"])
            for values in arrays.values()
        ),
        "clock_steps": all(values["total"].shape == (21,) for values in arrays.values()),
        "receipt_blocked": declaration["delivery_status"] == "blocked_native_backend",
        "backend_has_no_native_multichannel": not bool(
            getattr(backend, "native_multi_channel_waveform", False)
        ),
        "boundary": BOUNDARY["biological_validation"] is False
        and BOUNDARY["real_samples"] == 0,
    }
    report = {
        "schema": "cycle119-multichannel-plan-independent-recheck/1",
        "checks": checks,
        "passed": all(checks.values()),
        "plan": declaration,
        "backend": backend.receipt(),
        "global_boundary": BOUNDARY,
        "claim_boundary": (
            "Explicit per-cell packet and common-clock validation only. The current backend remains "
            "blocked and no synaptic mechanism, SCA, TUS or behavior claim is opened."
        ),
    }
    if not report["passed"]:
        raise SystemExit(json.dumps(report, ensure_ascii=False, indent=2))
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    (output / "receipt.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    source_files = {
        "src/dn_sca_tus/full_network/synaptic_replay.py",
        "src/dn_sca_tus/full_network/backend/neural.py",
        "src/dn_sca_tus/full_network/backend/neural_kernel.c",
        "scripts/research/audit_cycle119_multichannel_plan.py",
    }
    hashes = {path: digest(ROOT / path) for path in sorted(source_files)}
    (output / "source_hashes.json").write_text(
        json.dumps(hashes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
