"""Inventory historical runs and reanalyze raw spikes into a separate directory."""
from __future__ import annotations

import argparse
import csv
from dataclasses import replace
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.analysis import analyze_run
from dn_sca_tus.analysis.core import simulation_h5_files
from dn_sca_tus.assets import sha256_file
from dn_sca_tus.stimulation.mechanistic import load_mechanistic_protocol
from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan
from dn_sca_tus.validation.core import validate_run


def csv_rows(path):
    if not path.is_file(): return []
    with path.open(newline="", encoding="utf-8-sig") as f: return list(csv.DictReader(f))


def dynamic_impact(cfg, run):
    """Classify affected inputs, honoring executed modes and asset-zero controls.

    This recomputes small conductance waveforms, never a network. It compares the
    audited pre-revision flag behavior with the corrected behavior at nominal
    pressure; it does not validate historical spatial exposure or biology.
    """
    model_id = str(cfg.get("module_name", "unknown"))
    if cfg.get("tus_model") != "dn_mechanistic_conductance":
        return {"dynamic_action": "no_identified_injection_change",
                "scope_note": "Historical PC-targeted calibrated overlay; not direct DN treatment." if "sca_tus_overlay" in model_id else ""}
    path = Path(cfg.get("dn_tus_protocol_path", cfg.get("mechanistic_protocol_path", "")))
    try:
        if not path.is_file():
            raise ValueError("protocol_source_unavailable")
        provenance_path = run / "provenance.json"
        hashes = json.loads(provenance_path.read_text()).get("input_hashes", {}) if provenance_path.is_file() else {}
        if hashes.get(str(path)) != sha256_file(path):
            raise ValueError("archived_protocol_hash_missing_or_mismatched")
        protocol = load_mechanistic_protocol(path, verify_assets=True, evidence_mode="hypothesis-only")
        mode = cfg.get("tus_surrogate_mode", "combined")
        flags = set(protocol.active_ablations)
        formerly_ignored = {"direct_all_off", "sensory_all_off", "dn_i_local_response_off", "dn_i_local_to_dn_e_off"}
        if protocol.suppression_mechanism in {"biphasic_AHP", "local_inhibitory_recruitment"}:
            formerly_ignored.add("fast_mechano_excitation_off")
        old = build_mechanistic_runtime_plan(replace(protocol, active_ablations=tuple(sorted(flags - formerly_ignored))), mode=mode)
        new = build_mechanistic_runtime_plan(protocol, mode=mode)
        reasons = []
        channel_reversals = {"g_fast_ns": ("E_fast", 0.), "g_k_us_ns": ("E_K_US", -80.), "g_gaba_tonic_ns": ("E_GABA_tonic", -80.)}
        changed_channels, changed_reversals = set(), set()
        for cell in new.waveforms:
            for channel, (reversal, old_default) in channel_reversals.items():
                a, b = getattr(old.waveforms[cell], channel), getattr(new.waveforms[cell], channel)
                if not np.array_equal(a, b): changed_channels.add(channel)
                if np.any(b) and new.metadata["effective_reversals_by_cell_type"][cell][reversal] != old_default:
                    changed_reversals.add(reversal)
        if changed_channels: reasons.append("corrected_final_conductance:" + "+".join(sorted(changed_channels)))
        if not np.array_equal(old.sensory_rate_hz, new.sensory_rate_hz): reasons.append("corrected_sensory_ablation")
        if changed_reversals: reasons.append("corrected_active_reversal:" + "+".join(sorted(changed_reversals)))
        for flag, parameter in (("dn_i_local_to_dn_e_off", "w__dn_inhibitory_local_to_excitatory"), ("no_io_off", "w__dn_inhibitory_nucleo_olivary_to_io")):
            if flag in flags and cfg.get("mechanistic_network_ablation_overrides", {}).get(parameter) != 0.:
                reasons.append("network_ablation_missing:" + flag)
        asset_zero = protocol.suppression_mechanism == "biphasic_AHP" and not any(np.any(w.g_fast_ns) for w in old.waveforms.values()) and mode in {"direct_only", "combined", "direct_plus_sensory"}
        return {"dynamic_action": "requires_selective_rerun" if reasons else "no_identified_injection_change",
                "dynamic_reasons": ";".join(reasons), "executed_mode": mode,
                "asset_zero_fast_control_preserved": asset_zero,
                "scope_note": "Hash-matched protocol/assets; nominal-input comparison of audited flag behavior. Historical field lacks qualified source reference; no formal targeting claim. Asset-zero controls remain distinct from flags."}
    except (ValueError, KeyError, OSError, TypeError) as exc:
        return {"dynamic_action": "insufficient_source_metadata", "dynamic_reasons": str(exc),
                "scope_note": "No injection conclusion inferred without matching protocol source."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--inventory-only", action="store_true", help="Refresh impact metadata without repeating spike analysis")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    args.output.mkdir(parents=True, exist_ok=True)
    inventory, differences = [], []
    previous_inventory = {row["run"]: row for row in csv_rows(args.output / "affected_runs.csv")}
    if args.inventory_only and not previous_inventory:
        raise ValueError("--inventory-only requires an existing affected_runs.csv")
    runs = sorted([*root.joinpath("runs").rglob("worker_config.json"), *root.joinpath("results").rglob("worker_config.json")])
    for index, path in enumerate(runs):
        run = path.parent
        cfg = json.loads(path.read_text())
        if args.inventory_only:
            if str(run) not in previous_inventory:
                raise ValueError(f"New run requires analysis inventory: {run}")
            record = previous_inventory[str(run)]
            if int(record["h5_count"]): record.update(dynamic_impact(cfg, run))
            inventory.append(record)
            continue
        data = simulation_h5_files(run)
        model_id = str(cfg.get("module_name", "unknown"))
        record = {"run": str(run), "model_id": model_id, "h5_count": len(data),
                  "n_runs_requested": cfg.get("n_runs", 1), "analysis_action": "no_raw_output",
                  "dynamic_action": "not_assessed_no_raw_output", "scope_note": "", "errors": ""}
        if data:
            record["dynamic_action"] = "no_identified_injection_change"
            destination = args.output / "reanalysis" / run.relative_to(root)
            dest_metrics = destination / "metrics"
            destination.mkdir(parents=True, exist_ok=True)
            try:
                result = analyze_run(run, output_dir=dest_metrics)
                validation = validate_run(run, strict=True, metrics_dir=dest_metrics,
                                          report_path=destination / "validation_report.json")
                record["analysis_action"] = result["extended_metrics"]["status"]
                record["scientific_gate_pass"] = validation["scientific_gate_pass"]
                old = {(r.get("file"),r.get("population")):r for r in csv_rows(run / "metrics/normal_population_metrics.csv")}
                for new in csv_rows(dest_metrics / "normal_population_metrics.csv"):
                    prior = old.get((new.get("file"),new.get("population")))
                    if prior:
                        for metric in ("population_mean_rate_hz","silent_fraction","neuron_count"):
                            if metric in new and metric in prior:
                                differences.append({"run":str(run),"file":new["file"],"population":new["population"],
                                                    "metric":metric,"before":prior[metric],"after":new[metric]})
            except (ValueError, KeyError, OSError, TypeError) as exc:
                record["analysis_action"] = "unreliable_or_incomplete_metadata"
                record["errors"] = str(exc)
            record.update(dynamic_impact(cfg, run))
        inventory.append(record)
        if (index+1) % 10 == 0: print(f"Reviewed {index+1}/{len(runs)} historical runs", flush=True)
    exports = [("affected_runs.csv", inventory)]
    if not args.inventory_only: exports.append(("reanalysis_changes.csv", differences))
    for name, rows in exports:
        with (args.output/name).open('w',newline='',encoding='utf-8-sig') as f:
            writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
            writer.writeheader(); writer.writerows(rows)
    if args.inventory_only:
        summary = json.loads((args.output / "reanalysis_summary.json").read_text())
    else:
        summary={"run_count":len(inventory),"with_raw_h5":sum(bool(r['h5_count']) for r in inventory),
             "analysis_status_counts":{s:sum(r['analysis_action']==s for r in inventory) for s in sorted({r['analysis_action'] for r in inventory})},
             "metric_comparisons":len(differences),"new_network_simulations":0,"historical_outputs_written":False}
    summary["dynamic_status_counts"] = {s:sum(r["dynamic_action"]==s for r in inventory) for s in sorted({r["dynamic_action"] for r in inventory})}
    (args.output/'reanalysis_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__ == '__main__': main()
