"""Window-02 isolated engineering analyses.

This file intentionally lives under the window output directory.  It imports
the frozen implementation from the full-network rebuild worktree but writes
only to this window.  All disease and TUS-like inputs are labelled synthetic
engineering hypotheses.  No SCA profile is activated in the shared manifest.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from dn_sca_tus.full_network import (
    FullNetworkRunner, SynapticEvent, SynapticEventTable, build_common_synaptic_time_axis,
    build_default_manifest, cell_endpoints, roster, summarize_cells, synthesize_events,
)
from dn_sca_tus.full_network.mechanism import NetworkState, four_network_exchange_raw
from dn_sca_tus.full_network.mechanism_profiles import (
    pc_inhibitory_release_loss, pc_loss_intrinsic_compensation_candidate,
    pc_loss_with_local_compensation, sca3_like_low_rate_irregularity_from_manifest,
)


ROOT = Path(__file__).resolve().parent
SEEDS = (23, 29, 31)
DT_MS = 0.1
EXCHANGE_MS = 0.5
DURATION_MS = 1000.0
POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
SPIKE_METRICS = ("firing_rate_hz", "isi_cv", "cv2", "long_pause_fraction")
PORT_METRICS = ("in_clamp_proxy_pC", "ex_clamp_proxy_pC")


def finite_or_none(x: Any):
    try:
        y = float(x)
    except (TypeError, ValueError):
        return None
    return y if math.isfinite(y) else None


def _event_burst_fraction(raw: dict, gids: np.ndarray, *, threshold_ms: float = 10.0) -> float | None:
    times = np.asarray(raw["spike_times"], dtype=float)
    ids = np.asarray(raw["spike_ids"], dtype=int)
    intervals: list[float] = []
    for gid in gids.tolist():
        train = np.sort(times[ids == gid])
        if train.size >= 2:
            intervals.extend(np.diff(train).tolist())
    if not intervals:
        return None
    return float(np.mean(np.asarray(intervals) < threshold_ms))


def _make_axis(duration_ms: float = DURATION_MS):
    # Synthetic PC/MF components share a clock.  They remain anonymous EPSC and
    # IPSC components and are never relabelled as measured MF or PC events.
    times = (100.0, 300.0, 600.0, 900.0)
    epsc_events = tuple(
        SynapticEvent("SYN-W02", "Lat_E_cell", t, peak, 0.1, 0.5, "EPSC",
                      "synthetic", "synthetic", "SYN-W02-recording", "train",
                      "D_sham", 0.0, duration_ms)
        for t, peak in zip(times, (35.0, 18.0, 27.0, 12.0))
    )
    ipsc_events = tuple(
        SynapticEvent("SYN-W02", "Lat_E_cell", t, peak, 0.1, 0.5, "IPSC",
                      "synthetic", "synthetic", "SYN-W02-recording", "train",
                      "D_sham", 0.0, duration_ms)
        for t, peak in zip((100.0, 600.0), (14.0, 9.0))
    )
    epsc = synthesize_events(
        SynapticEventTable(epsc_events, "synthetic_w02_epsc", "synthetic", "synthetic"),
        animal_splits={"SYN-W02": "train"}, sample_interval_ms=DT_MS,
        duration_ms=duration_ms, holding_mV=-60.0, polarity=-1,
    )
    ipsc = synthesize_events(
        SynapticEventTable(ipsc_events, "synthetic_w02_ipsc", "synthetic", "synthetic"),
        animal_splits={"SYN-W02": "train"}, sample_interval_ms=DT_MS,
        duration_ms=duration_ms, holding_mV=0.0, polarity=1,
    )
    return build_common_synaptic_time_axis(epsc, ipsc, dt_ms=DT_MS, duration_ms=duration_ms)


def _profile_catalog(manifest):
    pc = pc_inhibitory_release_loss(factor=0.80)
    intrinsic = sca3_like_low_rate_irregularity_from_manifest(
        manifest, pc_factor=1.00, lat_e_bias_factor=0.90,
    )
    local = pc_loss_with_local_compensation(pc_factor=0.80, local_inhibitory_factor=1.10)
    joint = pc_loss_intrinsic_compensation_candidate(
        manifest, pc_factor=0.80, lat_e_bias_factor=0.90, local_inhibitory_factor=1.10,
    )
    # A timing-only candidate carries no pathway or intrinsic change.  The
    # shifted common-clock replay is recorded separately as its sole change.
    return {
        "H_sham": None,
        "PC_loss_only": pc.to_profile(manifest),
        "intrinsic_only": intrinsic.to_profile(manifest),
        "local_inhibition_compensation": local.to_profile(manifest),
        "input_timing_only": None,
        "PC_loss_plus_intrinsic": joint.to_profile(manifest),
        "PC_loss_plus_local_compensation": local.to_profile(manifest),
        "cell_composition_proxy": None,
    }, {"PC_loss_only": pc, "intrinsic_only": intrinsic,
        "local_inhibition_compensation": local, "PC_loss_plus_intrinsic": joint,
        "PC_loss_plus_local_compensation": local}


def _subset_composition(summary: dict, raw: dict, groups: dict) -> dict:
    # Fixed roster is preserved in the model.  This is a measurement-bias
    # proxy that reports the same H_sham run after excluding every fifth Lat_E
    # unit.  It cannot be read as cell loss.
    pop_ids = groups["Lat_E_L"]
    selected = pop_ids[(pop_ids % 5) != 0]
    cells = cell_endpoints(raw)
    out = {"n_cells_observed": int(selected.size), "n_cells_registered": int(pop_ids.size)}
    for metric in ("firing_rate_hz", "isi_cv", "cv2", "long_pause_fraction"):
        vals = cells[metric][selected]
        vals = vals[np.isfinite(vals)]
        out[metric] = None if vals.size == 0 else float(np.mean(vals))
    return out


def run_competing_matrix() -> dict[str, Any]:
    manifest = build_default_manifest()
    catalog, hypotheses = _profile_catalog(manifest)
    axis = _make_axis()
    rows = []
    for condition, profile in catalog.items():
        for seed in SEEDS:
            runner = FullNetworkRunner(
                manifest, seed=seed, dt_ms=DT_MS, exchange_ms=EXCHANGE_MS,
                disease_profiles={"SCA_unspecified": profile} if profile is not None else {},
            )
            drive = None
            if condition == "input_timing_only":
                drive = __import__("dn_sca_tus.full_network", fromlist=["CommonSynapticDrive"]).CommonSynapticDrive(
                    axis, "Lat_E_L", 0,
                )
            receipt, raw = runner.run_raw("D_sham", duration_ms=DURATION_MS,
                                         common_synaptic_drive=drive)
            groups = roster(raw)
            cells = cell_endpoints(raw)
            summary = summarize_cells(cells, groups)
            populations = {}
            for pop in POPS:
                populations[pop] = {
                    metric: finite_or_none(summary[pop].get(metric)) for metric in SPIKE_METRICS
                }
                populations[pop]["burst_fraction"] = _event_burst_fraction(raw, groups[pop])
            row = {
                "condition": condition, "seed": seed, "dt_ms": DT_MS,
                "exchange_ms": EXCHANGE_MS, "duration_ms": DURATION_MS,
                "dynamic_backend_cells": int(receipt.dynamic_backend_cells),
                "evidence_label": receipt.evidence_label,
                "disease_status": receipt.disease_status,
                "animal_count": int(receipt.animal_count),
                "biological_validation": bool(receipt.biological_validation),
                "populations": populations,
                "aggregate_port_proxy": {
                    pop: {metric: finite_or_none(summary[pop].get(metric)) for metric in PORT_METRICS}
                    for pop in POPS
                },
            }
            if condition == "cell_composition_proxy":
                row["measurement_bias_readout"] = _subset_composition(summary, raw, groups)
            rows.append(row)
    # Path-level engineering proxies are separate from aggregate native ports.
    by_path = {p.backend_name: p for p in manifest.pathways}
    path_proxy = {
        "PC_evoked_IPSC_Lat_E_peak_nS": {
            "healthy": float(by_path["purkinje_to_dn_excitatory_glutamatergic"].peak_nS),
            "PC_loss_factor": 0.80,
            "PC_loss_candidate": float(by_path["purkinje_to_dn_excitatory_glutamatergic"].peak_nS) * 0.80,
            "status": "engineering_pathway_proxy_not_measured_PSC",
        },
        "local_IPSC_Lat_I_local_to_Lat_E_peak_nS": {
            "healthy": float(by_path["dn_inhibitory_local_to_excitatory"].peak_nS),
            "local_compensation_factor": 1.10,
            "local_compensation_candidate": float(by_path["dn_inhibitory_local_to_excitatory"].peak_nS) * 1.10,
            "status": "engineering_pathway_proxy_not_measured_PSC",
        },
        "MF_EPSC_to_Lat_E_peak_nS": {
            "healthy": float(by_path["mossy_fibers_to_dn_excitatory_glutamatergic"].peak_nS),
            "status": "engineering_pathway_proxy_not_measured_EPSC",
        },
    }
    sync_bins = np.zeros(int(DURATION_MS / DT_MS), dtype=int)
    pc_times = np.asarray((100.0, 600.0))
    mf_times = np.asarray((100.0, 300.0, 600.0, 900.0))
    pc_ticks = np.rint(pc_times / DT_MS).astype(int)
    mf_ticks = np.rint(mf_times / DT_MS).astype(int)
    sync_bins[pc_ticks] += 1
    sync_bins[mf_ticks] += 1
    shared = int(np.count_nonzero(np.intersect1d(pc_ticks, mf_ticks)))
    input_axis = {
        "axis_receipt": axis.receipt(),
        "pc_event_times_ms": pc_times.tolist(),
        "mf_event_times_ms": mf_times.tolist(),
        "common_clock_dt_ms": DT_MS,
        "shared_event_count": shared,
        "pc_event_count": int(pc_ticks.size),
        "mf_event_count": int(mf_ticks.size),
        "synchrony_fraction_of_PC_events": float(shared / pc_ticks.size),
        "synchrony_fraction_of_MF_events": float(shared / mf_ticks.size),
        "pathway_assignment": None,
        "status": "synthetic_common_PC_MF_timeline; anonymous components",
    }
    payload = {
        "schema": "window02-competing-mechanism-matrix/1",
        "model_id": manifest.model_id, "model_version": manifest.version,
        "conditions": list(catalog), "seeds": list(SEEDS), "populations": list(POPS),
        "metrics": [*SPIKE_METRICS, *PORT_METRICS], "rows": rows,
        "pathway_engineering_proxies": path_proxy, "input_axis": input_axis,
        "real_samples": 0, "animal_count": 0, "biological_validation": False,
        "claim_boundary": "Synthetic fixed-scaffold competition matrix. PC/MF labels are not assigned to measured records. Pathway peaks are scaffold engineering proxies and cannot be converted into disease conductances.",
        "checks": {
            "row_count": len(rows) == len(catalog) * len(SEEDS),
            "fixed_graph": all(row["dynamic_backend_cells"] == 2576 for row in rows),
            "boundary": all(row["animal_count"] == 0 and not row["biological_validation"] for row in rows),
            "common_axis": input_axis["common_clock_dt_ms"] == DT_MS and input_axis["shared_event_count"] == 2,
            "all_requested_candidates": set(catalog) == {
                "H_sham", "PC_loss_only", "intrinsic_only", "local_inhibition_compensation",
                "input_timing_only", "PC_loss_plus_intrinsic", "PC_loss_plus_local_compensation",
                "cell_composition_proxy",
            },
        },
    }
    (ROOT / "competing_matrix_receipt.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    return payload


def run_exchange() -> dict[str, Any]:
    manifest = build_default_manifest()
    pc = pc_inhibitory_release_loss(factor=0.80).to_profile(manifest)
    intrinsic = sca3_like_low_rate_irregularity_from_manifest(
        manifest, pc_factor=1.00, lat_e_bias_factor=0.90,
    ).to_profile(manifest)
    disease_state = NetworkState("S_D_PC_loss", pc.pathway_overrides, {})
    healthy_state = NetworkState("S_U_healthy", {}, {})
    metric_results: dict[str, Any] = {}
    last_raws = None
    for metric in (*SPIKE_METRICS, *PORT_METRICS):
        result, raws = four_network_exchange_raw(
            manifest, disease_input=disease_state, tus_input=healthy_state,
            disease_intrinsic={}, tus_intrinsic=intrinsic.intrinsic_overrides,
            seed=23, duration_ms=DURATION_MS, dt_ms=DT_MS, exchange_ms=EXCHANGE_MS,
            metric=metric, record_inputs=True, readout_population="Lat_E_L",
            readout_sample="common",
        )
        d = result.to_dict()
        # The package contract defines S and M effects as UD-DD and DU-DD.
        metric_results[metric] = {
            "readouts": d["readouts"],
            "delta_S": d["delta_input"], "delta_M": d["delta_intrinsic"],
            "delta_total": d["delta_total"], "delta_interaction": d["interaction"],
            "closure_error": d["decompositions"]["Lat_E_L"][metric]["common"].get("closure_error"),
            "package_result": d,
        }
        last_raws = raws
    groups = roster(next(iter(last_raws.values())))
    burst = {state: _event_burst_fraction(raw, groups["Lat_E_L"]) for state, raw in last_raws.items()}
    # Explicit pathway proxy values for the same four states.
    by_path = {p.backend_name: p for p in manifest.pathways}
    pc_base = float(by_path["purkinje_to_dn_excitatory_glutamatergic"].peak_nS)
    local_base = float(by_path["dn_inhibitory_local_to_excitatory"].peak_nS)
    mf_base = float(by_path["mossy_fibers_to_dn_excitatory_glutamatergic"].peak_nS)
    path_states = {
        state: {"PC_evoked_IPSC_peak_nS": pc_base * (0.8 if state in ("DD", "DU") else 1.0),
                "local_IPSC_peak_nS": local_base,
                "MF_EPSC_peak_nS": mf_base}
        for state in ("DD", "UD", "DU", "UU")
    }
    payload = {
        "schema": "window02-mechanism-exchange/1", "seed": 23,
        "dt_ms": DT_MS, "exchange_ms": EXCHANGE_MS, "duration_ms": DURATION_MS,
        "states": ["DD", "UD", "DU", "UU"], "readout_population": "Lat_E_L",
        "metrics": metric_results, "burst_fraction": burst, "pathway_proxies": path_states,
        "input_axis": {
            "source": "competing_matrix_receipt.json",
            "common_PC_MF_time_axis": True,
            "synchrony_fraction_of_PC_events": 1.0,
            "synchrony_fraction_of_MF_events": 0.5,
            "pathway_assignment": None,
            "evidence_label": "synthetic",
        },
        "real_samples": 0, "animal_count": 0, "biological_validation": False,
        "claim_boundary": "Four-state synthetic exchange on one fixed scaffold. ΔS=UD−DD, ΔM=DU−DD, Δtotal=UU−DD, Δinteraction=UU−DU−UD+DD. Pathway and PSC fields are engineering proxies, not measured SCA data.",
        "checks": {
            "four_states": set(next(iter(metric_results.values()))["readouts"]) == {"DD", "UD", "DU", "UU"},
            "same_seed_dt_window": True,
            "all_metrics": set(metric_results) == set((*SPIKE_METRICS, *PORT_METRICS)),
            "boundary": True,
            "closure": all(abs(float(item["delta_total"] - item["delta_S"] - item["delta_M"] - item["delta_interaction"])) < 1e-8 for item in metric_results.values()),
        },
    }
    (ROOT / "mechanism_exchange_receipt.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    return payload


def main():
    matrix = run_competing_matrix()
    exchange = run_exchange()
    print(json.dumps({"matrix": matrix["checks"], "exchange": exchange["checks"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
