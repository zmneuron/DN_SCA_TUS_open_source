"""Run the identifiability pair through opposite synthetic TUS interpretations."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest, cell_endpoints, roster, summarize_cells
from dn_sca_tus.full_network.mechanism_profiles import pc_loss_intrinsic_compensation_candidate, sca3_like_low_rate_irregularity_from_manifest

ROOT = Path(__file__).resolve().parent
POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")

def serialise(summary):
    return {pop: {metric: (None if summary[pop].get(metric) is None or not np.isfinite(float(summary[pop][metric])) else float(summary[pop][metric])) for metric in METRICS} for pop in POPS}

def main():
    m = build_default_manifest()
    first = pc_loss_intrinsic_compensation_candidate(m, pc_factor=.80, lat_e_bias_factor=.90, local_inhibitory_factor=1.10).to_profile(m)
    second = sca3_like_low_rate_irregularity_from_manifest(m, pc_factor=.80, lat_e_bias_factor=.90).to_profile(m)
    configs = {
        "A_local_compensation_direct_inhibit": (first, "inhibit", -10.0),
        "B_no_local_compensation_direct_excite": (second, "excite", 10.0),
    }
    rows = {}
    for name, (profile, mode, current) in configs.items():
        runner = FullNetworkRunner(m, seed=23, dt_ms=.1, exchange_ms=.5, disease_profiles={"SCA_unspecified": profile})
        rec0, raw0 = runner.run_raw("D_sham", duration_ms=1000.)
        rec1, raw1 = runner.run_raw(
            "D_TUS", duration_ms=1000.,
            exposure=AcousticExposure("direct_lcn", 500., 480., 1000., .5, "Lat_E_L", stop_ms=1000.),
            tus_route_override="direct_lcn", tus_signed_current_pa={"Lat_E_L": current},
            tus_current_evidence_label="synthetic",
        )
        s0 = summarize_cells(cell_endpoints(raw0), roster(raw0))
        s1 = summarize_cells(cell_endpoints(raw1), roster(raw1))
        rows[name] = {
            "mode": mode, "signed_current_pa": current,
            "sham": serialise(s0), "tus": serialise(s1),
            "lat_e_delta_firing_rate_hz": float(s1["Lat_E_L"]["firing_rate_hz"] - s0["Lat_E_L"]["firing_rate_hz"]),
            "lat_e_delta_cv2": float(s1["Lat_E_L"]["cv2"] - s0["Lat_E_L"]["cv2"]),
            "evidence_label": rec1.evidence_label, "animal_count": int(rec1.animal_count),
            "biological_validation": bool(rec1.biological_validation),
        }
    a,b = rows.values()
    tolerance = {"firing_rate_hz": .1, "cv2": .01, "isi_cv": .01, "long_pause_fraction": .01}
    differences = {metric: abs(a["sham"]["Lat_E_L"][metric] - b["sham"]["Lat_E_L"][metric]) for metric in METRICS}
    payload = {
        "schema": "window02-identifiability-tus-counterexample/1", "seed": 23,
        "dt_ms": .1, "duration_ms": 1000., "profiles": rows,
        "baseline_absolute_differences": differences, "declared_tolerances": tolerance,
        "same_baseline_under_declared_tolerances": all(differences[k] <= tolerance[k] for k in METRICS),
        "opposite_TUS_interpretations": rows["A_local_compensation_direct_inhibit"]["lat_e_delta_firing_rate_hz"] < 0 and rows["B_no_local_compensation_direct_excite"]["lat_e_delta_firing_rate_hz"] > 0,
        "real_samples": 0, "animal_count": 0, "biological_validation": False,
        "claim_boundary": "Synthetic counterexample only. The two profiles have distinct pathway/intrinsic parameters and are within declared baseline readout tolerances, while opposite signed direct-LCN TUS requests produce opposite Lat_E rate changes. This blocks deterministic correction-direction inference and is not evidence for either TUS direction.",
    }
    (ROOT / "tus_identifiability_counterexample.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: payload[k] for k in ("same_baseline_under_declared_tolerances", "opposite_TUS_interpretations", "baseline_absolute_differences")}, ensure_ascii=False))

if __name__ == "__main__": main()
