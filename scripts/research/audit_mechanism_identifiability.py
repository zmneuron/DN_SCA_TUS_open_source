"""Low-cost counterexample for PC-loss versus local-compensation mechanisms."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from dn_sca_tus.full_network import (
    FullNetworkRunner,
    build_default_manifest,
    cell_endpoints,
    pc_loss_intrinsic_compensation_candidate,
    roster,
    sca3_like_low_rate_irregularity_from_manifest,
    summarize_cells,
)
from scripts.research.network_artifacts import context, fresh, index, save


METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")
# These are declared engineering screening tolerances. They are not statistical
# equivalence margins and are not based on a hidden animal result.
TOLERANCES = {
    "firing_rate_hz": 0.1,
    "cv2": 0.01,
    "isi_cv": 0.01,
    "long_pause_fraction": 0.01,
}


def _measure(manifest, profile, *, seed: int) -> dict[str, float | None]:
    runner = FullNetworkRunner(manifest, seed=seed, disease_profiles={"SCA_unspecified": profile})
    _receipt, raw = runner.run_raw("D_sham", duration_ms=1000.0)
    summary = summarize_cells(cell_endpoints(raw), roster(raw))["Lat_E_L"]
    return {name: summary[name] for name in METRICS}


def run(folder: Path) -> int:
    folder = fresh(folder)
    manifest = build_default_manifest()
    first = pc_loss_intrinsic_compensation_candidate(
        manifest, pc_factor=0.80, lat_e_bias_factor=0.90, local_inhibitory_factor=1.10
    )
    second = sca3_like_low_rate_irregularity_from_manifest(
        manifest, pc_factor=0.80, lat_e_bias_factor=0.90
    )
    seed = 23
    first_metrics = _measure(manifest, first.to_profile(manifest), seed=seed)
    second_metrics = _measure(manifest, second.to_profile(manifest), seed=seed)
    differences = {
        name: None if first_metrics[name] is None or second_metrics[name] is None
        else abs(float(first_metrics[name]) - float(second_metrics[name]))
        for name in METRICS
    }
    comparable = all(differences[name] is not None for name in METRICS)
    within = comparable and all(differences[name] <= TOLERANCES[name] for name in METRICS)
    payload = {
        "schema": "mechanism-identifiability-counterexample/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "seed": seed,
        "duration_ms": 1000.0,
        "readout_population": "Lat_E_L",
        "declared_tolerances": TOLERANCES,
        "profiles": {
            "local_compensation": {
                "name": first.name,
                "pathway_factors": dict(first.pathway_factors),
                "intrinsic_overrides": dict(first.intrinsic_overrides),
                "readouts": first_metrics,
            },
            "no_local_compensation": {
                "name": second.name,
                "pathway_factors": dict(second.pathway_factors),
                "intrinsic_overrides": dict(second.intrinsic_overrides),
                "readouts": second_metrics,
            },
        },
        "absolute_readout_differences": differences,
        "distinct_parameter_sets": first.pathway_factors != second.pathway_factors,
        "same_observable_within_engineering_tolerance": within,
        "identifiability_status": "non_identifiable_under_declared_readouts" if within else "not_shown",
        "claim_boundary": (
            "Two engineering profiles were run on one fixed synthetic seed. If their selected readouts "
            "fall within the declared engineering tolerances, the mechanism is non-identifiable under "
            "those readouts. This is a counterexample against deterministic mechanism attribution, not "
            "an animal fit or a claim about an SCA subtype."
        ),
        "required_discriminators": [
            "PC-evoked IPSC peak and charge with pathway isolation",
            "Lat_I_local→Lat_E evoked IPSC and paired firing",
            "same-cell PC/MF event timestamps",
            "animal-level held-out spike trains and CV2",
        ],
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# PC 抑制损失机制可辨识性反例\n\n"
        "在同一固定 scaffold、同一 seed=23 和 1 s 窗口下，比较了带局部抑制补偿与不带局部补偿的两个工程 profile。"
        "它们的 PC 因子和 Lat_E intrinsic 候选相同，但 `Lat_I_local→Lat_E` 轴不同。\n\n"
        f"四个 Lat_E 读出差值为 `{differences}`，预声明工程容差为 `{TOLERANCES}`，"
        f"因此当前状态为 `{payload['identifiability_status']}`。这表示仅凭这些读出不能唯一归因，"
        "应优先采集 PC-evoked IPSC、局部抑制突触和共同事件时序，而不是继续调静态比例。\n\n"
        "该收据是合成反例，不能作为 SCA 或超声生物学证据。\n",
        encoding="utf-8",
    )
    index(folder)
    print({"folder": str(folder), "status": payload["identifiability_status"], "differences": differences})
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
